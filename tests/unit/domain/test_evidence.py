"""Domain unit tests — Evidence entity chain integrity.

Tests that Evidence.verify_chain_integrity() correctly validates
SHA256 hash chain links.
"""

from rakshak_verify.domain.entities.evidence import Evidence


class TestEvidenceCreation:
    def test_create_evidence_link(self):
        evidence = Evidence.create(
            verification_id="ver_1",
            previous_chain_hash="genesis",
            request_hash="req_hash",
            response_hash="resp_hash",
            raw_request="{}",
            raw_response="{}",
        )
        assert evidence.verification_id == "ver_1"
        assert evidence.previous_chain_hash == "genesis"
        assert evidence.request_hash == "req_hash"
        assert evidence.response_hash == "resp_hash"
        assert evidence.chain_hash != ""
        assert len(evidence.chain_hash) == 64  # SHA256 hex = 64 chars


class TestEvidenceChainIntegrity:
    def test_valid_chain_link(self):
        evidence = Evidence.create(
            verification_id="ver_1",
            previous_chain_hash="genesis",
            request_hash="req_hash",
            response_hash="resp_hash",
            raw_request="{}",
            raw_response="{}",
        )
        assert evidence.verify_chain_integrity() is True

    def test_tampered_chain_hash_fails(self):
        evidence = Evidence.create(
            verification_id="ver_1",
            previous_chain_hash="genesis",
            request_hash="req_hash",
            response_hash="resp_hash",
            raw_request="{}",
            raw_response="{}",
        )
        # Tamper with the stored chain_hash
        evidence.chain_hash = "tampered_hash"
        assert evidence.verify_chain_integrity() is False

    def test_tampered_request_hash_fails(self):
        evidence = Evidence.create(
            verification_id="ver_1",
            previous_chain_hash="genesis",
            request_hash="req_hash",
            response_hash="resp_hash",
            raw_request="{}",
            raw_response="{}",
        )
        evidence.request_hash = "different_hash"
        assert evidence.verify_chain_integrity() is False

    def test_tampered_response_hash_fails(self):
        evidence = Evidence.create(
            verification_id="ver_1",
            previous_chain_hash="genesis",
            request_hash="req_hash",
            response_hash="resp_hash",
            raw_request="{}",
            raw_response="{}",
        )
        evidence.response_hash = "different_hash"
        assert evidence.verify_chain_integrity() is False

    def test_tampered_previous_hash_fails(self):
        evidence = Evidence.create(
            verification_id="ver_1",
            previous_chain_hash="genesis",
            request_hash="req_hash",
            response_hash="resp_hash",
            raw_request="{}",
            raw_response="{}",
        )
        evidence.previous_chain_hash = "different_prev"
        assert evidence.verify_chain_integrity() is False


class TestEvidenceChainLinking:
    def test_chain_links_are_immutable_by_design(self):
        # Evidence is a dataclass with slots=True (not frozen) so fields
        # CAN be mutated, but verify_chain_integrity() detects tampering.
        e1 = Evidence.create(
            verification_id="ver_1",
            previous_chain_hash="genesis",
            request_hash="req_1",
            response_hash="resp_1",
            raw_request="{}",
            raw_response="{}",
        )
        e2 = Evidence.create(
            verification_id="ver_1",
            previous_chain_hash=e1.chain_hash,
            request_hash="req_2",
            response_hash="resp_2",
            raw_request="{}",
            raw_response="{}",
        )
        assert e2.verify_chain_integrity() is True
        # Tamper with e1's chain_hash breaks e2's previous_chain_hash reference
        e1.chain_hash = "tampered"
        assert e2.verify_chain_integrity() is True  # e2 still valid on its own
        # But e1 itself is now invalid
        assert e1.verify_chain_integrity() is False
