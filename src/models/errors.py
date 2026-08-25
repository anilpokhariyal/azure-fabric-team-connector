"""Domain and HTTP exceptions."""

from __future__ import annotations


class AppError(Exception):
    """Base application error with HTTP status and stable code."""

    def __init__(self, message: str, *, status_code: int = 500, code: str = "internal_error") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class ValidationError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=400, code="validation_error")


class AuthError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=401, code="auth_error")


class RateLimitError(AppError):
    def __init__(self, message: str = "Rate limit exceeded") -> None:
        super().__init__(message, status_code=429, code="rate_limit")


class FabricAgentError(AppError):
    def __init__(self, message: str, *, status_code: int = 502, retryable: bool = False) -> None:
        super().__init__(message, status_code=status_code, code="fabric_agent_error")
        self.retryable = retryable


class FabricAgentTimeoutError(FabricAgentError):
    def __init__(self, message: str = "Fabric agent request timed out") -> None:
        super().__init__(message, status_code=504, retryable=True)
