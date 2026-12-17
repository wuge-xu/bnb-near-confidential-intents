"""Tests for Confidential Intent Envelope sealing, bucketing, slippage bounds, and commit-reveal."""

from __future__ import annotations

import dataclasses

import pytest

from bnb_near_confidential_intents.envelope import (
    build_solver_rfq_payload,
    classify_amount_bucket,
    seal_intent,
    verify_reveal,
)


def test_amount_bucket_quantization() -> None:
    assert classify_amount_bucket(12.5) == "TIER_MICRO_0_50"
    assert classify_amount_bucket(50.0) == "TIER_RETAIL_50_500"
    assert classify_amount_bucket(499.99) == "TIER_RETAIL_50_500"
    assert classify_amount_bucket(1500.0) == "TIER_MID_500_5000"
    assert classify_amount_bucket(9999.0) == "TIER_WHALE_5000_PLUS"
    with pytest.raises(ValueError):
        classify_amount_bucket(-1.0)


def test_seal_and_reveal_roundtrip_and_tamper_detection() -> None:
    env, sec = seal_intent(
        intent_id="test-intent-01",
        origin_asset="nep141:bnb.omdep.near",
        destination_asset="nep141:wrap.near",
        exact_amount_raw="100000000000000000",
        amount_usd_est=43.57,
        recipient="shielded-alice.near",
        refund_to="0x742d35Cc6634C0532925a3b844Bc454e4438f44e",
        max_slippage_bps=100,
        min_amount_out_raw="18500000000000000000000000",
        deadline_iso="2027-01-15T23:59:00.000Z",
        nonce="abc12345",
        salt_hex="00112233445566778899aabbccddeeff",
    )

    ok, errs = verify_reveal(env, sec)
    assert ok is True
    assert errs == []

    # Solver RFQ must NOT contain raw recipient, refund_to, exact amount, or salt
    rfq = build_solver_rfq_payload(env)
    rfq_str = str(rfq)
    assert "shielded-alice.near" not in rfq_str
    assert "0x742d35Cc6634C0532925a3b844Bc454e4438f44e" not in rfq_str
    assert "100000000000000000" not in rfq_str
    assert "00112233445566778899aabbccddeeff" not in rfq_str

    # Tampering recipient, amount, or salt fails closed
    bad_rec = dataclasses.replace(sec, recipient="evil-attacker.near")
    ok_r, errs_r = verify_reveal(env, bad_rec)
    assert ok_r is False
    assert any("recipient_commitment" in e for e in errs_r)

    bad_amt = dataclasses.replace(sec, exact_amount_raw="100000000000000001")
    ok_a, errs_a = verify_reveal(env, bad_amt)
    assert ok_a is False
    assert any("envelope_commitment" in e for e in errs_a)

    bad_slip = dataclasses.replace(sec, max_slippage_bps=250)
    ok_s, errs_s = verify_reveal(env, bad_slip)
    assert ok_s is False
    assert any("slippage" in e for e in errs_s)


def test_seal_rejects_invalid_bounds() -> None:
    kwargs = dict(
        intent_id="bad-01",
        origin_asset="nep141:bnb.omdep.near",
        destination_asset="nep141:wrap.near",
        exact_amount_raw="100",
        amount_usd_est=10.0,
        recipient="alice.near",
        refund_to="0x742d35Cc6634C0532925a3b844Bc454e4438f44e",
        max_slippage_bps=50,
        min_amount_out_raw="1",
        deadline_iso="2027-01-15T23:59:00.000Z",
    )
    with pytest.raises(ValueError):
        seal_intent(**{**kwargs, "max_slippage_bps": 0})
    with pytest.raises(ValueError):
        seal_intent(**{**kwargs, "max_slippage_bps": 999})
    with pytest.raises(ValueError):
        seal_intent(**{**kwargs, "exact_amount_raw": "0"})
    with pytest.raises(ValueError):
        seal_intent(**{**kwargs, "salt_hex": "short"})
