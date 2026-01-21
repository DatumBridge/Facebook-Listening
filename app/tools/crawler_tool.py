from typing import List, Dict, Any, Optional, Union
from domain.crawler.apify_crawler.facebook import facebook_crawler as crawler
from schemas.mcp_models import (
    FacebookPost,
    FacebookComment,
    Reactions,
    ProfileCrawlResponse,
    CommentsResponse,
)
from langchain_core.tools import tool, BaseTool
from loguru import logger
from datetime import datetime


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

class CrawlerTool:
    @tool("crawl_facebook_profile")
    async def crawl_profile(
        url: str, 
        limit: int = 10,
        only_posts_newer_than: Optional[str] = None,
        only_posts_older_than: Optional[str] = None
    ) -> Union[ProfileCrawlResponse, str]:
        """
        Crawl recent posts from a Facebook profile or page.
        
        Args:
            url: The Facebook profile/page URL (e.g., https://www.facebook.com/humansofnewyork/).
            limit: Maximum number of posts to retrieve (default: 10).
            only_posts_newer_than: (Optional) Filter posts from this date to present. 
                Accepts formats:
                - Absolute: YYYY-MM-DD (e.g., "2025-01-15") or ISO timestamp (e.g., "2025-01-15T10:30:00")
                - Relative: "1 day", "2 weeks", "3 months", "1 year"
            only_posts_older_than: (Optional) Filter posts from this date to the past.
                Accepts formats:
                - Absolute: YYYY-MM-DD (e.g., "2024-12-01") or ISO timestamp (e.g., "2024-12-01T23:59:59")
                - Relative: "1 day", "2 weeks", "3 months", "1 year"
                
        Returns:
            ProfileCrawlResponse with posts matching the date filters.
            
        Examples:
            - Get posts from last week: only_posts_newer_than="1 week"
            - Get posts from specific date: only_posts_newer_than="2025-01-01"
            - Get posts between dates: only_posts_newer_than="2024-12-01", only_posts_older_than="2025-01-01"
        """
        logger.info(f"Tool: Crawling profile {url} (limit={limit}, newer_than={only_posts_newer_than}, older_than={only_posts_older_than})")

        try:
            result = await crawler.crawl_profile(
                profile_url=url, 
                results_limit=limit,
                only_posts_newer_than=only_posts_newer_than,
                only_posts_older_than=only_posts_older_than
            )
            if result and result.get("posts"):
                posts = [_dict_to_post(p) for p in result["posts"]]
                return ProfileCrawlResponse(
                    url=url,
                    type="profile",
                    posts_count=len(posts),
                    posts=posts,
                    crawled_at=result.get("crawled_at", datetime.now().isoformat()),
                    source="apify",
                )
            return ProfileCrawlResponse(
                url=url,
                type="profile",
                posts_count=0,
                posts=[],
                crawled_at=datetime.now().isoformat(),
                source="apify",
            )
        except Exception as e:
            logger.error(f"Error crawling profile: {e}")
            return f"Error: {str(e)}"
        finally:
            await crawler.close()

    @tool("search_facebook")
    async def search(
        query: str,
        search_type: str = "posts",
        limit: int = 10,
        recent_posts: Optional[bool] = None,
        location: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Search Facebook for posts, pages, or places using keywords.
        
        Args:
            query: The search keyword or phrase to look for.
                Example: "climate change", "coffee shop", "technology news"
            search_type: Type of content to search for. Options:
                - "posts": Search for Facebook posts (default)
                - "pages": Search for Facebook pages
                - "places": Search for Facebook places/locations
            limit: Maximum number of results to retrieve (default: 10).
            recent_posts: (Optional) Filter for recent posts only when search_type="posts".
                Set to True to get only recent posts, False for all posts.
            location: (Optional) Filter results by location.
                For best results, include both city and country.
                Example: "Hanoi, Vietnam", "New York, USA", "London, United Kingdom"
            start_date: (Optional) Filter posts from this date onwards (only for search_type="posts").
                Format: YYYY-MM-DD (e.g., "2025-01-01")
            end_date: (Optional) Filter posts up to this date (only for search_type="posts").
                Format: YYYY-MM-DD (e.g., "2025-12-31")
                
        Returns:
            List of search results (posts, pages, or places depending on search_type).
            
        Examples:
            - Search for posts about "AI": 
                query="AI", search_type="posts", limit=20
            - Search for pages about "coffee":
                query="coffee", search_type="pages", limit=10
            - Search for recent posts in specific location:
                query="restaurant", search_type="posts", location="Hanoi, Vietnam", recent_posts=True
            - Search for posts in date range:
                query="climate", search_type="posts", start_date="2025-01-01", end_date="2025-01-31"
            - Search for places:
                query="museum", search_type="places", location="Paris, France"
        """
        logger.info(f"Tool: Searching Facebook for '{query}' (type={search_type}, limit={limit}, location={location})")
        
        try:
            result = await crawler.search(
                query=query,
                search_type=search_type,
                max_posts=limit,
                recent_posts=recent_posts if recent_posts is not None else True,
                location=location,
                start_date=start_date,
                end_date=end_date
            )
            if result and result.get("results"):
                return result["results"]
            return []
        except Exception as e:
            logger.error(f"Error searching posts: {e}")
            return f"Error: {str(e)}"
        finally:
            await crawler.close()

    @tool("crawl_facebook_comments")
    async def crawl_comments(
        post_urls: List[str],
        limit: int = 50,
        include_nested_comments: bool = False,
        view_option: str = "RANKED_UNFILTERED"
    ) -> Union[CommentsResponse, str]:
        """
        Crawl comments from one or multiple Facebook posts.
        
        Args:
            post_urls: List of Facebook post URLs to crawl comments from. 
                Example: ["https://www.facebook.com/humansofnewyork/posts/pfbid0BbKbkisExKGSKuhee9a7i86RwRuMKFC8NSkKStB7CsM3uXJuAAfZLrkcJMXxhH4Yl"]
            limit: Maximum number of comments to retrieve per post (default: 50).
                If not set, as many comments as possible will be returned.
            include_nested_comments: (Optional) If True, includes up to 3 levels of comment replies. 
                Each reply will be returned as a separate result with parent_comment_id and comment_level fields.
                Default: False (only top-level comments).
            view_option: (Optional) Comment sorting mode. Options:
                - "RANKED_UNFILTERED": Most relevant comments (default)
                - "RANKED_THREADED": Threaded view with replies grouped
                - "RECENT_ACTIVITY": Most recent comments first
                
        Returns:
            CommentsResponse with comments containing author info, content, timestamp, likes, and nesting information.
            
        Examples:
            - Get top 100 comments from a post: 
                post_urls=["https://facebook.com/post/123"], limit=100
            - Get comments with replies from multiple posts:
                post_urls=["https://facebook.com/post/123", "https://facebook.com/post/456"], 
                include_nested_comments=True
            - Get recent comments:
                post_urls=["https://facebook.com/post/123"], view_option="RECENT_ACTIVITY"
        """
        logger.info(f"Tool: Crawling comments from {len(post_urls)} post(s) (limit={limit}, nested={include_nested_comments})")

        try:
            result = await crawler.crawl_comments(
                post_urls=post_urls,
                results_limit=limit,
                include_nested_comments=include_nested_comments,
                view_option=view_option
            )
            if result and result.get("comments"):
                comments = [_dict_to_comment(c) for c in result["comments"]]
                return CommentsResponse(
                    post_urls=post_urls,
                    comments_count=len(comments),
                    comments=comments,
                    crawled_at=result.get("crawled_at", datetime.now().isoformat()),
                )
            return CommentsResponse(
                post_urls=post_urls,
                comments_count=0,
                comments=[],
                crawled_at=datetime.now().isoformat(),
            )
        except Exception as e:
            logger.error(f"Error crawling comments: {e}")
            return f"Error: {str(e)}"
        finally:
            await crawler.close()

# Export tools list
crawler_tools: List[BaseTool] = [
    CrawlerTool.crawl_profile, 
    CrawlerTool.search,
    CrawlerTool.crawl_comments
]
