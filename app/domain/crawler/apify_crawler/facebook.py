"""
Facebook Apify Crawler - Async implementation using Apify Actors

Actor IDs:
- Profile/Page Posts: KoJrdxJCTtpon81KY (apify/facebook-posts-scraper)
- Search Posts: l6CUZt8H0214D3I0N (danek/facebook-search-ppr)
- Group Posts: 2chN8UQcH1CfxLRNE
"""

import asyncio
import os
import re
import time
from typing import Optional, Dict, Any, List
from loguru import logger

from apify_client import ApifyClientAsync
from dotenv import load_dotenv

from core.exceptions import ApifyAuthError, ApifyConfigError, ExternalServiceError

load_dotenv()

# Apify dataset itemCount can lag briefly after run SUCCEEDED; retry avoids false empty reads.
_DATASET_READ_ATTEMPTS = max(1, int(os.getenv("APIFY_DATASET_READ_ATTEMPTS", "6")))
_DATASET_READ_INITIAL_DELAY_SEC = float(os.getenv("APIFY_DATASET_READ_INITIAL_DELAY_SEC", "0.75"))


def _is_auth_failure(exc: BaseException) -> bool:
    """Detect Apify / HTTP auth failures from exception text."""
    text = str(exc).lower()
    markers = (
        "401",
        "403",
        "unauthorized",
        "authentication",
        "invalid token",
        "invalid api",
        "forbidden",
        "token is invalid",
        "user was not found",
    )
    return any(m in text for m in markers)


def _sanitize_error_detail(exc: BaseException) -> str:
    """
    Build a short, non-secret detail for operator messages.
    Strips token-like substrings if an SDK ever embeds them in exception text.
    """
    text = str(exc)
    text = re.sub(r"apify_api_[A-Za-z0-9]+", "[REDACTED_TOKEN]", text, flags=re.IGNORECASE)
    text = re.sub(r"Bearer\s+\S+", "Bearer [REDACTED]", text, flags=re.IGNORECASE)
    if len(text) > 200:
        text = text[:200] + "…"
    return text


def _first_nonempty(*values: Any) -> Any:
    """Return the first value that is not None / empty string / empty dict."""
    for value in values:
        if value is None or value == "":
            continue
        if isinstance(value, dict) and not value:
            continue
        return value
    return None


def _normalize_apify_obj(obj: Any) -> Dict[str, Any]:
    """
    Normalize Apify client responses to a plain dict.

    apify-client >= 3.x returns pydantic models (e.g. ``Run``) with snake_case
    fields (``default_dataset_id``). Older clients returned camelCase dicts
    (``defaultDatasetId``). Downstream code expects dict access with both shapes.
    """
    if obj is None:
        return {}
    if isinstance(obj, dict):
        data: Dict[str, Any] = dict(obj)
    elif hasattr(obj, "model_dump"):
        # Prefer aliases when present, then merge snake_case so either key works.
        try:
            data = obj.model_dump(by_alias=True, mode="python")
        except TypeError:
            data = obj.model_dump()
        try:
            snake = obj.model_dump(by_alias=False, mode="python")
        except TypeError:
            snake = {}
        if isinstance(snake, dict):
            for key, value in snake.items():
                data.setdefault(key, value)
    elif hasattr(obj, "dict"):
        data = obj.dict()
    elif hasattr(obj, "__dict__"):
        data = {k: v for k, v in vars(obj).items() if not k.startswith("_")}
    else:
        raise ExternalServiceError(
            f"Apify returned an unsupported object type {type(obj).__name__}: {obj!r}"
        )

    if not isinstance(data, dict):
        raise ExternalServiceError(
            f"Apify returned a non-mapping object after normalize: {type(data).__name__}"
        )

    # Promote snake_case → camelCase for keys our crawler historically used.
    snake_to_camel = {
        "default_dataset_id": "defaultDatasetId",
        "default_key_value_store_id": "defaultKeyValueStoreId",
        "default_request_queue_id": "defaultRequestQueueId",
        "act_id": "actId",
        "user_id": "userId",
        "item_count": "itemCount",
        "clean_item_count": "cleanItemCount",
        "status_message": "statusMessage",
    }
    for snake, camel in snake_to_camel.items():
        if data.get(camel) in (None, "") and data.get(snake) is not None:
            data[camel] = data[snake]

    return data


def _run_ids(run: Any) -> tuple[Optional[str], Optional[str]]:
    """Extract (run_id, dataset_id) from a dict or Apify Run model."""
    data = _normalize_apify_obj(run) if run is not None else {}
    run_id = data.get("id")
    dataset_id = _first_nonempty(
        data.get("defaultDatasetId"),
        data.get("default_dataset_id"),
    )
    return (
        str(run_id) if run_id is not None else None,
        str(dataset_id) if dataset_id is not None else None,
    )


def _as_int(value: Any, default: int = 0) -> int:
    """Coerce Apify count fields (int/float/str/dict/null) to int safely."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, dict):
        return _as_int(
            _first_nonempty(
                value.get("count"),
                value.get("total"),
                value.get("reaction_count"),
                value.get("reactions_count"),
            ),
            default,
        )
    if isinstance(value, str):
        cleaned = value.strip().replace(",", "").replace(".", "")
        if cleaned.isdigit():
            return int(cleaned)
        return default
    if isinstance(value, list):
        return len(value)
    return default


def _as_author_name(item: dict) -> Optional[str]:
    """Extract author/page name from camelCase, snake_case, or nested objects."""
    direct = _first_nonempty(
        item.get("pageName"),
        item.get("page_name"),
        item.get("profileName"),
        item.get("profile_name"),
        item.get("name"),
        item.get("title"),
    )
    if isinstance(direct, str):
        return direct

    for key in ("author", "user", "page", "owner"):
        nested = item.get(key)
        if isinstance(nested, str) and nested:
            return nested
        if isinstance(nested, dict):
            name = _first_nonempty(
                nested.get("name"),
                nested.get("username"),
                nested.get("pageName"),
                nested.get("page_name"),
            )
            if isinstance(name, str) and name:
                return name
    return None


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


class FacebookApifyCrawler:
    """
    Async Facebook Crawler using Apify Actors.
    """

    # Actor IDs
    ACTOR_PROFILE_POSTS = "KoJrdxJCTtpon81KY"
    ACTOR_SEARCH_POSTS = "l6CUZt8H0214D3I0N"
    ACTOR_GROUP_POSTS = "2chN8UQcH1CfxLRNE"
    ACTOR_COMMENTS = "us5srxAYnsrkgUv2v"  # Facebook Comments Scraper

    def __init__(self, api_token: Optional[str] = None):
        self.api_token = api_token or os.getenv("APIFY_API_TOKEN")
        self.client: Optional[ApifyClientAsync] = None
        if self.api_token:
            self.client = ApifyClientAsync(self.api_token)
            logger.info("Apify Async Client initialized.")
        else:
            logger.warning(
                "APIFY_API_TOKEN not configured. Facebook crawl/search tools will fail "
                "until the token is set in the environment."
            )

    def _require_client(self) -> ApifyClientAsync:
        """Ensure Apify client is ready; re-read env if token was set after import."""
        if self.client is not None:
            return self.client

        token = self.api_token or os.getenv("APIFY_API_TOKEN")
        if token:
            self.api_token = token
            self.client = ApifyClientAsync(token)
            logger.info("Apify Async Client initialized (lazy).")
            return self.client

        raise ApifyConfigError(
            "APIFY_API_TOKEN is not set. Set it in social-listening .env or deployment "
            "secrets, then restart the MCP server. Get a token at "
            "https://console.apify.com/account/integrations"
        )

    def _raise_apify_failure(self, action: str, exc: BaseException) -> None:
        """Convert Apify exceptions into typed app errors (never return empty silently)."""
        detail = _sanitize_error_detail(exc)
        if _is_auth_failure(exc):
            raise ApifyAuthError(
                f"Apify rejected the API token during {action}. "
                f"Check APIFY_API_TOKEN (invalid, expired, or revoked). "
                f"Detail: {detail}"
            ) from exc
        raise ExternalServiceError(
            f"Apify {action} failed. Detail: {detail}"
        ) from exc

    async def _fetch_dataset_items(
        self,
        client: ApifyClientAsync,
        run: Any,
        *,
        action: str,
    ) -> List[dict]:
        """
        Load items for an Actor run's default dataset.

        Apify's Python client documents that dataset totals/items can lag right after
        a run finishes — a single immediate iterate_items() may return [] while the
        Console Output tab already shows rows. Retry with backoff before accepting empty.

        apify-client 3.x returns a ``Run`` model (not a dict); we normalize both shapes.
        """
        run = _normalize_apify_obj(run)

        run_id = run.get("id")
        dataset_id = _first_nonempty(
            run.get("defaultDatasetId"),
            run.get("default_dataset_id"),
        )
        status = run.get("status")
        if status in ("FAILED", "ABORTED", "TIMED-OUT"):
            raise ExternalServiceError(
                f"Apify {action} run {run_id} ended with status={status}"
            )

        if not dataset_id and run_id:
            refreshed = _normalize_apify_obj(await client.run(run_id).get())
            dataset_id = _first_nonempty(
                refreshed.get("defaultDatasetId"),
                refreshed.get("default_dataset_id"),
            )
            status = refreshed.get("status") or status
            run = refreshed or run

        if not dataset_id:
            raise ExternalServiceError(
                f"Apify {action} finished without defaultDatasetId "
                f"(run_id={run_id}, status={status})"
            )

        delay = _DATASET_READ_INITIAL_DELAY_SEC
        last_item_count: Optional[int] = None

        for attempt in range(1, _DATASET_READ_ATTEMPTS + 1):
            items: List[dict] = []
            # Prefer run-scoped dataset API (same source Console Output uses).
            try:
                if run_id:
                    async for item in client.run(run_id).dataset().iterate_items():
                        items.append(item if isinstance(item, dict) else _normalize_apify_obj(item))
                else:
                    async for item in client.dataset(dataset_id).iterate_items():
                        items.append(item if isinstance(item, dict) else _normalize_apify_obj(item))
            except Exception as e:
                logger.warning(
                    f"Apify {action} dataset iterate failed "
                    f"attempt={attempt}/{_DATASET_READ_ATTEMPTS}: {_sanitize_error_detail(e)}"
                )
                items = []

            if items:
                logger.info(
                    f"Apify {action} dataset ready attempt={attempt} "
                    f"run_id={run_id} dataset_id={dataset_id} items={len(items)}"
                )
                return items

            reported_count = None
            try:
                meta = _normalize_apify_obj(await client.dataset(dataset_id).get())
                reported_count = _first_nonempty(
                    meta.get("itemCount"),
                    meta.get("item_count"),
                    meta.get("cleanItemCount"),
                    meta.get("clean_item_count"),
                )
            except Exception as e:
                logger.warning(
                    f"Apify {action} dataset.get failed attempt={attempt}: "
                    f"{_sanitize_error_detail(e)}"
                )

            last_item_count = reported_count if reported_count is not None else last_item_count
            logger.warning(
                f"Apify {action} dataset empty attempt={attempt}/{_DATASET_READ_ATTEMPTS} "
                f"run_id={run_id} dataset_id={dataset_id} status={status} "
                f"itemCount={reported_count}"
            )

            if attempt >= _DATASET_READ_ATTEMPTS:
                break

            await asyncio.sleep(delay)
            delay = min(delay * 1.7, 4.0)

        logger.warning(
            f"Apify {action} giving up on empty dataset run_id={run_id} "
            f"dataset_id={dataset_id} last_itemCount={last_item_count}"
        )
        return []

    async def verify_connection(self) -> Dict[str, Any]:
        """
        Validate APIFY_API_TOKEN against Apify's user API.
        Returns account metadata on success; raises on missing/invalid token.
        """
        client = self._require_client()
        try:
            user = _normalize_apify_obj(await client.user().get())
            username = (
                user.get("username")
                or user.get("id")
                or "unknown"
            )
            logger.info(f"Apify token verified for user={username}")
            return {
                "status": "ok",
                "username": username,
                "user_id": user.get("id"),
                "message": "APIFY_API_TOKEN is valid",
            }
        except (ApifyConfigError, ApifyAuthError):
            raise
        except Exception as e:
            self._raise_apify_failure("token verification", e)
            raise  # unreachable; keeps type-checkers happy

    async def login(self, email: Optional[str] = None, password: Optional[str] = None, wait_time: int = 60) -> dict:
        """
        Apify doesn't require Facebook login — verify API token instead.
        """
        try:
            result = await self.verify_connection()
            return {"status": "success", "message": result["message"], **result}
        except (ApifyConfigError, ApifyAuthError) as e:
            return {"status": "failed", "message": str(e)}

    async def crawl_profile(
        self,
        profile_url: str,
        results_limit: int = 10,
        only_posts_newer_than: Optional[str] = None,
        only_posts_older_than: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Crawl posts from a Facebook Page or Profile.

        Raises:
            ApifyConfigError / ApifyAuthError / ExternalServiceError on failure.
        """
        client = self._require_client()
        logger.info(f"Apify: Crawling profile/page {profile_url}")

        run_input = {
            "startUrls": [{"url": profile_url}],
            "resultsLimit": results_limit,
            "captionText": False,
        }
        if only_posts_newer_than:
            run_input["onlyPostsNewerThan"] = only_posts_newer_than
        if only_posts_older_than:
            run_input["onlyPostsOlderThan"] = only_posts_older_than

        try:
            run = await client.actor(self.ACTOR_PROFILE_POSTS).call(run_input=run_input)
            items = await self._fetch_dataset_items(client, run, action="profile crawl")
            run_id, dataset_id = _run_ids(run)

            if not items:
                logger.warning("Apify returned no items for profile (run succeeded)")

            return {
                "url": profile_url,
                "type": "profile",
                "crawled_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "posts_count": len(items),
                "posts": [self._map_post_data(item) for item in items],
                "source": "apify",
                "run_id": run_id,
                "dataset_id": dataset_id,
            }
        except (ApifyConfigError, ApifyAuthError, ExternalServiceError):
            raise
        except Exception as e:
            logger.error(f"Apify profile crawl failed: {_sanitize_error_detail(e)}")
            self._raise_apify_failure("profile crawl", e)
            raise

    async def search(
        self,
        query: str,
        search_type: str = "posts",
        max_posts: int = 50,
        recent_posts: bool = True,
        location: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Search Facebook posts by keyword.

        Raises:
            ApifyConfigError / ApifyAuthError / ExternalServiceError on failure.
        """
        client = self._require_client()
        logger.info(f"Apify: Searching posts for '{query}'")

        run_input = {
            "query": query,
            "search_type": search_type,
            "max_posts": max_posts,
            "recent_posts": recent_posts,
        }

        if location:
            run_input["location"] = location
        if start_date:
            run_input["start_date"] = start_date
        if end_date:
            run_input["end_date"] = end_date

        try:
            run = await client.actor(self.ACTOR_SEARCH_POSTS).call(run_input=run_input)
            items = await self._fetch_dataset_items(client, run, action="search")
            mapped = [self._map_search_data(item) for item in items]
            run_id, dataset_id = _run_ids(run)
            logger.info(
                f"Apify search query='{query}' run_id={run_id} "
                f"dataset_id={dataset_id} raw_items={len(items)} mapped={len(mapped)}"
            )
            if items and mapped:
                sample_keys = sorted(
                    {k for row in items[:3] if isinstance(row, dict) for k in row.keys()}
                )
                logger.debug(f"Apify search sample field keys: {sample_keys}")

            if not items:
                logger.warning(f"Apify search returned no items for '{query}' (run succeeded)")

            return {
                "query": query,
                "search_type": search_type,
                "crawled_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "results_count": len(mapped),
                "results": mapped,
                "source": "apify",
                "run_id": run_id,
                "dataset_id": dataset_id,
            }
        except (ApifyConfigError, ApifyAuthError, ExternalServiceError):
            raise
        except Exception as e:
            logger.error(f"Apify search failed: {_sanitize_error_detail(e)}")
            self._raise_apify_failure("search", e)
            raise

    async def crawl_group(
        self,
        group_url: str,
        results_limit: int = 50,
        view_option: str = "CHRONOLOGICAL",
        search_keyword: Optional[str] = None,
        search_year: Optional[str] = None,
        only_posts_newer_than: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Crawl posts from a Facebook Group.

        Raises:
            ApifyConfigError / ApifyAuthError / ExternalServiceError on failure.
        """
        client = self._require_client()
        logger.info(f"Apify: Crawling group {group_url}")

        run_input = {
            "startUrls": [{"url": group_url}],
            "resultsLimit": results_limit,
            "viewOption": view_option,
            "searchGroupKeyword": search_keyword,
            "searchGroupYear": search_year,
            "onlyPostsNewerThan": only_posts_newer_than,
        }

        try:
            run = await client.actor(self.ACTOR_GROUP_POSTS).call(run_input=run_input)
            items = await self._fetch_dataset_items(client, run, action="group crawl")
            run_id, dataset_id = _run_ids(run)

            if not items:
                logger.warning("Apify returned no items for group (run succeeded)")

            return {
                "url": group_url,
                "type": "group",
                "crawled_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "posts_count": len(items),
                "posts": [self._map_post_data(item) for item in items],
                "source": "apify",
                "run_id": run_id,
                "dataset_id": dataset_id,
            }
        except (ApifyConfigError, ApifyAuthError, ExternalServiceError):
            raise
        except Exception as e:
            logger.error(f"Apify group crawl failed: {_sanitize_error_detail(e)}")
            self._raise_apify_failure("group crawl", e)
            raise

    async def crawl_post(
        self,
        post_url: str,
        crawl_comments: bool = True,
        max_comments: int = 100
    ) -> Optional[Dict[str, Any]]:
        """
        Crawl a single post - uses profile crawler with limit 1.
        """
        result = await self.crawl_profile(post_url, results_limit=1)
        if result and result.get("posts"):
            return result["posts"][0]
        return None

    async def crawl_comments(
        self,
        post_urls: List[str],
        results_limit: int = 50,
        include_nested_comments: bool = False,
        view_option: str = "RANKED_UNFILTERED",
        **kwargs
    ) -> Dict[str, Any]:
        """
        Crawl comments from one or multiple Facebook posts.

        Raises:
            ApifyConfigError / ApifyAuthError / ExternalServiceError on failure.
        """
        client = self._require_client()
        logger.info(f"Apify: Crawling comments from {len(post_urls)} post(s)")

        start_urls = [{"url": url} for url in post_urls]

        run_input = {
            "startUrls": start_urls,
            "resultsLimit": results_limit,
            "includeNestedComments": include_nested_comments,
            "viewOption": view_option,
        }

        try:
            run = await client.actor(self.ACTOR_COMMENTS).call(run_input=run_input)
            items = await self._fetch_dataset_items(client, run, action="comments crawl")
            run_id, dataset_id = _run_ids(run)

            if not items:
                logger.warning("Apify returned no comments (run succeeded)")

            return {
                "post_urls": post_urls,
                "crawled_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "comments_count": len(items),
                "comments": [self._map_comment_data(item) for item in items],
                "source": "apify",
                "run_id": run_id,
                "dataset_id": dataset_id,
            }
        except (ApifyConfigError, ApifyAuthError, ExternalServiceError):
            raise
        except Exception as e:
            logger.error(f"Apify comments crawl failed: {_sanitize_error_detail(e)}")
            self._raise_apify_failure("comments crawl", e)
            raise

    async def close(self):
        """Clean up resources."""
        pass

    def _map_search_data(self, item: dict) -> Dict[str, Any]:
        """
        Normalize Apify facebook-search-ppr (and similar) rows to a stable schema.

        Actors mix camelCase / snake_case and nested author objects; null count
        fields must not break MCP Pydantic models (that looked like '0 results').
        """
        if not isinstance(item, dict):
            return {
                "post_id": None,
                "url": "",
                "content": _as_text(item),
                "author": None,
                "time": None,
                "reactions_count": 0,
                "comments_count": 0,
                "shares_count": 0,
            }

        reactions = item.get("reactions")
        reactions_total = reactions.get("total") if isinstance(reactions, dict) else None
        timestamp = item.get("timestamp")
        time_value = _first_nonempty(
            item.get("time"),
            item.get("date"),
            item.get("created_time"),
            str(timestamp) if timestamp is not None else None,
        )

        post_id = _first_nonempty(
            item.get("postId"),
            item.get("post_id"),
            item.get("id"),
            item.get("facebookId"),
            item.get("facebook_id"),
        )
        url = _as_text(
            _first_nonempty(
                item.get("url"),
                item.get("post_url"),
                item.get("postUrl"),
                item.get("facebookUrl"),
                item.get("facebook_url"),
                item.get("topLevelUrl"),
                item.get("pageUrl"),
                item.get("page_url"),
            )
            or ""
        )
        content = _as_text(
            _first_nonempty(
                item.get("text"),
                item.get("message"),
                item.get("content"),
                item.get("snippet"),
                item.get("name"),
                item.get("title"),
                item.get("pageName"),
                item.get("page_name"),
            )
            or ""
        )

        return {
            "post_id": _as_text(post_id) if post_id is not None else None,
            "url": url,
            "content": content,
            "author": _as_author_name(item),
            "time": _as_text(time_value) if time_value is not None else None,
            "reactions_count": _as_int(
                _first_nonempty(
                    item.get("likes"),
                    item.get("reactions_count"),
                    item.get("reactionsCount"),
                    item.get("likesCount"),
                    item.get("likes_count"),
                    reactions_total,
                )
            ),
            "comments_count": _as_int(
                _first_nonempty(
                    item.get("comments"),
                    item.get("comments_count"),
                    item.get("commentsCount"),
                )
            ),
            "shares_count": _as_int(
                _first_nonempty(
                    item.get("shares"),
                    item.get("shares_count"),
                    item.get("sharesCount"),
                )
            ),
        }

    def _map_post_data(self, item: dict) -> Dict[str, Any]:
        """
        Map Apify result fields to internal schema.
        Field names vary by actor - this handles common patterns.
        """
        if not isinstance(item, dict):
            item = {}

        user_data = item.get("user") if isinstance(item.get("user"), dict) else {}
        author_name = _as_author_name(item) or ""
        timestamp = item.get("timestamp")
        timestamp_int = None
        if isinstance(timestamp, (int, float)):
            timestamp_int = int(timestamp)
        elif isinstance(timestamp, str) and timestamp.isdigit():
            timestamp_int = int(timestamp)

        return {
            "post_id": _as_text(
                _first_nonempty(
                    item.get("postId"),
                    item.get("post_id"),
                    item.get("id"),
                )
                or ""
            ),
            "page_url": _as_text(
                _first_nonempty(
                    item.get("facebookUrl"),
                    item.get("facebook_url"),
                    item.get("inputUrl"),
                    item.get("input_url"),
                    item.get("page_url"),
                )
                or ""
            ),
            "post_url": _as_text(
                _first_nonempty(
                    item.get("url"),
                    item.get("post_url"),
                    item.get("topLevelUrl"),
                )
                or ""
            ),
            "page_name": author_name or _as_text(user_data.get("name") or ""),
            "content": _as_text(
                _first_nonempty(item.get("text"), item.get("message"), item.get("content")) or ""
            ),
            "time": _as_text(
                _first_nonempty(item.get("time"), item.get("date"), str(timestamp) if timestamp is not None else "")
                or ""
            ),
            "timestamp": timestamp_int,
            "reactions": {
                "total": _as_int(
                    _first_nonempty(
                        item.get("likes"),
                        item.get("reactions_count"),
                        item.get("reactionsCount"),
                    )
                ),
                "like": _as_int(item.get("reactionLikeCount")),
                "love": _as_int(item.get("reactionLoveCount")),
                "care": _as_int(item.get("reactionCareCount")),
                "haha": _as_int(item.get("reactionHahaCount")),
                "wow": _as_int(item.get("reactionWowCount")),
                "sad": _as_int(item.get("reactionSadCount")),
                "angry": _as_int(item.get("reactionAngryCount")),
            },
            "comments_count": _as_int(
                _first_nonempty(
                    item.get("comments"),
                    item.get("comments_count"),
                    item.get("commentsCount"),
                )
            ),
            "shares_count": _as_int(
                _first_nonempty(
                    item.get("shares"),
                    item.get("shares_count"),
                    item.get("sharesCount"),
                )
            ),
            "media": item.get("media") if isinstance(item.get("media"), list) else [],
            "link": item.get("link") or None,
        }

    def _map_comment_data(self, item: dict) -> Dict[str, Any]:
        """
        Map Apify comment result fields to internal schema.
        """
        likes_count = item.get("likesCount", 0)
        if isinstance(likes_count, str):
            likes_count = int(likes_count) if likes_count.isdigit() else 0

        return {
            "comment_id": item.get("id", ""),
            "comment_url": item.get("commentUrl", ""),
            "post_url": item.get("facebookUrl", ""),
            "content": item.get("text", ""),
            "author": item.get("profileName", ""),
            "author_url": item.get("profileUrl", ""),
            "author_id": item.get("profileId", ""),
            "date": item.get("date", ""),
            "likes_count": likes_count,
            "replies_count": item.get("commentsCount", 0),
            "threading_depth": item.get("threadingDepth", 0),
            "reply_to_comment_id": item.get("replyToCommentId"),
            "parent_comment": item.get("parentComment")
        }


facebook_crawler = FacebookApifyCrawler()
