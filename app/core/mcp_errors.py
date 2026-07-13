"""MCP tool error helpers — keep importable without FastMCP for unit tests."""

from core.exceptions import AppError, ApifyAuthError, ApifyConfigError, ExternalServiceError


def raise_tool_error(exc: Exception) -> None:
    """
    Surface Apify/config failures as tool errors instead of empty result sets.
    FastMCP clients see the message; workflows no longer treat auth failures as '0 posts'.
    """
    if isinstance(exc, (ApifyConfigError, ApifyAuthError, ExternalServiceError, AppError)):
        raise RuntimeError(str(exc)) from exc
    raise exc
