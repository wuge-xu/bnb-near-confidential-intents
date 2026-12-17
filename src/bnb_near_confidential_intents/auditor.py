"""Solver Minimal-Disclosure Policy Auditor & Receipt Bundle Integrity Verifier."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from .crypto import ONE_CLICK_MANAGER_PUB_KEY, canonical_json, sha256_hex, verify_1click_quote_signature
from .envelope import verify_reveal

ALLOWED_BUCKETS = {
    "TIER_MICRO_0_50",
    "TIER_RETAIL_50_500",
    "TIER_MID_500_5000",
    "TIER_WHALE_5000_PLUS",
}

FORBIDDEN_SOLVER_KEYS = {
    "recipient",
    "refundto",
    "refund_to",
    "exact_amount",
    "exact_amount_raw",
    "amount",
    "amountin",
    "salt",
    "salt_hex",
    "nonce",
    "private_key",
    "privkey",
    "mnemonic",
    "jwt",
    "api_key",
    "authorization",
}

ASSET_ID_KEYS = {"origin_asset", "destination_asset", "originAsset", "destinationAsset"}

EVM_ADDR_RE = re.compile(r"0x[0-9a-fA-F]{40}")
NEAR_ACCT_RE = re.compile(r"\b[a-z0-9_-]{2,64}\.near\b")
SECRET_TOKEN_RE = re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{16,}|Bearer\s+[A-Za-z0-9._-]{16,})\b")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class AuditReport:
    """Result of fail-closed solver minimal-disclosure policy audit."""

    passed: bool
    privacy_score: int
    violations: list[str]
    checks_passed: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _walk_values(obj: Any, path: str = "") -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            sub_path = f"{path}.{k}" if path else str(k)
            items.extend(_walk_values(v, sub_path))
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            items.extend(_walk_values(v, f"{path}[{idx}]"))
    elif isinstance(obj, str):
        items.append((path, obj))
    return items


def _collect_keys(obj: Any, path: str = "") -> list[tuple[str, str]]:
    keys: list[tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            sub = f"{path}.{k}" if path else str(k)
            keys.append((sub, str(k).lower()))
            keys.extend(_collect_keys(v, sub))
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            keys.extend(_collect_keys(v, f"{path}[{idx}]"))
    return keys


def audit_solver_payload(
    payload: dict[str, Any],
    *,
    max_slippage_bps: int = 200,
) -> AuditReport:
    """Audit an outbound solver RFQ payload for fail-closed minimal disclosure."""
    violations: list[str] = []
    checks: list[str] = []

    for key_path, lowered_key in _collect_keys(payload):
        if lowered_key in FORBIDDEN_SOLVER_KEYS:
            violations.append(f"forbidden raw field exposed in solver payload: {key_path}")

    for val_path, text in _walk_values(payload):
        leaf_key = val_path.rsplit(".", 1)[-1]
        if SECRET_TOKEN_RE.search(text):
            violations.append(f"secret/bearer credential pattern found at {val_path}")
        if leaf_key in ASSET_ID_KEYS and (text.startswith("nep141:") or text.startswith("nep245:") or text.startswith("1cs_v1:")):
            continue
        if EVM_ADDR_RE.search(text):
            violations.append(f"raw EVM address leaked at {val_path}")
        if NEAR_ACCT_RE.search(text):
            violations.append(f"raw NEAR account leaked at {val_path}")

    bucket = payload.get("amount_bucket")
    if bucket not in ALLOWED_BUCKETS:
        violations.append(f"amount_bucket must be one of {sorted(ALLOWED_BUCKETS)}, got {bucket!r}")
    else:
        checks.append("coarse_amount_bucket_present")

    for comm_field in ("recipient_commitment", "refund_commitment", "envelope_commitment"):
        val = str(payload.get(comm_field, ""))
        if not HEX64_RE.match(val):
            violations.append(f"{comm_field} must be a 64-hex SHA-256 digest")
        else:
            checks.append(f"{comm_field}_sha256_valid")

    slip = payload.get("slippage_bps_cap")
    if not isinstance(slip, int) or slip < 1 or slip > max_slippage_bps:
        violations.append(f"slippage_bps_cap ({slip!r}) outside policy bounds [1, {max_slippage_bps}]")
    else:
        checks.append("slippage_bound_enforced")

    if not any("forbidden raw field" in v or "leaked" in v or "secret" in v for v in violations):
        checks.append("zero_raw_address_or_exact_amount_leak")

    penalty = min(100, len(violations) * 25)
    score = max(0, 100 - penalty)
    return AuditReport(
        passed=len(violations) == 0,
        privacy_score=score,
        violations=violations,
        checks_passed=checks,
    )


def compute_bundle_digest(receipt: dict[str, Any]) -> str:
    """Compute canonical SHA-256 over a receipt dict excluding `bundle_sha256`."""
    clone = {k: v for k, v in receipt.items() if k != "bundle_sha256"}
    return sha256_hex(canonical_json(clone))


def verify_receipt_bundle(receipt: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    """Verify all live 1-Click Ed25519 quote signatures, SHA-256 envelopes, and solver policies."""
    errors: list[str] = []
    quote_checks: list[dict[str, Any]] = []
    envelope_checks: list[dict[str, Any]] = []

    expected_bundle_hash = compute_bundle_digest(receipt)
    bundle_hash_ok = expected_bundle_hash == receipt.get("bundle_sha256")
    if not bundle_hash_ok:
        errors.append("bundle_sha256 integrity mismatch")

    live_quotes = receipt.get("live_1click_snapshot", {}).get("live_quotes", [])
    if not live_quotes:
        errors.append("no live_quotes present in receipt")
    for q_entry in live_quotes:
        resp = q_entry.get("response", {})
        sig_ok, q_hash = verify_1click_quote_signature(resp, ONE_CLICK_MANAGER_PUB_KEY)
        if not sig_ok:
            errors.append(f"1-Click Ed25519 signature invalid for {q_entry.get('route_id')}")
        quote_checks.append(
            {
                "route_id": q_entry.get("route_id"),
                "quote_hash": q_hash,
                "ed25519_verified": sig_ok,
            }
        )

    envelopes = receipt.get("confidential_envelopes", [])
    if not envelopes:
        errors.append("no confidential_envelopes present in receipt")
    for item in envelopes:
        env = item.get("envelope", {})
        sec = item.get("reveal_sample", {})
        rfq = item.get("solver_rfq_payload", {})
        rev_ok, rev_errs = verify_reveal(env, sec)
        aud = audit_solver_payload(rfq)
        if not rev_ok:
            errors.extend(f"{env.get('intent_id')}: {e}" for e in rev_errs)
        if not aud.passed:
            errors.extend(f"{env.get('intent_id')} solver audit: {v}" for v in aud.violations)
        envelope_checks.append(
            {
                "intent_id": env.get("intent_id"),
                "reveal_verified": rev_ok,
                "solver_audit_passed": aud.passed,
                "privacy_score": aud.privacy_score,
            }
        )

    return len(errors) == 0, {
        "ok": len(errors) == 0,
        "bundle_sha256_verified": bundle_hash_ok,
        "quotes_checked": len(quote_checks),
        "quotes": quote_checks,
        "envelopes_checked": len(envelope_checks),
        "envelopes": envelope_checks,
        "errors": errors,
    }
