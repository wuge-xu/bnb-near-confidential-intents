"""Pure-Python stdlib cryptographic primitives and 1-Click Quote Signature verifier.

Implements:
- Deterministic canonical JSON & SHA-256 commitments
- Base58 encoding/decoding (Bitcoin/NEAR alphabet)
- RFC 8032 Ed25519 detached signature verification (zero external dependencies)
- Official NEAR Intents 1-Click quote hash & signature verification matching
  `@defuse-protocol/one-click-sdk-typescript` (`verifyQuoteSignature`).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
B58_MAP = {ch: idx for idx, ch in enumerate(B58_ALPHABET)}
ED25519_PREFIX = "ed25519:"
ONE_CLICK_MANAGER_PUB_KEY = "ed25519:reYaWhvwu8Jzo3WUM3zhn6VrhuMEF4eADL17qtRVifc"

# RFC 8032 Ed25519 curve constants
_P = 2**255 - 19
_D = (-121665 * pow(121666, _P - 2, _P)) % _P
_L = 2**252 + 27742317777372353535851937790883648493


def _xrecover(y: int) -> int:
    xx = ((y * y - 1) * pow((_D * y * y + 1) % _P, _P - 2, _P)) % _P
    x = pow(xx, (_P + 3) // 8, _P)
    if (x * x - xx) % _P != 0:
        x = (x * pow(2, (_P - 1) // 4, _P)) % _P
    if x % 2 != 0:
        x = _P - x
    return x


_BY = (4 * pow(5, _P - 2, _P)) % _P
_BX = _xrecover(_BY)
_BASE_POINT = (_BX, _BY, 1, (_BX * _BY) % _P)


def _edwards_add(
    p1: tuple[int, int, int, int], p2: tuple[int, int, int, int]
) -> tuple[int, int, int, int]:
    x1, y1, z1, t1 = p1
    x2, y2, z2, t2 = p2
    a = ((y1 - x1) * (y2 - x2)) % _P
    b = ((y1 + x1) * (y2 + x2)) % _P
    c = (2 * _D * t1 * t2) % _P
    d = (2 * z1 * z2) % _P
    e = (b - a) % _P
    f = (d - c) % _P
    g = (d + c) % _P
    h = (b + a) % _P
    return ((e * f) % _P, (g * h) % _P, (f * g) % _P, (e * h) % _P)


def _scalarmult(point: tuple[int, int, int, int], exp: int) -> tuple[int, int, int, int]:
    res = (0, 1, 1, 0)
    cur = point
    while exp > 0:
        if exp & 1:
            res = _edwards_add(res, cur)
        cur = _edwards_add(cur, cur)
        exp >>= 1
    return res


def _decode_point(raw: bytes) -> tuple[int, int, int, int]:
    if len(raw) != 32:
        raise ValueError("Ed25519 point must be 32 bytes")
    y = int.from_bytes(raw, "little") & ((1 << 255) - 1)
    if y >= _P:
        raise ValueError("Ed25519 y-coordinate out of field")
    sign = raw[31] >> 7
    xx = ((y * y - 1) * pow((_D * y * y + 1) % _P, _P - 2, _P)) % _P
    x = pow(xx, (_P + 3) // 8, _P)
    if (x * x - xx) % _P != 0:
        x = (x * pow(2, (_P - 1) // 4, _P)) % _P
    if (x * x - xx) % _P != 0:
        raise ValueError("Invalid Ed25519 curve point")
    if x == 0 and sign == 1:
        raise ValueError("Invalid negative zero on Ed25519")
    if (x & 1) != sign:
        x = _P - x
    return (x, y, 1, (x * y) % _P)


def ed25519_verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """Verify an RFC 8032 Ed25519 detached signature using pure Python stdlib."""
    if len(public_key) != 32 or len(signature) != 64:
        return False
    try:
        a_pt = _decode_point(public_key)
        r_pt = _decode_point(signature[:32])
    except ValueError:
        return False
    s_val = int.from_bytes(signature[32:], "little")
    if s_val >= _L:
        return False
    h = int.from_bytes(hashlib.sha512(signature[:32] + public_key + message).digest(), "little") % _L
    sb = _scalarmult(_BASE_POINT, s_val)
    rha = _edwards_add(r_pt, _scalarmult(a_pt, h))
    return (sb[0] * rha[2] - rha[0] * sb[2]) % _P == 0 and (
        sb[1] * rha[2] - rha[1] * sb[2]
    ) % _P == 0


def canonical_json(obj: Any) -> str:
    """Serialize an object deterministically with sorted keys and compact separators."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(data: str | bytes) -> str:
    """Return lowercase SHA-256 hex digest."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def b58encode(raw: bytes) -> str:
    """Encode bytes using Base58."""
    num = int.from_bytes(raw, "big")
    out: list[str] = []
    while num > 0:
        num, rem = divmod(num, 58)
        out.append(B58_ALPHABET[rem])
    for byte in raw:
        if byte == 0:
            out.append("1")
        else:
            break
    return "".join(reversed(out))


def b58decode(encoded: str) -> bytes:
    """Decode a Base58 string into bytes."""
    if not encoded:
        return b""
    num = 0
    for ch in encoded:
        if ch not in B58_MAP:
            raise ValueError(f"Invalid Base58 character: {ch!r}")
        num = num * 58 + B58_MAP[ch]
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    pad = len(encoded) - len(encoded.lstrip("1"))
    return b"\x00" * pad + raw


def decode_ed25519_prefixed(value: str) -> bytes:
    """Decode an `ed25519:<base58>` key or signature string into raw bytes."""
    stripped = value[len(ED25519_PREFIX) :] if value.startswith(ED25519_PREFIX) else value
    return b58decode(stripped)


def build_1click_signed_payload(response: dict[str, Any]) -> dict[str, Any]:
    """Construct the exact merged dict signed by NEAR Intents 1-Click API."""
    qr = response["quoteRequest"]
    q = response["quote"]
    merged: dict[str, Any] = {
        "dry": qr["dry"],
        "swapType": qr["swapType"],
        "slippageTolerance": qr["slippageTolerance"],
        "originAsset": qr["originAsset"],
        "depositType": qr["depositType"],
        "destinationAsset": qr["destinationAsset"],
        "amount": qr["amount"],
        "refundTo": qr["refundTo"],
        "refundType": qr["refundType"],
        "recipient": qr["recipient"],
        "recipientType": qr["recipientType"],
        "deadline": qr["deadline"],
        "amountIn": q["amountIn"],
        "amountInFormatted": q["amountInFormatted"],
        "amountInUsd": q["amountInUsd"],
        "minAmountIn": q["minAmountIn"],
        "amountOut": q["amountOut"],
        "amountOutFormatted": q["amountOutFormatted"],
        "amountOutUsd": q["amountOutUsd"],
        "minAmountOut": q["minAmountOut"],
        "timestamp": response["timestamp"],
    }
    for opt in (
        "quoteWaitingTimeMs",
        "referral",
        "virtualChainRecipient",
        "virtualChainRefundRecipient",
        "customRecipientMsg",
    ):
        if qr.get(opt):
            merged[opt] = qr[opt]
    if not qr["dry"]:
        for live_key in (
            "depositAddress",
            "depositMemo",
            "deadline",
            "timeWhenInactive",
            "timeEstimate",
            "refundFee",
            "withdrawFee",
        ):
            if q.get(live_key):
                merged[live_key] = q[live_key]
    return merged


def compute_1click_quote_hash(response: dict[str, Any]) -> str:
    """Compute the Base58(SHA-256(canonical_json(...))) quoteHash verified by 1-Click."""
    signed_obj = build_1click_signed_payload(response)
    digest = hashlib.sha256(canonical_json(signed_obj).encode("utf-8")).digest()
    return b58encode(digest)


def verify_1click_quote_signature(
    response: dict[str, Any],
    manager_pub_key: str = ONE_CLICK_MANAGER_PUB_KEY,
) -> tuple[bool, str]:
    """Verify the 1-Click Ed25519 quote signature and return `(is_valid, quote_hash)`."""
    try:
        q_hash = compute_1click_quote_hash(response)
        sig_bytes = decode_ed25519_prefixed(str(response["signature"]))
        pub_bytes = decode_ed25519_prefixed(manager_pub_key)
        valid = ed25519_verify(pub_bytes, q_hash.encode("utf-8"), sig_bytes)
        return valid, q_hash
    except Exception:
        return False, ""
