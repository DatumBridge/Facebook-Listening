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
