"""Unit tests for post store mapping / upsert helpers (no Mongo required for mapping)."""

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

from core.post_store import search_result_to_post_doc  # noqa: E402
from schemas.mcp_models import SearchResult  # noqa: E402


def test_search_result_model_to_doc():
    item = SearchResult(
        post_id="27803404709248910",
        url="https://www.facebook.com/x/posts/1",
        content="AI Automation 2026",
        author="AI Page",
        time="1778402470",
        reactions_count=2,
        comments_count=1,
        shares_count=0,
    )
    doc = search_result_to_post_doc(item, query="trend AI")
    assert doc is not None
    assert doc["post_id"] == "27803404709248910"
    assert doc["content"] == "AI Automation 2026"
    assert doc["page_name"] == "AI Page"
    assert doc["reactions"]["total"] == 2
    assert doc["search_query"] == "trend AI"
    assert doc["source"] == "apify_search"


def test_search_result_dict_url_fallback_as_id():
    doc = search_result_to_post_doc(
        {
            "url": "https://facebook.com/p/9",
            "content": "hello",
            "author": "X",
        }
    )
    assert doc is not None
    assert doc["post_id"] == "https://facebook.com/p/9"
    assert doc["post_url"] == "https://facebook.com/p/9"
    assert doc["content"] == "hello"
    assert doc["page_name"] == "X"


def test_search_result_skips_empty():
    assert search_result_to_post_doc({}) is None
    assert search_result_to_post_doc({"content": "no id"}) is None
