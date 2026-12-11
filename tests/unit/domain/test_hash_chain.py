"""Domain unit tests — HashChain value object.

Tests SHA256 hash chain computation, genesis block, and chain advancement.
"""

from rakshak_verify.domain.value_objects.hash_chain import GENESIS_HASH, HashChain


class TestHashChainGenesis:
    def test_genesis_previous_hash(self):
        genesis = HashChain.genesis()
        assert genesis.previous_chain_hash == GENESIS_HASH
        assert genesis.request_hash == ""
        assert genesis.response_hash == ""

    def test_genesis_chain_hash(self):
        genesis = HashChain.genesis()
        expected = (
            __import__("hashlib").sha256((GENESIS_HASH + "" + "").encode("utf-8")).hexdigest()
        )
        assert genesis.chain_hash() == expected


class TestHashChainAdvancement:
    def test_next_link(self):
        genesis = HashChain.genesis()
        link = genesis.next("req_hash_1", "resp_hash_1")
        assert link.previous_chain_hash == genesis.chain_hash()
        assert link.request_hash == "req_hash_1"
        assert link.response_hash == "resp_hash_1"

    def test_chain_hash_changes_with_different_input(self):
        genesis = HashChain.genesis()
        link1 = genesis.next("req_a", "resp_a")
        link2 = genesis.next("req_b", "resp_b")
        assert link1.chain_hash() != link2.chain_hash()

    def test_chain_hash_is_deterministic(self):
        genesis = HashChain.genesis()
        link1 = genesis.next("req_x", "resp_x")
        link2 = genesis.next("req_x", "resp_x")
        assert link1.chain_hash() == link2.chain_hash()

    def test_three_link_chain(self):
        genesis = HashChain.genesis()
        link1 = genesis.next("req_1", "resp_1")
        link2 = link1.next("req_2", "resp_2")
        link3 = link2.next("req_3", "resp_3")
        assert link2.previous_chain_hash == link1.chain_hash()
        assert link3.previous_chain_hash == link2.chain_hash()


class TestHashChainValidation:
    def test_empty_previous_hash_raises(self):
        import pytest

        with pytest.raises(ValueError):
            HashChain(previous_chain_hash="", request_hash="a", response_hash="b")

    def test_none_previous_hash_raises(self):
        import pytest

        with pytest.raises(ValueError):
            HashChain(previous_chain_hash=None, request_hash="a", response_hash="b")  # type: ignore[arg-type]
