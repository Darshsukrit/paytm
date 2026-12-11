"""Infrastructure unit tests — Paytm status mapping."""

from rakshak_verify.domain.value_objects.verification_state import VerificationState
from rakshak_verify.infrastructure.adapters.paytm.mapping import map_paytm_status


class TestPaytmMapping:
    def test_txn_success(self):
        assert map_paytm_status("TXN_SUCCESS") == VerificationState.VERIFIED

    def test_txn_failure(self):
        assert map_paytm_status("TXN_FAILURE") == VerificationState.MISMATCH

    def test_pending(self):
        assert map_paytm_status("PENDING") == VerificationState.PENDING

    def test_no_record_found(self):
        assert map_paytm_status("NO_RECORD_FOUND") == VerificationState.NOT_FOUND

    def test_user_requested_refund(self):
        assert map_paytm_status("USER_REQUESTED_REFUND") == VerificationState.MISMATCH

    def test_unknown_status_unverifiable(self):
        assert map_paytm_status("UNKNOWN_STATUS") == VerificationState.UNVERIFIABLE

    def test_empty_status_unverifiable(self):
        assert map_paytm_status("") == VerificationState.UNVERIFIABLE
