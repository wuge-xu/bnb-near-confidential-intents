"""Command-line interface for `bnb-near-confidential-intents`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .auditor import audit_solver_payload, verify_receipt_bundle
from .envelope import build_solver_rfq_payload, seal_intent, verify_reveal
from .generator import generate_live_bundle


def _cmd_snapshot(args: argparse.Namespace) -> int:
    docs_dir = Path(args.docs_dir).resolve()
    receipt, paths = generate_live_bundle(docs_dir)
    snap = receipt["live_1click_snapshot"]
    print(
        json.dumps(
            {
                "status": "OK",
                "total_tokens": snap["total_tokens_count"],
                "bsc_tokens": snap["bsc_tokens_count"],
                "live_quotes_verified": sum(1 for q in snap["live_quotes"] if q["ed25519_signature_verified"]),
                "envelopes_sealed": len(receipt["confidential_envelopes"]),
                "bundle_sha256": receipt["bundle_sha256"],
                "files": {k: str(v) for k, v in paths.items()},
            },
            indent=2,
        )
    )
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    receipt_path = Path(args.receipt).resolve()
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    ok, report = verify_receipt_bundle(receipt)
    print(json.dumps(report, indent=2))
    return 0 if ok else 1


def _cmd_seal(args: argparse.Namespace) -> int:
    envelope, secret = seal_intent(
        intent_id=args.intent_id,
        origin_asset=args.origin_asset,
        destination_asset=args.destination_asset,
        exact_amount_raw=args.amount_raw,
        amount_usd_est=args.usd,
        recipient=args.recipient,
        refund_to=args.refund_to,
        max_slippage_bps=args.slippage_bps,
        min_amount_out_raw=args.min_out_raw,
        deadline_iso=args.deadline,
    )
    rfq = build_solver_rfq_payload(envelope)
    audit = audit_solver_payload(rfq)
    print(
        json.dumps(
            {
                "envelope": envelope.to_dict(),
                "solver_rfq_payload": rfq,
                "solver_audit": audit.to_dict(),
                "secret_preimage": secret.to_dict(),
            },
            indent=2,
        )
    )
    return 0 if audit.passed else 1


def _cmd_reveal(args: argparse.Namespace) -> int:
    env = json.loads(Path(args.envelope).read_text(encoding="utf-8"))
    sec = json.loads(Path(args.secret).read_text(encoding="utf-8"))
    ok, errors = verify_reveal(env, sec)
    print(json.dumps({"verified": ok, "errors": errors}, indent=2))
    return 0 if ok else 1


def _cmd_audit(args: argparse.Namespace) -> int:
    payload = json.loads(Path(args.payload).read_text(encoding="utf-8"))
    report = audit_solver_payload(payload, max_slippage_bps=args.max_slippage_bps)
    print(json.dumps(report.to_dict(), indent=2))
    return 0 if report.passed else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bnb-near-confidential-intents",
        description="Confidential Intent Envelope & live 1-Click Ed25519 quote verifier for BNB Chain x NEAR Intents.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_snap = sub.add_parser("snapshot", help="Fetch live 1-Click BSC tokens/quotes ($0.00) and generate docs/")
    p_snap.add_argument("--docs-dir", default="docs", help="Output docs directory (default: docs)")
    p_snap.set_defaults(func=_cmd_snapshot)

    p_ver = sub.add_parser("verify", help="Verify receipt Ed25519 quote signatures, SHA-256 envelopes, and solver audit")
    p_ver.add_argument("--receipt", default="docs/live_1click_receipt.json", help="Path to live_1click_receipt.json")
    p_ver.set_defaults(func=_cmd_verify)

    p_seal = sub.add_parser("seal", help="Seal a confidential intent envelope and audit its solver RFQ payload")
    p_seal.add_argument("--intent-id", required=True)
    p_seal.add_argument("--origin-asset", required=True)
    p_seal.add_argument("--destination-asset", required=True)
    p_seal.add_argument("--amount-raw", required=True)
    p_seal.add_argument("--usd", type=float, required=True)
    p_seal.add_argument("--recipient", required=True)
    p_seal.add_argument("--refund-to", required=True)
    p_seal.add_argument("--slippage-bps", type=int, default=75)
    p_seal.add_argument("--min-out-raw", default="1")
    p_seal.add_argument("--deadline", default="2027-01-15T23:59:00.000Z")
    p_seal.set_defaults(func=_cmd_seal)

    p_rev = sub.add_parser("reveal", help="Verify a revealed secret JSON against a sealed envelope JSON")
    p_rev.add_argument("--envelope", required=True)
    p_rev.add_argument("--secret", required=True)
    p_rev.set_defaults(func=_cmd_reveal)

    p_aud = sub.add_parser("audit", help="Run fail-closed solver minimal-disclosure audit on a JSON payload")
    p_aud.add_argument("--payload", required=True)
    p_aud.add_argument("--max-slippage-bps", type=int, default=200)
    p_aud.set_defaults(func=_cmd_audit)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
