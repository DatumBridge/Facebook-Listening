"""Unit tests for in-memory short-term post store."""

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

from core.post_store import (  # noqa: E402
    InMemoryPostStore,
    memory_post_store,
    search_result_to_post_doc,
)
from schemas.mcp_models import SearchResult  # noqa: E402


def setup_function():
    memory_post_store.clear()


def test_memory_upsert_and_list():
    store = InMemoryPostStore(max_posts=10, ttl_sec=0)
    saved, updated, skipped = store.upsert(
        [
            SearchResult(
                post_id="p1",
                url="https://facebook.com/p/1",
                content="AI trend",
                author="Page A",
                reactions_count=3,
            ),
            {"post_id": "p2", "url": "https://facebook.com/p/2", "content": "hello"},
        ],
        query="AI",
    )
    assert saved == 2
    assert updated == 0
    assert skipped == 0
    assert store.size() == 2

    saved2, updated2, _ = store.upsert(
        [{"post_id": "p1", "content": "AI trend updated", "url": "https://facebook.com/p/1"}],
        query="AI",
    )
    assert saved2 == 0
    assert updated2 == 1

    items = store.list_posts(limit=10)
    assert len(items) == 2
    assert items[0]["post_id"] in ("p1", "p2")
    by_id = {i["post_id"]: i for i in items}
    assert by_id["p1"]["content"] == "AI trend updated"
    assert by_id["p1"]["search_query"] == "AI"


def test_memory_page_name_filter():
    store = InMemoryPostStore(max_posts=10, ttl_sec=0)
    store.upsert(
        [
            {"post_id": "1", "page_name": "VPBank", "content": "a", "url": "u1"},
            {"post_id": "2", "page_name": "Other", "content": "b", "url": "u2"},
        ]
    )
    items = store.list_posts(limit=10, page_name="vpbank")
    assert len(items) == 1
    assert items[0]["post_id"] == "1"


def test_memory_eviction():
    store = InMemoryPostStore(max_posts=2, ttl_sec=0)
    store.upsert([{"post_id": "a", "url": "a", "content": "1"}])
    store.upsert([{"post_id": "b", "url": "b", "content": "2"}])
    store.upsert([{"post_id": "c", "url": "c", "content": "3"}])
    assert store.size() == 2
    ids = {p["post_id"] for p in store.list_posts(limit=10)}
    assert "a" not in ids
    assert ids == {"b", "c"}


def test_search_result_to_post_doc_still_works():
    doc = search_result_to_post_doc(
        SearchResult(post_id="x", url="u", content="c", author="A")
    )
    assert doc["post_id"] == "x"
    assert doc["page_name"] == "A"
