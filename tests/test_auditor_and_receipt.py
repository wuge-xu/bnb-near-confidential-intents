"""Tests for solver minimal-disclosure policy auditor, full receipt verification, and CLI."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from bnb_near_confidential_intents.auditor import audit_solver_payload, verify_receipt_bundle
from bnb_near_confidential_intents.cli import main as cli_main
from bnb_near_confidential_intents.envelope import build_solver_rfq_payload, seal_intent

RECEIPT_PATH = Path(__file__).resolve().parent.parent / "docs" / "live_1click_receipt.json"


def test_solver_auditor_passes_sealed_and_blocks_leaks() -> None:
    env, _ = seal_intent(
        intent_id="audit-01",
        origin_asset="nep141:bnb-0x55d398326f99059ff775485246999027b3197955.omdep.near",
        destination_asset="nep141:arb-0xaf88d065e77c8cc2239327c5edb3a432268e5831.omft.near",
        exact_amount_raw="100000000000000000000",
        amount_usd_est=99.91,
        recipient="0x8626f6940E2eb28930eFb4CeF49B2d1F2C9C1199",
        refund_to="0x742d35Cc6634C0532925a3b844Bc454e4438f44e",
        max_slippage_bps=75,
        min_amount_out_raw="99000000",
        deadline_iso="2027-01-15T23:59:00.000Z",
    )
    rfq = build_solver_rfq_payload(env)
    report = audit_solver_payload(rfq)
    assert report.passed is True
    assert report.privacy_score == 100
    assert report.violations == []

    # Leak raw recipient & exact amount
    leaky = {**rfq, "recipient": "0x8626f6940E2eb28930eFb4CeF49B2d1F2C9C1199", "amount": "100000000000000000000"}
    leaky_report = audit_solver_payload(leaky)
    assert leaky_report.passed is False
    assert leaky_report.privacy_score < 100
    assert any("forbidden raw field" in v for v in leaky_report.violations)
    assert any("raw EVM address leaked" in v for v in leaky_report.violations)

    # Leak NEAR account in arbitrary field + excessive slippage
    leaky_near = {**rfq, "memo": "send to bob-secret.near", "slippage_bps_cap": 350}
    near_report = audit_solver_payload(leaky_near, max_slippage_bps=200)
    assert near_report.passed is False
    assert any("raw NEAR account leaked" in v for v in near_report.violations)
    assert any("slippage_bps_cap" in v for v in near_report.violations)


def test_full_receipt_bundle_and_cli_verify() -> None:
    receipt = json.loads(RECEIPT_PATH.read_text(encoding="utf-8"))
    ok, report = verify_receipt_bundle(receipt)
    assert ok is True
    assert report["bundle_sha256_verified"] is True
    assert report["quotes_checked"] == 3
    assert report["envelopes_checked"] == 3

    # CLI verify should exit 0
    assert cli_main(["verify", "--receipt", str(RECEIPT_PATH)]) == 0

    # Tampered quote in receipt must fail verification
    tampered = copy.deepcopy(receipt)
    tampered["live_1click_snapshot"]["live_quotes"][0]["response"]["quote"]["amountOut"] = "1"
    bad_ok, bad_report = verify_receipt_bundle(tampered)
    assert bad_ok is False
    assert bad_report["bundle_sha256_verified"] is False


def test_cli_seal_reveal_and_audit(tmp_path: Path, capsys: object) -> None:
    rc = cli_main(
        [
            "seal",
            "--intent-id",
            "cli-test-001",
            "--origin-asset",
            "nep141:bnb.omdep.near",
            "--destination-asset",
            "nep141:wrap.near",
            "--amount-raw",
            "500000000000000000",
            "--usd",
            "215.0",
            "--recipient",
            "cli-alice.near",
            "--refund-to",
            "0x742d35Cc6634C0532925a3b844Bc454e4438f44e",
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    env_p = tmp_path / "env.json"
    sec_p = tmp_path / "sec.json"
    rfq_p = tmp_path / "rfq.json"
    env_p.write_text(json.dumps(out["envelope"]), encoding="utf-8")
    sec_p.write_text(json.dumps(out["secret_preimage"]), encoding="utf-8")
    rfq_p.write_text(json.dumps(out["solver_rfq_payload"]), encoding="utf-8")

    assert cli_main(["reveal", "--envelope", str(env_p), "--secret", str(sec_p)]) == 0
    assert cli_main(["audit", "--payload", str(rfq_p)]) == 0
