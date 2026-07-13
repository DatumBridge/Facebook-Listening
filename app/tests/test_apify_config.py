"""Unit tests for Apify config / auth fail-fast behavior (no network required)."""

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

# Ensure app/ is on path (same as mcp_server)
APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

from core.exceptions import (  # noqa: E402
    ApifyAuthError,
    ApifyConfigError,
    ExternalServiceError,
)
from core.mcp_errors import raise_tool_error as _raise_tool_error  # noqa: E402
from domain.crawler.apify_crawler.facebook import (  # noqa: E402
    FacebookApifyCrawler,
    _is_auth_failure,
    _normalize_apify_obj,
    _run_ids,
    _sanitize_error_detail,
)


async def _empty_async_iter():
    if False:  # pragma: no cover
        yield None


async def _items_async_iter(items):
    for item in items:
        yield item


def test_normalize_apify_run_model_snake_case_fields():
    """apify-client 3.x returns Run models with default_dataset_id — must not raise."""

    class FakeRun:
        def model_dump(self, by_alias=True, mode="python"):
            if by_alias:
                return {
                    "id": "Qj4AuMq5xBXPauqnx",
                    "defaultDatasetId": "Fnsyh5GRqYPNWXEwO",
                    "status": "SUCCEEDED",
                }
            return {
                "id": "Qj4AuMq5xBXPauqnx",
                "default_dataset_id": "Fnsyh5GRqYPNWXEwO",
                "status": "SUCCEEDED",
            }

    run = FakeRun()
    data = _normalize_apify_obj(run)
    assert data["id"] == "Qj4AuMq5xBXPauqnx"
    assert data["defaultDatasetId"] == "Fnsyh5GRqYPNWXEwO"
    assert _run_ids(run) == ("Qj4AuMq5xBXPauqnx", "Fnsyh5GRqYPNWXEwO")


def test_search_accepts_run_model_not_only_dict(monkeypatch):
    monkeypatch.setenv("APIFY_API_TOKEN", "apify_test_token_not_real")
    import domain.crawler.apify_crawler.facebook as fb_mod

    monkeypatch.setattr(fb_mod, "_DATASET_READ_ATTEMPTS", 1)
    monkeypatch.setattr(fb_mod, "_DATASET_READ_INITIAL_DELAY_SEC", 0)

    class FakeRun:
        def model_dump(self, by_alias=True, mode="python"):
            payload = {
                "id": "Qj4AuMq5xBXPauqnx",
                "default_dataset_id": "Fnsyh5GRqYPNWXEwO",
                "status": "SUCCEEDED",
            }
            if by_alias:
                return {
                    "id": "Qj4AuMq5xBXPauqnx",
                    "defaultDatasetId": "Fnsyh5GRqYPNWXEwO",
                    "status": "SUCCEEDED",
                }
            return payload

    crawler = FacebookApifyCrawler()
    sample = {
        "post_id": "1",
        "message": "AI trend",
        "url": "https://facebook.com/p/1",
        "author": {"name": "Page"},
    }
    mock_actor = MagicMock()
    mock_actor.call = AsyncMock(return_value=FakeRun())
    mock_dataset = MagicMock()
    mock_dataset.iterate_items = MagicMock(return_value=_items_async_iter([sample]))
    mock_dataset.get = AsyncMock(return_value={"itemCount": 1})
    mock_run = MagicMock()
    mock_run.dataset.return_value = mock_dataset
    mock_client = MagicMock()
    mock_client.actor.return_value = mock_actor
    mock_client.dataset.return_value = mock_dataset
    mock_client.run.return_value = mock_run
    crawler.client = mock_client

    async def _run():
        result = await crawler.search(query="AI", max_posts=5)
        assert result["results_count"] == 1
        assert result["run_id"] == "Qj4AuMq5xBXPauqnx"
        assert result["dataset_id"] == "Fnsyh5GRqYPNWXEwO"
        assert result["results"][0]["content"] == "AI trend"

    asyncio.run(_run())


def test_missing_token_raises_config_error(monkeypatch):
    monkeypatch.delenv("APIFY_API_TOKEN", raising=False)
    crawler = FacebookApifyCrawler(api_token=None)
    with pytest.raises(ApifyConfigError, match="APIFY_API_TOKEN"):
        crawler._require_client()


def test_missing_token_search_raises(monkeypatch):
    monkeypatch.delenv("APIFY_API_TOKEN", raising=False)
    crawler = FacebookApifyCrawler(api_token=None)

    async def _run():
        with pytest.raises(ApifyConfigError, match="APIFY_API_TOKEN"):
            await crawler.search(query="test", max_posts=1)

    asyncio.run(_run())


def test_missing_token_crawl_profile_raises(monkeypatch):
    monkeypatch.delenv("APIFY_API_TOKEN", raising=False)
    crawler = FacebookApifyCrawler(api_token=None)

    async def _run():
        with pytest.raises(ApifyConfigError, match="APIFY_API_TOKEN"):
            await crawler.crawl_profile("https://www.facebook.com/example")

    asyncio.run(_run())


def test_lazy_init_from_env(monkeypatch):
    monkeypatch.delenv("APIFY_API_TOKEN", raising=False)
    crawler = FacebookApifyCrawler(api_token=None)
    assert crawler.client is None

    monkeypatch.setenv("APIFY_API_TOKEN", "apify_test_token_not_real")
    client = crawler._require_client()
    assert client is not None
    assert crawler.api_token == "apify_test_token_not_real"


@pytest.mark.parametrize(
    "message",
    [
        "401 Unauthorized",
        "HTTP 403 Forbidden",
        "authentication failed",
        "invalid token provided",
        "token is invalid",
    ],
)
def test_is_auth_failure_true(message):
    assert _is_auth_failure(Exception(message)) is True


@pytest.mark.parametrize(
    "message",
    [
        "timeout waiting for actor",
        "HTTP 429 rate limit",
        "HTTP 500 internal error",
        "dataset not found",
    ],
)
def test_is_auth_failure_false(message):
    assert _is_auth_failure(Exception(message)) is False


def test_raise_apify_failure_auth():
    crawler = FacebookApifyCrawler(api_token="apify_test_token_not_real")
    with pytest.raises(ApifyAuthError, match="rejected the API token"):
        crawler._raise_apify_failure("search", Exception("401 Unauthorized"))


def test_raise_apify_failure_external():
    crawler = FacebookApifyCrawler(api_token="apify_test_token_not_real")
    with pytest.raises(ExternalServiceError, match="Apify search failed"):
        crawler._raise_apify_failure("search", Exception("timeout waiting for actor"))


def test_sanitize_redacts_token_prefix():
    detail = _sanitize_error_detail(
        Exception("bad auth apify_api_ABCDEFG1234567890 in request")
    )
    assert "apify_api_ABCDEFG" not in detail
    assert "[REDACTED_TOKEN]" in detail


def test_sanitize_redacts_bearer_token():
    detail = _sanitize_error_detail(
        Exception("Authorization: Bearer sk-live-super-secret-value failed")
    )
    assert "sk-live-super-secret-value" not in detail
    assert "Bearer [REDACTED]" in detail


def test_sanitize_truncates_long_detail():
    detail = _sanitize_error_detail(Exception("x" * 250))
    assert len(detail) <= 201  # 200 chars + ellipsis
    assert detail.endswith("…")


def test_raise_apify_failure_does_not_echo_raw_token():
    crawler = FacebookApifyCrawler(api_token="apify_test_token_not_real")
    with pytest.raises(ApifyAuthError) as exc_info:
        crawler._raise_apify_failure(
            "search",
            Exception("unauthorized apify_api_SECRETOKEN123456789"),
        )
    assert "apify_api_SECRETOKEN" not in str(exc_info.value)


def test_raise_apify_failure_does_not_echo_bearer():
    crawler = FacebookApifyCrawler(api_token="apify_test_token_not_real")
    with pytest.raises(ApifyAuthError) as exc_info:
        crawler._raise_apify_failure(
            "search",
            Exception("401 Unauthorized Bearer eyJhbGciOiJIUzI1NiJ9.payload"),
        )
    assert "eyJhbGciOiJIUzI1NiJ9" not in str(exc_info.value)
    assert "Bearer [REDACTED]" in str(exc_info.value)


def test_raise_tool_error_wraps_config():
    with pytest.raises(RuntimeError, match="APIFY_API_TOKEN"):
        _raise_tool_error(ApifyConfigError("APIFY_API_TOKEN is not set"))


def test_raise_tool_error_wraps_auth():
    with pytest.raises(RuntimeError, match="rejected"):
        _raise_tool_error(ApifyAuthError("Apify rejected the API token"))


def test_raise_tool_error_wraps_external():
    with pytest.raises(RuntimeError, match="Apify search failed"):
        _raise_tool_error(ExternalServiceError("Apify search failed. Detail: timeout"))


def test_raise_tool_error_rethrows_unexpected():
    with pytest.raises(ValueError, match="boom"):
        _raise_tool_error(ValueError("boom"))

def test_search_auth_failure_raises_not_empty(monkeypatch):
    monkeypatch.setenv("APIFY_API_TOKEN", "apify_test_token_not_real")
    crawler = FacebookApifyCrawler()

    mock_actor = MagicMock()
    mock_actor.call = AsyncMock(side_effect=Exception("401 Unauthorized"))
    mock_client = MagicMock()
    mock_client.actor.return_value = mock_actor
    crawler.client = mock_client

    async def _run():
        with pytest.raises(ApifyAuthError):
            await crawler.search(query="brand", max_posts=1)

    asyncio.run(_run())


def test_verify_connection_auth_failure(monkeypatch):
    monkeypatch.setenv("APIFY_API_TOKEN", "apify_test_token_not_real")
    crawler = FacebookApifyCrawler()
    mock_user = MagicMock()
    mock_user.get = AsyncMock(side_effect=Exception("403 Forbidden"))
    mock_client = MagicMock()
    mock_client.user.return_value = mock_user
    crawler.client = mock_client

    async def _run():
        with pytest.raises(ApifyAuthError):
            await crawler.verify_connection()

    asyncio.run(_run())


def _mock_successful_empty_run(crawler: FacebookApifyCrawler, run_id: str = "run-empty"):
    """Actor call succeeds; dataset has zero items."""
    mock_actor = MagicMock()
    mock_actor.call = AsyncMock(
        return_value={"id": run_id, "defaultDatasetId": "ds-empty", "status": "SUCCEEDED"}
    )
    mock_dataset = MagicMock()
    mock_dataset.iterate_items = MagicMock(return_value=_empty_async_iter())
    mock_dataset.get = AsyncMock(return_value={"itemCount": 0})
    mock_run = MagicMock()
    mock_run.dataset.return_value = mock_dataset
    mock_run.get = AsyncMock(
        return_value={"id": run_id, "defaultDatasetId": "ds-empty", "status": "SUCCEEDED"}
    )
    mock_client = MagicMock()
    mock_client.actor.return_value = mock_actor
    mock_client.dataset.return_value = mock_dataset
    mock_client.run.return_value = mock_run
    crawler.client = mock_client
    return mock_client


def test_search_successful_empty_dataset_returns_zero_not_error(monkeypatch):
    """ADR-0001: successful Apify run with zero items is empty success, not a tool error."""
    monkeypatch.setenv("APIFY_API_TOKEN", "apify_test_token_not_real")
    import domain.crawler.apify_crawler.facebook as fb_mod

    monkeypatch.setattr(fb_mod, "_DATASET_READ_ATTEMPTS", 1)
    monkeypatch.setattr(fb_mod, "_DATASET_READ_INITIAL_DELAY_SEC", 0)

    crawler = FacebookApifyCrawler()
    _mock_successful_empty_run(crawler)

    async def _run():
        result = await crawler.search(query="no-matches-expected", max_posts=5)
        assert result["results_count"] == 0
        assert result["results"] == []
        assert result["query"] == "no-matches-expected"
        assert result["source"] == "apify"

    asyncio.run(_run())


def test_search_retries_until_dataset_items_appear(monkeypatch):
    """Regression: Console can show rows while first iterate_items() is still empty."""
    monkeypatch.setenv("APIFY_API_TOKEN", "apify_test_token_not_real")
    import domain.crawler.apify_crawler.facebook as fb_mod

    monkeypatch.setattr(fb_mod, "_DATASET_READ_ATTEMPTS", 3)
    monkeypatch.setattr(fb_mod, "_DATASET_READ_INITIAL_DELAY_SEC", 0)

    crawler = FacebookApifyCrawler()
    run_id = "nW7YGfUv1azNyE9tY"
    sample = {
        "post_id": "27803404709248910",
        "url": "https://www.facebook.com/x/posts/1",
        "message": "AI Automation 2026",
        "author": {"name": "AI Page"},
        "reactions_count": 2,
        "comments_count": 1,
        "timestamp": 1778402470,
    }

    mock_actor = MagicMock()
    mock_actor.call = AsyncMock(
        return_value={"id": run_id, "defaultDatasetId": "ds-1", "status": "SUCCEEDED"}
    )
    mock_dataset = MagicMock()
    # First two reads empty; third returns the Console rows
    mock_dataset.iterate_items = MagicMock(
        side_effect=[
            _empty_async_iter(),
            _empty_async_iter(),
            _items_async_iter([sample]),
        ]
    )
    mock_dataset.get = AsyncMock(
        side_effect=[
            {"itemCount": 5},
            {"itemCount": 5},
            {"itemCount": 5},
        ]
    )
    mock_run = MagicMock()
    mock_run.dataset.return_value = mock_dataset
    mock_client = MagicMock()
    mock_client.actor.return_value = mock_actor
    mock_client.dataset.return_value = mock_dataset
    mock_client.run.return_value = mock_run
    crawler.client = mock_client

    async def _run():
        result = await crawler.search(query="trend ứng dụng AI", max_posts=5)
        assert result["results_count"] == 1
        assert result["run_id"] == run_id
        assert result["results"][0]["content"] == "AI Automation 2026"
        assert result["results"][0]["post_id"] == "27803404709248910"
        assert result["results"][0]["author"] == "AI Page"

    asyncio.run(_run())


def test_crawl_profile_successful_empty_dataset_returns_zero_not_error(monkeypatch):
    monkeypatch.setenv("APIFY_API_TOKEN", "apify_test_token_not_real")
    import domain.crawler.apify_crawler.facebook as fb_mod

    monkeypatch.setattr(fb_mod, "_DATASET_READ_ATTEMPTS", 1)
    monkeypatch.setattr(fb_mod, "_DATASET_READ_INITIAL_DELAY_SEC", 0)

    crawler = FacebookApifyCrawler()
    _mock_successful_empty_run(crawler)

    async def _run():
        result = await crawler.crawl_profile(
            "https://www.facebook.com/example", results_limit=5
        )
        assert result["posts_count"] == 0
        assert result["posts"] == []
        assert result["source"] == "apify"

    asyncio.run(_run())
