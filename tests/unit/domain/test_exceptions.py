"""Domain unit tests — domain exceptions hierarchy."""

from rakshak_verify.domain.exceptions import (
    AuditException,
    ChecksumValidationError,
    DomainException,
    DuplicateRequest,
    EvidenceException,
    InvalidStateTransition,
    ProviderException,
    ProviderResponseError,
    ProviderUnavailableError,
    VerificationException,
)


class TestExceptionHierarchy:
    def test_domain_exception_base(self):
        exc = DomainException("base error")
        assert exc.message == "base error"
        assert str(exc) == "base error"

    def test_verification_exception(self):
        exc = VerificationException("verification error")
        assert exc.code == "verification_error"

    def test_invalid_state_transition(self):
        exc = InvalidStateTransition("PENDING", "VERIFIED")
        assert exc.code == "invalid_state_transition"
        assert exc.current == "PENDING"
        assert exc.target == "VERIFIED"
        assert "PENDING -> VERIFIED" in str(exc)

    def test_duplicate_request(self):
        exc = DuplicateRequest()
        assert exc.code == "duplicate_request"
        exc2 = DuplicateRequest("Custom message")
        assert exc2.message == "Custom message"

    def test_provider_exception_chain(self):
        assert issubclass(ProviderUnavailableError, ProviderException)
        assert issubclass(ProviderResponseError, ProviderException)
        assert issubclass(ChecksumValidationError, ProviderException)

    def test_provider_unavailable_error(self):
        exc = ProviderUnavailableError()
        assert exc.code == "provider_unavailable"

    def test_provider_response_error(self):
        exc = ProviderResponseError()
        assert exc.code == "provider_response_error"

    def test_checksum_validation_error(self):
        exc = ChecksumValidationError()
        assert exc.code == "checksum_validation_error"

    def test_evidence_exception(self):
        exc = EvidenceException("evidence error")
        assert exc.code == "evidence_error"

    def test_audit_exception(self):
        exc = AuditException("audit error")
        assert exc.code == "audit_error"

    def test_all_derive_from_domain_exception(self):
        for exc_cls in [
            VerificationException,
            InvalidStateTransition,
            DuplicateRequest,
            ProviderException,
            ProviderUnavailableError,
            ProviderResponseError,
            ChecksumValidationError,
            EvidenceException,
            AuditException,
        ]:
            assert issubclass(exc_cls, DomainException)
