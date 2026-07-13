"""Unit tests for Apify search field normalization (no network)."""

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

from domain.crawler.apify_crawler.facebook import FacebookApifyCrawler  # noqa: E402


def test_map_search_data_camel_case():
    crawler = FacebookApifyCrawler(api_token="apify_test_token_not_real")
    mapped = crawler._map_search_data(
        {
            "postId": "abc",
            "url": "https://facebook.com/posts/1",
            "text": "hello AI",
            "pageName": "TechPage",
            "time": "2026-07-01",
            "likes": 10,
            "comments": 2,
            "shares": 1,
        }
    )
    assert mapped["post_id"] == "abc"
    assert mapped["content"] == "hello AI"
    assert mapped["author"] == "TechPage"
    assert mapped["reactions_count"] == 10
    assert mapped["comments_count"] == 2


def test_map_search_data_snake_case_and_nested_author():
    crawler = FacebookApifyCrawler(api_token="apify_test_token_not_real")
    mapped = crawler._map_search_data(
        {
            "post_id": "xyz",
            "url": "https://facebook.com/posts/2",
            "message": "ứng dụng AI",
            "author": {"id": "1", "name": "AI News"},
            "reactions_count": 5,
            "comments_count": None,
            "shares_count": "3",
            "timestamp": 1710956549,
        }
    )
    assert mapped["post_id"] == "xyz"
    assert mapped["content"] == "ứng dụng AI"
    assert mapped["author"] == "AI News"
    assert mapped["reactions_count"] == 5
    assert mapped["comments_count"] == 0
    assert mapped["shares_count"] == 3
    assert mapped["time"] == "1710956549"


def test_map_search_data_null_counts_do_not_break():
    crawler = FacebookApifyCrawler(api_token="apify_test_token_not_real")
    mapped = crawler._map_search_data(
        {
            "id": "n1",
            "url": None,
            "message": "ok",
            "likes": None,
            "comments": [],
            "shares": {"count": 4},
        }
    )
    assert mapped["post_id"] == "n1"
    assert mapped["url"] == ""
    assert mapped["content"] == "ok"
    assert mapped["reactions_count"] == 0
    assert mapped["comments_count"] == 0
    assert mapped["shares_count"] == 4


def test_map_post_data_rejects_empty_string_timestamp():
    crawler = FacebookApifyCrawler(api_token="apify_test_token_not_real")
    mapped = crawler._map_post_data({"post_id": "p1", "message": "hi"})
    assert mapped["post_id"] == "p1"
    assert mapped["content"] == "hi"
    assert mapped["timestamp"] is None
