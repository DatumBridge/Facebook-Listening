"""
Social Listening MCP Server

Exposes crawler and storage tools via Model Context Protocol (MCP).
Uses fastmcp for easy MCP server implementation.

Usage:
    # Run as standalone server (stdio mode for Claude Desktop):
    python mcp_server.py
    
    # Or with uvicorn for HTTP/SSE mode:
    uvicorn app.mcp_server:http_app --host 0.0.0.0 --port 8000
"""

import os
import sys
from typing import Any, Optional, List, Union
from datetime import datetime
from loguru import logger

# Add app to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastmcp import FastMCP
from pydantic import Field

from schemas.mcp_models import (
    FacebookPost,
    FacebookComment,
    AnalyzedPost,
    Reactions,
    PostAnalysis,
    ProfileCrawlResponse,
    CommentsResponse,
    SearchResponse,
    SearchResult,
    SavePostsResponse,
    GetPostsResponse,
    StoredPost,
)
from domain.crawler.apify_crawler.facebook import facebook_crawler as crawler
from domain.processor.llm_processor import llm_processor
from core.exceptions import ApifyAuthError, ApifyConfigError
from core.mcp_errors import raise_tool_error
from core.post_store import list_stored_posts, memory_post_store, search_result_to_post_doc, upsert_posts
from app.capability_bind import bind_declared_capabilities


# Initialize MCP Server
mcp = FastMCP(
    name="social-listening",
    instructions="""
    Social Listening MCP Server provides tools for:
    - Crawling Facebook profiles, pages, groups, and posts
    - Searching Facebook for posts by keywords
    - Analyzing post sentiment, topics, and intent using LLM
    - Short-term in-memory storage so get_posts can read prior search/crawl results
      in the same MCP process (MongoDB is optional)

    Use these tools to monitor social media mentions, analyze sentiment,
    and track brand perception across Facebook.
    """,
)


# ============== Helper Functions ==============

def _raise_tool_error(exc: Exception) -> None:
    """Backward-compatible alias for raise_tool_error."""
    raise_tool_error(exc)


def _docs_to_stored_posts(docs: List[dict]) -> List[StoredPost]:
    """Convert store documents to StoredPost models."""
    out: List[StoredPost] = []
    for doc in docs:
        try:
            reactions_data = doc.get("reactions") or {}
            reactions = Reactions(**reactions_data) if isinstance(reactions_data, dict) else Reactions()
            analysis = None
            if doc.get("analysis"):
                analysis = PostAnalysis(**doc["analysis"])
            out.append(
                StoredPost(
                    _id=str(doc["_id"]) if doc.get("_id") is not None else None,
                    post_id=doc.get("post_id", ""),
                    page_url=doc.get("page_url", ""),
                    post_url=doc.get("post_url", ""),
                    page_name=doc.get("page_name", ""),
                    content=doc.get("content", ""),
                    time=doc.get("time", ""),
                    timestamp=doc.get("timestamp"),
                    reactions=reactions,
                    comments_count=doc.get("comments_count", 0),
                    shares_count=doc.get("shares_count", 0),
                    media=doc.get("media", []) or [],
                    link=doc.get("link"),
                    analysis=analysis,
                    comments_analyzed=doc.get("comments_analyzed", 0),
                    saved_at=doc.get("saved_at", ""),
                    updated_at=doc.get("updated_at"),
                )
            )
        except Exception as e:
            logger.warning(f"Skipping stored post: {e}")
    return out


def _dict_to_post(item: dict) -> FacebookPost:
    """Convert raw dict to FacebookPost model"""
    reactions_data = item.get("reactions", {})
    return FacebookPost(
        post_id=item.get("post_id", ""),
        page_url=item.get("page_url", ""),
        post_url=item.get("post_url", ""),
        page_name=item.get("page_name", ""),
        content=item.get("content", ""),
        time=item.get("time", ""),
        timestamp=item.get("timestamp"),
        reactions=Reactions(**reactions_data) if reactions_data else Reactions(),
        comments_count=item.get("comments_count", 0),
        shares_count=item.get("shares_count", 0),
        media=item.get("media", []),
        link=item.get("link"),
    )


def _dict_to_comment(item: dict) -> FacebookComment:
    """Convert raw dict to FacebookComment model"""
    return FacebookComment(
        comment_id=item.get("comment_id", ""),
        comment_url=item.get("comment_url", ""),
        post_url=item.get("post_url", ""),
        content=item.get("content", ""),
        author=item.get("author", ""),
        author_url=item.get("author_url"),
        author_id=item.get("author_id"),
        date=item.get("date", ""),
        likes_count=item.get("likes_count", 0),
        replies_count=item.get("replies_count", 0),
        threading_depth=item.get("threading_depth", 0),
        reply_to_comment_id=item.get("reply_to_comment_id"),
    )


def _prepare_analysis_data(post: FacebookPost, comments: List[FacebookComment]) -> dict:
    """Prepare post data for LLM analysis"""
    comment_texts = [c.content for c in comments[:100] if c.content]
    
    return {
        "post_content": post.content,
        "page_name": post.page_name,
        "post_url": post.post_url,
        "time": post.time,
        "reactions": post.reactions.model_dump(),
        "comments_count": post.comments_count,
        "shares_count": post.shares_count,
        "comments": comment_texts,
    }


# ============== Crawler Tools ==============

@mcp.tool()
async def check_apify_status() -> dict:
    """
    Verify APIFY_API_TOKEN is configured and accepted by Apify.
    Call this first when crawl/search tools return errors or unexpected empty results.
    Does not print the token value.
    

        Capabilities: social.check_apify_status
Outputs: success
        """
    logger.info("MCP: Checking Apify connection status")
    try:
        return await crawler.verify_connection()
    except Exception as e:
        logger.error(f"Apify status check failed: {e}")
        _raise_tool_error(e)
        raise


@mcp.tool()
async def crawl_facebook_profile(
    url: str = Field(..., description="Facebook profile/page URL (e.g., https://www.facebook.com/VPBank)"),
    limit: int = Field(default=10, description="Maximum number of posts to retrieve"),
    only_posts_newer_than: Optional[str] = Field(
        default=None, 
        description="Filter posts from this date. Accepts: YYYY-MM-DD, ISO timestamp, or relative (e.g., '7 days', '2 weeks')"
    ),
    only_posts_older_than: Optional[str] = Field(
        default=None,
        description="Filter posts until this date. Same format as only_posts_newer_than"
    ),
) -> ProfileCrawlResponse:
    """
    Crawl recent posts from a Facebook profile or page.
    Returns posts with content, reactions breakdown, comments count, and shares count.
    Fails with a clear error if APIFY_API_TOKEN is missing or invalid (does not return empty results).
    

        Capabilities: social.crawl_facebook_profile
Outputs: success
        """
    logger.info(f"MCP: Crawling profile {url} (limit={limit})")
    
    try:
        result = await crawler.crawl_profile(
            profile_url=url,
            results_limit=limit,
            only_posts_newer_than=only_posts_newer_than,
            only_posts_older_than=only_posts_older_than,
        )
        posts = [_dict_to_post(p) for p in result.get("posts", [])]
        if posts:
            try:
                await upsert_posts([p.model_dump() for p in posts], query=url)
            except Exception as mem_err:
                logger.warning(f"profile crawl memory upsert failed: {mem_err}")
        return ProfileCrawlResponse(
            url=url,
            type="profile",
            posts_count=len(posts),
            posts=posts,
            crawled_at=result.get("crawled_at", datetime.now().isoformat()),
            source="apify",
        )
    except Exception as e:
        logger.error(f"MCP crawl_facebook_profile failed: {e}")
        _raise_tool_error(e)
        raise
    finally:
        await crawler.close()


@mcp.tool()
async def crawl_facebook_group(
    url: str = Field(..., description="Facebook group URL"),
    limit: int = Field(default=50, description="Maximum number of posts to retrieve"),
    view_option: str = Field(
        default="CHRONOLOGICAL",
        description="Sorting order: CHRONOLOGICAL, RECENT_ACTIVITY, or TOP_POSTS"
    ),
    only_posts_newer_than: Optional[str] = Field(
        default=None,
        description="Filter posts from this date (e.g., '2025-01-01' or '7 days')"
    ),
) -> ProfileCrawlResponse:
    """
    Crawl posts from a Facebook Group.
    Returns posts sorted by the specified view option.
    Fails with a clear error if APIFY_API_TOKEN is missing or invalid.
    

        Capabilities: social.crawl_facebook_group
Outputs: success
        """
    logger.info(f"MCP: Crawling group {url} (limit={limit})")
       
    try:
        result = await crawler.crawl_group(
            group_url=url,
            results_limit=limit,
            view_option=view_option,
            only_posts_newer_than=only_posts_newer_than,
        )
        posts = [_dict_to_post(p) for p in result.get("posts", [])]
        if posts:
            try:
                await upsert_posts([p.model_dump() for p in posts], query=url)
            except Exception as mem_err:
                logger.warning(f"group crawl memory upsert failed: {mem_err}")
        return ProfileCrawlResponse(
            url=url,
            type="group",
            posts_count=len(posts),
            posts=posts,
            crawled_at=result.get("crawled_at", datetime.now().isoformat()),
            source="apify",
        )
    except Exception as e:
        logger.error(f"MCP crawl_facebook_group failed: {e}")
        _raise_tool_error(e)
        raise
    finally:
        await crawler.close()


def _normalize_search_queries(query: Any) -> List[str]:
    """Accept str | list[str] | nested shapes and return non-empty keyword strings."""
    queries: List[str] = []
    if query is None:
        return queries
    if isinstance(query, str):
        s = query.strip()
        return [s] if s else []
    if isinstance(query, list):
        for item in query:
            if isinstance(item, str):
                s = item.strip()
                if s:
                    queries.append(s)
            elif item is not None:
                s = str(item).strip()
                if s:
                    queries.append(s)
        return queries
    # Unexpected scalar/object — stringify only if useful
    s = str(query).strip()
    return [s] if s else []


@mcp.tool()
async def search_facebook(
    query: Any = Field(
        ...,
        description=(
            "Search keyword (string) OR list of keywords. When a list is provided, "
            "each keyword is searched sequentially and results are merged/deduplicated "
            "by post URL. Large lists are capped by SEARCH_MAX_QUERIES (default 10)."
        ),
    ),
    search_type: str = Field(default="posts", description="Type: 'posts', 'pages', 'places', or 'global'"),
    limit: int = Field(default=20, description="Maximum number of results per keyword search"),
    recent_posts: bool = Field(default=True, description="Filter for recent posts only"),
    location: Optional[str] = Field(default=None, description="Location filter (e.g., 'Hanoi, Vietnam')"),
    start_date: Optional[str] = Field(default=None, description="Start date filter (YYYY-MM-DD)"),
    end_date: Optional[str] = Field(default=None, description="End date filter (YYYY-MM-DD)"),
    persist: bool = Field(
        default=True,
        description=(
            "If true (default), keep search hits in MCP short-term memory so a following "
            "get_posts stage can read them in the same process. Set false to skip."
        ),
    ),
) -> SearchResponse:
    """
    Search Facebook for posts, pages, or places using keywords.
    Useful for finding mentions of brands, topics, or trending discussions.
    Fails with a clear error if APIFY_API_TOKEN is missing or invalid (does not return empty results).

    Pass a single string or a list of strings for ``query``. Multiple keywords are searched
    sequentially and combined (deduplicated by post URL). Per-keyword failures are recorded
    in ``failed_queries`` and do not abort the whole batch unless every keyword fails.

    By default, results are kept in process short-term memory so workflow stage-2
    `get_posts` can retrieve them without MongoDB. `get_posts` does NOT call Apify.
    

        Capabilities: social.search_facebook
Outputs: success
        """
    # Use Any (not Union[str, List[str]]) so FastMCP/Pydantic does not reject list
    # inputs when the published registry schema still says type=string.
    all_queries = _normalize_search_queries(query)
    if not all_queries:
        raise_tool_error(
            ValueError(
                "search_facebook requires query as a non-empty string or list of strings "
                f"(got {type(query).__name__})"
            )
        )

    max_queries = max(1, int(os.getenv("SEARCH_MAX_QUERIES", "10")))
    skipped_queries = all_queries[max_queries:]
    queries = all_queries[:max_queries]
    if skipped_queries:
        logger.warning(
            f"MCP search_facebook truncating {len(all_queries)} keywords to "
            f"SEARCH_MAX_QUERIES={max_queries}; skipped={len(skipped_queries)}"
        )

    query_label = queries[0] if len(queries) == 1 else ", ".join(queries)
    logger.info(
        f"MCP: Searching Facebook for {len(queries)}/{len(all_queries)} keyword(s) "
        f"(type={search_type})"
    )

    search_results: List[SearchResult] = []
    seen_urls: set[str] = set()
    last_run_id: Optional[str] = None
    last_dataset_id: Optional[str] = None
    last_crawled_at: Optional[str] = None
    total_saved = 0
    total_updated = 0
    failed_queries: List[dict] = []

    try:
        for q in queries:
            try:
                result = await crawler.search(
                    query=q,
                    search_type=search_type,
                    max_posts=limit,
                    recent_posts=recent_posts,
                    location=location,
                    start_date=start_date,
                    end_date=end_date,
                )
            except Exception as search_err:
                err_text = str(search_err)[:300]
                logger.error(f"MCP search_facebook keyword failed query='{q}': {err_text}")
                failed_queries.append({"query": q, "error": err_text})
                # Auth/config failures should abort — retrying other keywords won't help.
                if isinstance(search_err, (ApifyAuthError, ApifyConfigError)):
                    _raise_tool_error(search_err)
                    raise
                continue

            last_run_id = result.get("run_id") or last_run_id
            last_dataset_id = result.get("dataset_id") or last_dataset_id
            last_crawled_at = result.get("crawled_at") or last_crawled_at

            for item in result.get("results", []):
                try:
                    url = (item.get("url") or "").strip()
                    if url and url in seen_urls:
                        continue
                    if url:
                        seen_urls.add(url)
                    search_results.append(
                        SearchResult(
                            post_id=item.get("post_id"),
                            url=url,
                            content=item.get("content") or "",
                            author=item.get("author"),
                            time=item.get("time"),
                            reactions_count=item.get("reactions_count") or 0,
                            comments_count=item.get("comments_count") or 0,
                            shares_count=item.get("shares_count") or 0,
                        )
                    )
                except Exception as map_err:
                    logger.warning(
                        f"Skipping unmappable search item for query='{q}': {map_err}; keys={list(item)[:20]}"
                    )

            auto_save = persist and os.getenv("SEARCH_AUTO_SAVE", "true").lower() not in (
                "0",
                "false",
                "no",
            )
            if auto_save and result.get("results"):
                try:
                    batch_results = [
                        SearchResult(
                            post_id=item.get("post_id"),
                            url=(item.get("url") or "").strip(),
                            content=item.get("content") or "",
                            author=item.get("author"),
                            time=item.get("time"),
                            reactions_count=item.get("reactions_count") or 0,
                            comments_count=item.get("comments_count") or 0,
                            shares_count=item.get("shares_count") or 0,
                        )
                        for item in result.get("results", [])
                        if (item.get("url") or "").strip()
                    ]
                    if batch_results:
                        saved_count, updated_count, skipped = await upsert_posts(
                            batch_results, query=q
                        )
                        total_saved += saved_count
                        total_updated += updated_count
                        logger.info(
                            f"MCP search_facebook memory upsert query='{q}' "
                            f"saved={saved_count} updated={updated_count} skipped={skipped}"
                        )
                except Exception as save_err:
                    logger.error(f"MCP search_facebook memory upsert failed for query='{q}': {save_err}")

        if not search_results and failed_queries and len(failed_queries) == len(queries):
            raise_tool_error(
                RuntimeError(
                    f"search_facebook failed for all {len(queries)} keyword(s). "
                    f"First error: {failed_queries[0].get('error')}"
                )
            )

        logger.info(
            f"MCP search_facebook queries={len(queries)} merged={len(search_results)} "
            f"failed={len(failed_queries)} skipped={len(skipped_queries)} "
            f"run_id={last_run_id} saved={total_saved} updated={total_updated}"
        )
        return SearchResponse(
            query=query_label,
            queries=queries,
            search_type=search_type,
            results_count=len(search_results),
            results=search_results,
            crawled_at=last_crawled_at or datetime.now().isoformat(),
            run_id=last_run_id,
            dataset_id=last_dataset_id,
            saved_count=total_saved,
            updated_count=total_updated,
            skipped_queries=skipped_queries,
            failed_queries=failed_queries,
        )
    except Exception as e:
        logger.error(f"MCP search_facebook failed: {e}")
        _raise_tool_error(e)
        raise
    finally:
        await crawler.close()


@mcp.tool()
async def crawl_facebook_comments(
    post_urls: List[str] = Field(..., description="List of Facebook post URLs to crawl comments from"),
    limit: int = Field(default=50, description="Maximum comments per post"),
    include_nested_comments: bool = Field(default=False, description="Include reply threads (up to 3 levels)"),
    view_option: str = Field(
        default="RANKED_UNFILTERED",
        description="Sort mode: RANKED_UNFILTERED, RANKED_THREADED, or RECENT_ACTIVITY"
    ),
) -> CommentsResponse:
    """
    Crawl comments from one or multiple Facebook posts.
    Returns comments with author info, content, likes, and threading information.
    Fails with a clear error if APIFY_API_TOKEN is missing or invalid.
    

        Capabilities: social.crawl_facebook_comments
Outputs: success
        """
    logger.info(f"MCP: Crawling comments from {len(post_urls)} post(s)")
    
    try:
        result = await crawler.crawl_comments(
            post_urls=post_urls,
            results_limit=limit,
            include_nested_comments=include_nested_comments,
            view_option=view_option,
        )
        comments = [_dict_to_comment(c) for c in result.get("comments", [])]
        return CommentsResponse(
            post_urls=post_urls,
            comments_count=len(comments),
            comments=comments,
            crawled_at=result.get("crawled_at", datetime.now().isoformat()),
        )
    except Exception as e:
        logger.error(f"MCP crawl_facebook_comments failed: {e}")
        _raise_tool_error(e)
        raise
    finally:
        await crawler.close()


# ============== Analysis Tools ==============

# @mcp.tool()
# async def analyze_posts(
#     posts: List[dict] = Field(..., description="List of post dictionaries to analyze"),
#     crawl_comments: bool = Field(default=True, description="Crawl comments for better analysis context"),
# ) -> List[AnalyzedPost]:
#     """
#     Analyze posts using LLM to extract sentiment, topics, and intent.
    
#     Uses reaction data (angry=negative, love/care=positive, like only=neutral)
#     and comment content to improve sentiment accuracy.
    
#     Input posts should have: post_id, post_url, content, reactions, comments_count
#     """
#     logger.info(f"MCP: Analyzing {len(posts)} posts (crawl_comments={crawl_comments})")
    
#     analyzed_posts = []
    
#     try:
#         for post_data in posts:
#             # Convert to model
#             post = _dict_to_post(post_data)
            
#             if not post.content:
#                 continue
            
#             # Crawl comments if enabled
#             comments = []
#             if crawl_comments and post.post_url:
#                 try:
#                     result = await crawler.crawl_comments(
#                         post_urls=[post.post_url],
#                         results_limit=100,
#                         include_nested_comments=False,
#                         view_option="RANKED_UNFILTERED",
#                     )
#                     if result and result.get("comments"):
#                         comments = [_dict_to_comment(c) for c in result["comments"]]
#                 except Exception as e:
#                     logger.warning(f"Failed to crawl comments for {post.post_url}: {e}")
            
#             # Prepare and analyze
#             analysis_data = _prepare_analysis_data(post, comments)
#             analysis_result = await llm_processor.analyze_post(analysis_data)
            
#             # Build analyzed post
#             analyzed = AnalyzedPost(
#                 **post.model_dump(),
#                 analysis=PostAnalysis(**analysis_result.model_dump()) if analysis_result else None,
#                 comments_analyzed=len(comments),
#             )
#             analyzed_posts.append(analyzed)
#     finally:
#         if crawler:
#             await crawler.close()
    
#     return analyzed_posts


# ============== Storage Tools ==============

@mcp.tool()
async def save_posts(
    posts: List[dict] = Field(..., description="List of analyzed posts to save"),
) -> SavePostsResponse:
    """
    Upsert posts into MCP short-term memory (dedupe by post_id).

    If the same posts were already stored by search_facebook / get_posts earlier
    in this process, saved_count will be 0 and updated_count will be > 0 — that
    is success, not an empty save. Check persisted_count (= saved + updated).
    

        Capabilities: social.save_posts
Outputs: success
        """
    logger.info(f"MCP: Saving {len(posts)} posts to short-term memory")
    
    try:
        if not posts:
            return SavePostsResponse(
                success=False,
                message=(
                    "No posts in the save_posts input. Bind posts/results from an "
                    "upstream stage (e.g. stage-1.output.results or stage-2.output.posts)."
                ),
                saved_count=0,
                updated_count=0,
                persisted_count=0,
                skipped_count=0,
                memory_size=memory_post_store.size(),
            )

        saved_count, updated_count, skipped = await upsert_posts(posts)
        persisted = saved_count + updated_count
        mem_size = memory_post_store.size()

        if persisted == 0:
            return SavePostsResponse(
                success=False,
                message=(
                    f"No posts persisted (skipped={skipped}). Each item needs post_id or url. "
                    f"Memory currently holds {mem_size} post(s)."
                ),
                saved_count=0,
                updated_count=0,
                persisted_count=0,
                skipped_count=skipped,
                memory_size=mem_size,
            )

        # Clarify: updated-only is normal when stage-1 already wrote the same post_ids.
        if saved_count == 0 and updated_count > 0:
            msg = (
                f"OK: refreshed {updated_count} post(s) already in short-term memory "
                f"(from an earlier search/crawl in this MCP process). "
                f"persisted_count={persisted}, memory_size={mem_size}."
            )
        else:
            msg = (
                f"OK: persisted {persisted} post(s) "
                f"({saved_count} new, {updated_count} updated"
                + (f", {skipped} skipped" if skipped else "")
                + f"). memory_size={mem_size}."
            )

        return SavePostsResponse(
            success=True,
            message=msg,
            saved_count=saved_count,
            updated_count=updated_count,
            persisted_count=persisted,
            skipped_count=skipped,
            memory_size=mem_size,
        )
        
    except Exception as e:
        logger.error(f"Error saving posts: {e}")
        return SavePostsResponse(
            success=False,
            message=f"Error: {str(e)}",
            saved_count=0,
            updated_count=0,
            persisted_count=0,
            skipped_count=0,
            memory_size=memory_post_store.size(),
        )


@mcp.tool()
async def get_posts(
    limit: int = Field(default=10, description="Maximum posts to retrieve"),
    sentiment: Optional[str] = Field(
        default=None, 
        description="Filter by sentiment: 'positive', 'negative', or 'neutral'"
    ),
    page_name: Optional[str] = Field(default=None, description="Filter by page/profile name"),
    posts: Optional[List[dict]] = Field(
        default=None,
        description=(
            "Optional upstream posts/results (e.g. bind stage-1.output.results). "
            "When provided, returns these instead of short-term memory. "
            "get_posts never calls Apify — use search_facebook / crawl_* to crawl."
        ),
    ),
    results: Optional[List[dict]] = Field(
        default=None,
        description="Alias of `posts` for binding search_facebook.results from a prior stage.",
    ),
) -> GetPostsResponse:
    """
    Retrieve posts from MCP short-term memory (or an upstream stage binding).

    Important: this tool does NOT crawl Facebook. Stage-1 `search_facebook` /
    crawl tools write into process memory by default; then this tool reads them.
    MongoDB is not required.
    

        Capabilities: social.get_posts
Outputs: success
        """
    logger.info(f"MCP: Getting posts (limit={limit}, sentiment={sentiment}, page={page_name})")

    # Prefer explicit upstream binding from search_facebook workflows.
    incoming = posts if posts is not None else results
    if incoming is not None:
        if not isinstance(incoming, list):
            incoming = [incoming]
        mapped_posts = []
        for raw in incoming[: max(limit, 0) or 10]:
            doc = search_result_to_post_doc(raw)
            if not doc:
                continue
            public = {k: v for k, v in doc.items() if not k.startswith("_")}
            mapped_posts.extend(_docs_to_stored_posts([public]))
        return GetPostsResponse(
            posts=mapped_posts,
            total_count=len(mapped_posts),
            query_filter={"source": "input"},
            source="input",
            message=None if mapped_posts else (
                "Upstream posts/results binding was empty. "
                "Call search_facebook first (persist=true) or bind stage-1.output.results."
            ),
        )

    try:
        docs, source = await list_stored_posts(
            limit=limit, page_name=page_name, sentiment=sentiment
        )
        out_posts = _docs_to_stored_posts(docs)
        query_filter = {}
        if sentiment:
            query_filter["sentiment"] = sentiment
        if page_name:
            query_filter["page_name"] = page_name

        empty_hint = None
        if not out_posts:
            empty_hint = (
                "No posts in short-term memory. get_posts does not crawl Facebook — "
                "run search_facebook or crawl_* first in this MCP process "
                "(persist=true), or bind get_posts.results to stage-1.output.results."
            )

        return GetPostsResponse(
            posts=out_posts,
            total_count=len(out_posts),
            query_filter=query_filter or None,
            source=source,
            message=empty_hint,
        )
    except Exception as e:
        logger.error(f"Error getting posts: {e}")
        return GetPostsResponse(
            posts=[],
            total_count=0,
            query_filter=None,
            source="memory",
            message=f"Short-term memory read failed: {e}",
        )


# @mcp.tool()
# async def get_sentiment_stats() -> dict:
#     """
#     Get aggregated sentiment statistics from stored posts.
#     Returns counts and percentages for each sentiment type.
#     """
#     logger.info("MCP: Getting sentiment statistics")
    
#     try:
#         db = await get_database()
#         collection = db["posts"]
        
#         # Aggregate sentiment counts
#         pipeline = [
#             {"$match": {"analysis.sentiment": {"$exists": True}}},
#             {"$group": {
#                 "_id": "$analysis.sentiment",
#                 "count": {"$sum": 1},
#                 "avg_score": {"$avg": "$analysis.sentiment_score"},
#             }},
#         ]
        
#         cursor = collection.aggregate(pipeline)
#         results = await cursor.to_list(length=10)
        
#         # Build stats
#         total = sum(r["count"] for r in results)
#         stats = {
#             "total_analyzed": total,
#             "sentiments": {},
#         }
        
#         for r in results:
#             sentiment = r["_id"]
#             count = r["count"]
#             stats["sentiments"][sentiment] = {
#                 "count": count,
#                 "percentage": round((count / total * 100) if total > 0 else 0, 2),
#                 "avg_score": round(r["avg_score"], 3),
#             }
        
#         return stats
        
#     except Exception as e:
#         logger.error(f"Error getting sentiment stats: {e}")
#         return {"error": str(e)}


# ============== HTTP App for SSE mode ==============

# Create ASGI app for HTTP/SSE transport

bind_declared_capabilities(mcp)

http_app = mcp.http_app()


# ============== Main Entry Point ==============

if __name__ == "__main__":
    import asyncio
    
    # Run in stdio mode for Claude Desktop / direct MCP client
    logger.info("Starting Social Listening MCP Server (stdio mode)")
    mcp.run()
