"""Confidential Intent Envelope: Commit-Reveal sealing, amount bucketing, and recipient unlinkability."""

from __future__ import annotations

import secrets
from dataclasses import asdict, dataclass
from typing import Any

from .crypto import canonical_json, sha256_hex

ENVELOPE_DOMAIN = "BNB_NEAR_CONF_INTENT_V1"
RECIPIENT_DOMAIN = "BNB_NEAR_RECIPIENT_V1"
REFUND_DOMAIN = "BNB_NEAR_REFUND_V1"

MAX_ALLOWED_SLIPPAGE_BPS = 500


def classify_amount_bucket(amount_usd: float) -> str:
    """Quantize exact USD notional into coarse privacy buckets to prevent size correlation."""
    if amount_usd < 0:
        raise ValueError("amount_usd must be non-negative")
    if amount_usd < 50.0:
        return "TIER_MICRO_0_50"
    if amount_usd < 500.0:
        return "TIER_RETAIL_50_500"
    if amount_usd < 5000.0:
        return "TIER_MID_500_5000"
    return "TIER_WHALE_5000_PLUS"


@dataclass(frozen=True)
class ConfidentialIntentSecret:
    """Private preimage retained locally by the user/wallet until settlement reveal."""

    intent_id: str
    origin_asset: str
    destination_asset: str
    exact_amount_raw: str
    amount_usd_est: float
    recipient: str
    refund_to: str
    max_slippage_bps: int
    min_amount_out_raw: str
    deadline_iso: str
    nonce: str
    salt_hex: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SealedIntentEnvelope:
    """Public / RFQ-safe Confidential Intent Envelope with zero raw recipient or exact amount."""

    schema_version: str
    mode: str
    intent_id: str
    origin_chain: str
    origin_asset: str
    destination_asset: str
    amount_bucket: str
    slippage_bps_cap: int
    min_amount_out_floor: str
    deadline_iso: str
    recipient_commitment: str
    refund_commitment: str
    envelope_commitment: str
    anchored_quote_hash: str
    anchored_quote_signature: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compute_recipient_commitment(intent_id: str, recipient: str, salt_hex: str) -> str:
    """Compute domain-separated SHA-256 unlinkable recipient commitment."""
    return sha256_hex(f"{RECIPIENT_DOMAIN}|{intent_id}|{recipient}|{salt_hex}")


def compute_refund_commitment(intent_id: str, refund_to: str, salt_hex: str) -> str:
    """Compute domain-separated SHA-256 unlinkable refund commitment."""
    return sha256_hex(f"{REFUND_DOMAIN}|{intent_id}|{refund_to}|{salt_hex}")


def build_commitment_preimage_obj(secret: ConfidentialIntentSecret, amount_bucket: str) -> dict[str, Any]:
    """Build the deterministic dict hashed into `envelope_commitment`."""
    return {
        "intent_id": secret.intent_id,
        "origin_asset": secret.origin_asset,
        "destination_asset": secret.destination_asset,
        "exact_amount_raw": secret.exact_amount_raw,
        "amount_bucket": amount_bucket,
        "recipient": secret.recipient,
        "refund_to": secret.refund_to,
        "max_slippage_bps": secret.max_slippage_bps,
        "min_amount_out_raw": secret.min_amount_out_raw,
        "deadline_iso": secret.deadline_iso,
        "nonce": secret.nonce,
        "salt_hex": secret.salt_hex,
    }


def compute_envelope_commitment(secret: ConfidentialIntentSecret, amount_bucket: str) -> str:
    """Compute SHA-256 commitment over the canonical Confidential Intent preimage."""
    preimage = canonical_json(build_commitment_preimage_obj(secret, amount_bucket))
    return sha256_hex(f"{ENVELOPE_DOMAIN}|{preimage}")


def seal_intent(
    *,
    intent_id: str,
    origin_asset: str,
    destination_asset: str,
    exact_amount_raw: str,
    amount_usd_est: float,
    recipient: str,
    refund_to: str,
    max_slippage_bps: int,
    min_amount_out_raw: str,
    deadline_iso: str,
    anchored_quote_hash: str = "",
    anchored_quote_signature: str = "",
    nonce: str | None = None,
    salt_hex: str | None = None,
) -> tuple[SealedIntentEnvelope, ConfidentialIntentSecret]:
    """Validate bounds and seal a cross-chain intent into a minimal-disclosure envelope."""
    if not intent_id.strip():
        raise ValueError("intent_id is required")
    if not origin_asset.strip() or not destination_asset.strip():
        raise ValueError("origin_asset and destination_asset are required")
    if not exact_amount_raw.isdigit() or int(exact_amount_raw) <= 0:
        raise ValueError("exact_amount_raw must be a positive integer string")
    if not min_amount_out_raw.isdigit() or int(min_amount_out_raw) <= 0:
        raise ValueError("min_amount_out_raw must be a positive integer string")
    if not (1 <= int(max_slippage_bps) <= MAX_ALLOWED_SLIPPAGE_BPS):
        raise ValueError(f"max_slippage_bps must be between 1 and {MAX_ALLOWED_SLIPPAGE_BPS}")
    if not recipient.strip() or not refund_to.strip():
        raise ValueError("recipient and refund_to are required")

    chosen_nonce = nonce or secrets.token_hex(8)
    chosen_salt = salt_hex or secrets.token_hex(16)
    if len(chosen_salt) < 16:
        raise ValueError("salt_hex must be at least 16 hex characters")

    bucket = classify_amount_bucket(float(amount_usd_est))
    secret = ConfidentialIntentSecret(
        intent_id=intent_id,
        origin_asset=origin_asset,
        destination_asset=destination_asset,
        exact_amount_raw=exact_amount_raw,
        amount_usd_est=round(float(amount_usd_est), 6),
        recipient=recipient,
        refund_to=refund_to,
        max_slippage_bps=int(max_slippage_bps),
        min_amount_out_raw=min_amount_out_raw,
        deadline_iso=deadline_iso,
        nonce=chosen_nonce,
        salt_hex=chosen_salt,
    )
    envelope = SealedIntentEnvelope(
        schema_version=ENVELOPE_DOMAIN,
        mode="LOCAL_CONFIDENTIAL_ENVELOPE_SIMULATION",
        intent_id=intent_id,
        origin_chain="bsc",
        origin_asset=origin_asset,
        destination_asset=destination_asset,
        amount_bucket=bucket,
        slippage_bps_cap=int(max_slippage_bps),
        min_amount_out_floor=min_amount_out_raw,
        deadline_iso=deadline_iso,
        recipient_commitment=compute_recipient_commitment(intent_id, recipient, chosen_salt),
        refund_commitment=compute_refund_commitment(intent_id, refund_to, chosen_salt),
        envelope_commitment=compute_envelope_commitment(secret, bucket),
        anchored_quote_hash=anchored_quote_hash,
        anchored_quote_signature=anchored_quote_signature,
    )
    return envelope, secret


def verify_reveal(envelope: SealedIntentEnvelope | dict[str, Any], secret: ConfidentialIntentSecret | dict[str, Any]) -> tuple[bool, list[str]]:
    """Verify that a revealed preimage matches every commitment and guardrail in the sealed envelope."""
    env = envelope if isinstance(envelope, dict) else envelope.to_dict()
    sec_obj = (
        secret
        if isinstance(secret, ConfidentialIntentSecret)
        else ConfidentialIntentSecret(
            intent_id=str(secret["intent_id"]),
            origin_asset=str(secret["origin_asset"]),
            destination_asset=str(secret["destination_asset"]),
            exact_amount_raw=str(secret["exact_amount_raw"]),
            amount_usd_est=float(secret["amount_usd_est"]),
            recipient=str(secret["recipient"]),
            refund_to=str(secret["refund_to"]),
            max_slippage_bps=int(secret["max_slippage_bps"]),
            min_amount_out_raw=str(secret["min_amount_out_raw"]),
            deadline_iso=str(secret["deadline_iso"]),
            nonce=str(secret["nonce"]),
            salt_hex=str(secret["salt_hex"]),
        )
    )

    errors: list[str] = []
    if sec_obj.intent_id != env.get("intent_id"):
        errors.append("intent_id mismatch")
    if sec_obj.origin_asset != env.get("origin_asset"):
        errors.append("origin_asset mismatch")
    if sec_obj.destination_asset != env.get("destination_asset"):
        errors.append("destination_asset mismatch")
    if sec_obj.max_slippage_bps > int(env.get("slippage_bps_cap", 0)):
        errors.append("slippage exceeds sealed slippage_bps_cap")
    if not sec_obj.min_amount_out_raw.isdigit() or int(sec_obj.min_amount_out_raw) < int(env.get("min_amount_out_floor", "0")):
        errors.append("min_amount_out below sealed floor")

    expected_bucket = classify_amount_bucket(sec_obj.amount_usd_est)
    if expected_bucket != env.get("amount_bucket"):
        errors.append(f"amount_bucket mismatch: expected {expected_bucket}, got {env.get('amount_bucket')}")

    expected_recipient_comm = compute_recipient_commitment(sec_obj.intent_id, sec_obj.recipient, sec_obj.salt_hex)
    if expected_recipient_comm != env.get("recipient_commitment"):
        errors.append("recipient_commitment mismatch")

    expected_refund_comm = compute_refund_commitment(sec_obj.intent_id, sec_obj.refund_to, sec_obj.salt_hex)
    if expected_refund_comm != env.get("refund_commitment"):
        errors.append("refund_commitment mismatch")

    expected_env_comm = compute_envelope_commitment(sec_obj, str(env.get("amount_bucket", "")))
    if expected_env_comm != env.get("envelope_commitment"):
        errors.append("envelope_commitment mismatch")

    return len(errors) == 0, errors


def build_solver_rfq_payload(envelope: SealedIntentEnvelope | dict[str, Any]) -> dict[str, Any]:
    """Extract the minimal-disclosure RFQ payload safe to broadcast to solvers before settlement."""
    env = envelope if isinstance(envelope, dict) else envelope.to_dict()
    return {
        "schema_version": env["schema_version"],
        "intent_id": env["intent_id"],
        "origin_chain": env["origin_chain"],
        "origin_asset": env["origin_asset"],
        "destination_asset": env["destination_asset"],
        "amount_bucket": env["amount_bucket"],
        "slippage_bps_cap": env["slippage_bps_cap"],
        "deadline_iso": env["deadline_iso"],
        "recipient_commitment": env["recipient_commitment"],
        "refund_commitment": env["refund_commitment"],
        "envelope_commitment": env["envelope_commitment"],
        "anchored_quote_hash": env.get("anchored_quote_hash", ""),
    }
