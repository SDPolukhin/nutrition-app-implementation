class DomainError(Exception):
    """Base class for all domain errors raised by service layers."""

    code: str = "INTERNAL_ERROR"
    http_status: int = 500

    def __init__(self, message: str, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ResourceNotFoundError(DomainError):
    code = "RESOURCE_NOT_FOUND"
    http_status = 404


class ValidationFailedError(DomainError):
    code = "VALIDATION_FAILED"
    http_status = 400


class AuthorizationError(DomainError):
    code = "FORBIDDEN"
    http_status = 403


class AuthenticationError(DomainError):
    code = "UNAUTHENTICATED"
    http_status = 401


class ConflictError(DomainError):
    code = "CONFLICT"
    http_status = 409


class ExternalServiceError(DomainError):
    code = "EXTERNAL_SERVICE_ERROR"
    http_status = 502
