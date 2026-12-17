"""Tests for pure-Python Ed25519 verification, Base58, and 1-Click quote signature verification."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from bnb_near_confidential_intents.crypto import (
    ONE_CLICK_MANAGER_PUB_KEY,
    b58decode,
    b58encode,
    canonical_json,
    compute_1click_quote_hash,
    decode_ed25519_prefixed,
    ed25519_verify,
    verify_1click_quote_signature,
)

RECEIPT_PATH = Path(__file__).resolve().parent.parent / "docs" / "live_1click_receipt.json"


def test_base58_roundtrip_leading_zeros() -> None:
    raw = b"\x00\x00hello-near-intents"
    enc = b58encode(raw)
    assert enc.startswith("11")
    assert b58decode(enc) == raw
    with pytest.raises(ValueError):
        b58decode("0OIl")


def test_canonical_json_sorted_and_compact() -> None:
    assert canonical_json({"b": 1, "a": {"z": True, "m": 2}}) == '{"a":{"m":2,"z":true},"b":1}'


def test_live_1click_quote_signatures_verify_and_tamper_fails() -> None:
    receipt = json.loads(RECEIPT_PATH.read_text(encoding="utf-8"))
    quotes = receipt["live_1click_snapshot"]["live_quotes"]
    assert len(quotes) == 3

    for entry in quotes:
        resp = entry["response"]
        ok, q_hash = verify_1click_quote_signature(resp, ONE_CLICK_MANAGER_PUB_KEY)
        assert ok is True
        assert q_hash == entry["quote_hash"]
        assert q_hash == compute_1click_quote_hash(resp)

        # Mutate amountOut by 1 unit -> signature verification MUST fail closed
        tampered = copy.deepcopy(resp)
        tampered["quote"]["amountOut"] = str(int(tampered["quote"]["amountOut"]) + 1)
        ok_tampered, _ = verify_1click_quote_signature(tampered, ONE_CLICK_MANAGER_PUB_KEY)
        assert ok_tampered is False

        # Wrong public key -> MUST fail closed
        wrong_pub = "ed25519:" + b58encode(b"\x01" * 32)
        ok_wrong_key, _ = verify_1click_quote_signature(resp, wrong_pub)
        assert ok_wrong_key is False


def test_ed25519_verify_rejects_malformed_lengths() -> None:
    pub = decode_ed25519_prefixed(ONE_CLICK_MANAGER_PUB_KEY)
    assert len(pub) == 32
    assert ed25519_verify(pub[:31], b"msg", b"\x00" * 64) is False
    assert ed25519_verify(pub, b"msg", b"\x00" * 63) is False
