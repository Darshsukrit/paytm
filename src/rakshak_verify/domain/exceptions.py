"""Domain exception hierarchy.

All domain-layer errors derive from DomainException. Application and
infrastructure layers translate these into appropriate HTTP responses
(RFC 7807 Problem Details) without leaking internals.
"""


class DomainException(Exception):
    """Base exception for all domain-layer errors."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class VerificationException(DomainException):
    """Raised when a verification request or state transition is invalid."""

    def __init__(self, message: str, code: str = "verification_error") -> None:
        super().__init__(message)
        self.code = code


class InvalidStateTransition(VerificationException):
    """Raised when a state transition is not allowed by the state machine."""

    def __init__(self, current: str, target: str) -> None:
        message = f"Invalid state transition: {current} -> {target}"
        super().__init__(message, code="invalid_state_transition")
        self.current = current
        self.target = target


class DuplicateRequest(VerificationException):
    """Raised when an idempotency key is reused with different parameters."""

    def __init__(self, message: str = "Duplicate request with same idempotency key") -> None:
        super().__init__(message, code="duplicate_request")


class ProviderException(DomainException):
    """Base exception for provider (Paytm) adapter errors."""

    def __init__(self, message: str, code: str = "provider_error") -> None:
        super().__init__(message)
        self.code = code


class ProviderUnavailableError(ProviderException):
    """Raised when the Paytm provider cannot be reached."""

    def __init__(self, message: str = "Paytm provider unavailable") -> None:
        super().__init__(message, code="provider_unavailable")


class ProviderResponseError(ProviderException):
    """Raised when the Paytm provider returns an error response."""

    def __init__(self, message: str = "Paytm provider returned an error") -> None:
        super().__init__(message, code="provider_response_error")


class ChecksumValidationError(ProviderException):
    """Raised when a Paytm checksum/signature fails validation."""

    def __init__(self, message: str = "Paytm checksum validation failed") -> None:
        super().__init__(message, code="checksum_validation_error")


class EvidenceException(DomainException):
    """Base exception for evidence storage errors."""

    def __init__(self, message: str, code: str = "evidence_error") -> None:
        super().__init__(message)
        self.code = code


class AuditException(DomainException):
    """Base exception for audit logging errors."""

    def __init__(self, message: str, code: str = "audit_error") -> None:
        super().__init__(message)
        self.code = code
