class AppError(Exception):
    """Base error for application"""
    pass

class ResourceNotFoundError(AppError):
    """Resource not found"""
    pass

class ExternalServiceError(AppError):
    """External service failure (e.g. database, facebook)"""
    pass

class AuthenticationError(AppError):
    """Authentication failed"""
    pass


class ApifyConfigError(AuthenticationError):
    """APIFY_API_TOKEN missing or client not initialized."""
    pass


class ApifyAuthError(AuthenticationError):
    """Apify rejected the API token (invalid, expired, or revoked)."""
    pass
