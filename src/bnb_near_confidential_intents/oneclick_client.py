"""Zero-fee ($0.00) read-only client for the NEAR Intents 1-Click API."""

from __future__ import annotations

import datetime
import json
import urllib.error
import urllib.request
from typing import Any

from .crypto import ONE_CLICK_MANAGER_PUB_KEY, verify_1click_quote_signature

ONECLICK_BASE_URL = "https://1click.chaindefuser.com"
USER_AGENT = "bnb-near-confidential-intents/0.1.0"


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: int = 20,
) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return int(resp.status), body
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = {"raw": raw}
        return int(err.code), parsed


def fetch_tokens(base_url: str = ONECLICK_BASE_URL, timeout: int = 20) -> list[dict[str, Any]]:
    """Fetch supported cross-chain assets from `GET /v0/tokens`."""
    status, body = _http_json(f"{base_url.rstrip('/')}/v0/tokens", timeout=timeout)
    if status != 200 or not isinstance(body, list):
        raise RuntimeError(f"1-Click /v0/tokens failed: status={status}")
    return body


def filter_bsc_tokens(tokens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Filter tokens on BNB Smart Chain (`blockchain == 'bsc'`)."""
    return [t for t in tokens if str(t.get("blockchain", "")).lower() in ("bsc", "bnb")]


def fetch_dry_quote(
    *,
    origin_asset: str,
    destination_asset: str,
    amount_raw: str,
    recipient: str,
    refund_to: str,
    slippage_bps: int = 50,
    base_url: str = ONECLICK_BASE_URL,
    timeout: int = 20,
) -> dict[str, Any]:
    """Request a read-only `dry=true` quote from `POST /v0/quote` and verify its Ed25519 signature."""
    deadline = (
        datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=10)
    ).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    payload = {
        "dry": True,
        "swapType": "EXACT_INPUT",
        "slippageTolerance": slippage_bps,
        "originAsset": origin_asset,
        "depositType": "ORIGIN_CHAIN",
        "destinationAsset": destination_asset,
        "amount": amount_raw,
        "recipient": recipient,
        "recipientType": "DESTINATION_CHAIN",
        "refundTo": refund_to,
        "refundType": "ORIGIN_CHAIN",
        "deadline": deadline,
    }
    status, body = _http_json(
        f"{base_url.rstrip('/')}/v0/quote",
        method="POST",
        payload=payload,
        timeout=timeout,
    )
    if status not in (200, 201) or not isinstance(body, dict):
        raise RuntimeError(f"1-Click /v0/quote dry=true failed: status={status} body={body}")
    sig_valid, quote_hash = verify_1click_quote_signature(body, ONE_CLICK_MANAGER_PUB_KEY)
    return {
        "mode": "LIVE_1CLICK_READONLY_QUOTE",
        "http_status": status,
        "manager_public_key": ONE_CLICK_MANAGER_PUB_KEY,
        "quote_hash": quote_hash,
        "ed25519_signature_verified": sig_valid,
        "response": body,
    }


def probe_confidential_auth_gate(
    *,
    origin_asset: str,
    destination_asset: str,
    amount_raw: str,
    recipient: str,
    refund_to: str,
    base_url: str = ONECLICK_BASE_URL,
    timeout: int = 20,
) -> dict[str, Any]:
    """Verify that unauthenticated `confidentiality='basic'` fails closed with HTTP 401."""
    deadline = (
        datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=10)
    ).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    payload = {
        "dry": True,
        "swapType": "EXACT_INPUT",
        "slippageTolerance": 50,
        "originAsset": origin_asset,
        "depositType": "ORIGIN_CHAIN",
        "destinationAsset": destination_asset,
        "amount": amount_raw,
        "recipient": recipient,
        "recipientType": "DESTINATION_CHAIN",
        "refundTo": refund_to,
        "refundType": "ORIGIN_CHAIN",
        "confidentiality": "basic",
        "deadline": deadline,
    }
    status, body = _http_json(
        f"{base_url.rstrip('/')}/v0/quote",
        method="POST",
        payload=payload,
        timeout=timeout,
    )
    return {
        "mode": "LIVE_1CLICK_CONFIDENTIAL_AUTH_PROBE",
        "http_status": status,
        "fail_closed_auth_required": status == 401,
        "response": body,
    }


def collect_live_bsc_snapshot(base_url: str = ONECLICK_BASE_URL) -> dict[str, Any]:
    """Collect live 1-Click token catalog + 3 verified BSC dry-run quotes ($0.00 cost)."""
    all_tokens = fetch_tokens(base_url=base_url)
    bsc_tokens = filter_bsc_tokens(all_tokens)
    chains = sorted({str(t.get("blockchain", "")) for t in all_tokens if t.get("blockchain")})

    # Public sample addresses (zero private keys; standard public zero/well-known demo addresses)
    evm_placeholder = "0x742d35Cc6634C0532925a3b844Bc454e4438f44e"
    near_placeholder = "root.near"

    routes = [
        {
            "route_id": "bsc-bnb-to-near-wnear",
            "label": "BSC BNB (0.1 BNB) -> NEAR wNEAR",
            "origin_asset": "nep141:bnb.omdep.near",
            "destination_asset": "nep141:wrap.near",
            "amount_raw": "100000000000000000",
            "recipient": near_placeholder,
            "refund_to": evm_placeholder,
            "slippage_bps": 100,
        },
        {
            "route_id": "bsc-usdt-to-arb-usdc",
            "label": "BSC USDT (100 USDT) -> Arbitrum USDC",
            "origin_asset": "nep141:bnb-0x55d398326f99059ff775485246999027b3197955.omdep.near",
            "destination_asset": "nep141:arb-0xaf88d065e77c8cc2239327c5edb3a432268e5831.omft.near",
            "amount_raw": "100000000000000000000",
            "recipient": evm_placeholder,
            "refund_to": evm_placeholder,
            "slippage_bps": 50,
        },
        {
            "route_id": "bsc-usdc-to-base-usdc",
            "label": "BSC USDC (250 USDC) -> Base USDC",
            "origin_asset": "nep141:bnb-0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d.omdep.near",
            "destination_asset": "nep141:base-0x833589fcd6edb6e08f4c7c32d4f71b54bda02913.omft.near",
            "amount_raw": "250000000000000000000",
            "recipient": evm_placeholder,
            "refund_to": evm_placeholder,
            "slippage_bps": 50,
        },
    ]

    quotes: list[dict[str, Any]] = []
    for route in routes:
        q = fetch_dry_quote(
            origin_asset=route["origin_asset"],
            destination_asset=route["destination_asset"],
            amount_raw=route["amount_raw"],
            recipient=route["recipient"],
            refund_to=route["refund_to"],
            slippage_bps=route["slippage_bps"],
            base_url=base_url,
        )
        quotes.append(
            {
                "route_id": route["route_id"],
                "label": route["label"],
                **q,
            }
        )

    auth_probe = probe_confidential_auth_gate(
        origin_asset=routes[1]["origin_asset"],
        destination_asset=routes[1]["destination_asset"],
        amount_raw=routes[1]["amount_raw"],
        recipient=evm_placeholder,
        refund_to=evm_placeholder,
        base_url=base_url,
    )

    return {
        "api_base_url": base_url,
        "captured_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_tokens_count": len(all_tokens),
        "supported_blockchains_count": len(chains),
        "supported_blockchains": chains,
        "bsc_tokens_count": len(bsc_tokens),
        "bsc_tokens": bsc_tokens,
        "live_quotes": quotes,
        "confidential_auth_probe": auth_probe,
    }
