"""Short-term in-memory post store for MCP tools (MongoDB optional).

MCP workflows (search_facebook → get_posts) share process memory within the
running MCP server. MongoDB is not required for that path.
"""

from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from loguru import logger

# Max posts retained in short-term memory (oldest evicted first).
_MEMORY_MAX_POSTS = max(10, int(os.getenv("MEMORY_MAX_POSTS", "500")))
# Soft TTL seconds; 0 = no expiry (still capped by MEMORY_MAX_POSTS).
_MEMORY_TTL_SEC = max(0, int(os.getenv("MEMORY_TTL_SEC", "3600")))
# Optional durable mirror (off by default for MCP-only deployments).
_MONGO_MIRROR = os.getenv("POST_STORE_MIRROR_MONGO", "false").lower() in (
    "1",
    "true",
    "yes",
)


def search_result_to_post_doc(item: Any, *, query: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Map a SearchResult / dict into a posts document."""
    if hasattr(item, "model_dump"):
        data = item.model_dump()
    elif isinstance(item, dict):
        data = item
    else:
        return None

    post_id = (
        data.get("post_id")
        or data.get("postId")
        or data.get("id")
        or data.get("url")
        or data.get("post_url")
    )
    if not post_id:
        return None

    url = data.get("url") or data.get("post_url") or ""
    author = data.get("author") or data.get("page_name") or data.get("pageName")
    if isinstance(author, dict):
        author = author.get("name") or author.get("username")
    reactions = data.get("reactions")
    if not isinstance(reactions, dict):
        reactions = {"total": data.get("reactions_count") or data.get("likes") or 0}

    now = datetime.now().isoformat()
    return {
        "post_id": str(post_id),
        "page_url": data.get("page_url") or url,
        "post_url": url,
        "page_name": author or "",
        "content": data.get("content") or data.get("message") or data.get("text") or "",
        "time": data.get("time") or "",
        "timestamp": data.get("timestamp"),
        "reactions": reactions,
        "comments_count": data.get("comments_count") or 0,
        "shares_count": data.get("shares_count") or 0,
        "media": data.get("media") or [],
        "link": data.get("link"),
        "analysis": data.get("analysis"),
        "comments_analyzed": data.get("comments_analyzed") or 0,
        "saved_at": data.get("saved_at") or now,
        "updated_at": now,
        "source": data.get("source") or "apify_search",
        "search_query": query,
        "_stored_at": time.time(),
    }


class InMemoryPostStore:
    """Process-local short-term memory for crawled/searched posts."""

    def __init__(self, max_posts: int = _MEMORY_MAX_POSTS, ttl_sec: int = _MEMORY_TTL_SEC):
        self._max_posts = max_posts
        self._ttl_sec = ttl_sec
        self._lock = threading.RLock()
        # post_id → doc (insertion/update order for eviction)
        self._posts: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()

    def clear(self) -> None:
        with self._lock:
            self._posts.clear()

    def _expired(self, doc: Dict[str, Any]) -> bool:
        if self._ttl_sec <= 0:
            return False
        stored_at = float(doc.get("_stored_at") or 0)
        return stored_at > 0 and (time.time() - stored_at) > self._ttl_sec

    def _purge_locked(self) -> None:
        if self._ttl_sec > 0:
            expired_keys = [k for k, v in self._posts.items() if self._expired(v)]
            for k in expired_keys:
                del self._posts[k]
        while len(self._posts) > self._max_posts:
            self._posts.popitem(last=False)

    def upsert(self, posts: List[Any], *, query: Optional[str] = None) -> Tuple[int, int, int]:
        """Upsert into memory. Returns (saved, updated, skipped)."""
        saved = 0
        updated = 0
        skipped = 0
        with self._lock:
            for raw in posts:
                doc = search_result_to_post_doc(raw, query=query)
                if not doc:
                    skipped += 1
                    continue
                post_id = doc["post_id"]
                if post_id in self._posts:
                    prev = self._posts.pop(post_id)
                    doc["saved_at"] = prev.get("saved_at") or doc["saved_at"]
                    self._posts[post_id] = doc
                    updated += 1
                else:
                    self._posts[post_id] = doc
                    saved += 1
            self._purge_locked()
        logger.info(
            f"memory upsert: saved={saved} updated={updated} skipped={skipped} "
            f"size={len(self._posts)}"
        )
        return saved, updated, skipped

    def list_posts(
        self,
        *,
        limit: int = 10,
        page_name: Optional[str] = None,
        sentiment: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        with self._lock:
            self._purge_locked()
            items = list(reversed(self._posts.values()))  # newest first

        out: List[Dict[str, Any]] = []
        page_name_l = page_name.lower() if page_name else None
        for doc in items:
            if page_name_l:
                name = (doc.get("page_name") or "").lower()
                if page_name_l not in name:
                    continue
            if sentiment:
                analysis = doc.get("analysis") or {}
                if (analysis.get("sentiment") or "").lower() != sentiment.lower():
                    continue
            # Strip internal fields for API responses
            public = {k: v for k, v in doc.items() if not k.startswith("_")}
            out.append(public)
            if len(out) >= max(1, limit):
                break
        return out

    def size(self) -> int:
        with self._lock:
            self._purge_locked()
            return len(self._posts)


# Process-wide short-term memory (one MCP server process).
memory_post_store = InMemoryPostStore()


async def upsert_posts(
    posts: List[Any],
    *,
    query: Optional[str] = None,
) -> Tuple[int, int, int]:
    """
    Upsert posts into short-term memory (and optionally MongoDB).

    Returns (saved_count, updated_count, skipped_count).
    """
    saved, updated, skipped = memory_post_store.upsert(posts, query=query)

    if _MONGO_MIRROR:
        try:
            mongo_saved, mongo_updated, mongo_skipped = await _upsert_posts_mongo(
                posts, query=query
            )
            logger.info(
                f"mongo mirror: saved={mongo_saved} updated={mongo_updated} skipped={mongo_skipped}"
            )
        except Exception as e:
            logger.warning(f"Mongo mirror skipped/failed: {e}")

    return saved, updated, skipped


async def list_stored_posts(
    *,
    limit: int = 10,
    page_name: Optional[str] = None,
    sentiment: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], str]:
    """
    List posts from short-term memory first.

    Returns (posts, source) where source is 'memory' or 'database'.
    """
    mem = memory_post_store.list_posts(
        limit=limit, page_name=page_name, sentiment=sentiment
    )
    if mem:
        return mem, "memory"

    if _MONGO_MIRROR or os.getenv("MONGODB_URL") or os.getenv("MONGODB_URI"):
        try:
            docs = await _list_posts_mongo(
                limit=limit, page_name=page_name, sentiment=sentiment
            )
            if docs:
                return docs, "database"
        except Exception as e:
            logger.warning(f"Mongo list failed (memory empty): {e}")

    return [], "memory"


async def _upsert_posts_mongo(
    posts: List[Any],
    *,
    query: Optional[str] = None,
) -> Tuple[int, int, int]:
    from core.database import get_database

    db = await get_database()
    collection = db["posts"]
    saved = 0
    updated = 0
    skipped = 0

    for raw in posts:
        doc = search_result_to_post_doc(raw, query=query)
        if not doc:
            skipped += 1
            continue
        post_id = doc["post_id"]
        public = {k: v for k, v in doc.items() if not k.startswith("_")}
        existing = await collection.find_one({"post_id": post_id})
        if existing:
            await collection.update_one(
                {"post_id": post_id},
                {
                    "$set": {
                        **{k: public[k] for k in (
                            "content",
                            "page_name",
                            "post_url",
                            "page_url",
                            "time",
                            "timestamp",
                            "reactions",
                            "comments_count",
                            "shares_count",
                            "updated_at",
                            "source",
                        )},
                        "search_query": query,
                    }
                },
            )
            updated += 1
        else:
            await collection.insert_one(public)
            saved += 1
    return saved, updated, skipped


async def _list_posts_mongo(
    *,
    limit: int = 10,
    page_name: Optional[str] = None,
    sentiment: Optional[str] = None,
) -> List[Dict[str, Any]]:
    from core.database import get_database

    db = await get_database()
    collection = db["posts"]
    query: Dict[str, Any] = {}
    if sentiment:
        query["analysis.sentiment"] = sentiment
    if page_name:
        query["page_name"] = {"$regex": page_name, "$options": "i"}
    cursor = collection.find(query).sort("saved_at", -1).limit(limit)
    results = await cursor.to_list(length=limit)
    for doc in results:
        if "_id" in doc:
            doc["_id"] = str(doc["_id"])
    return results
