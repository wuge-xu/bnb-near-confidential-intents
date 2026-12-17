# Architecture & Threat Model — `bnb-near-confidential-intents`

## 1. System Overview

```text
+-------------------------------------------------------------------------+
| User / Client Browser (WebCrypto) or Local Python Stdlib CLI            |
|  1. Fetch live BSC tokens & dry=true quotes from 1click.chaindefuser.com|
|  2. Verify Ed25519 quote signature (RFC 8032 pure-Python / Base58)      |
|  3. Seal Confidential Intent Envelope (BNB_NEAR_CONF_INTENT_V1)         |
|     - Quantize USD notional -> coarse amount_bucket                     |
|     - Salted SHA-256 recipient_commitment & refund_commitment           |
|     - Enforce slippage_bps_cap & min_amount_out_floor                   |
|  4. Run Fail-Closed Solver Minimal-Disclosure Policy Auditor            |
+-----------------------------------+-------------------------------------+
                                    | Minimal-Disclosure RFQ Only
                                    v
+-------------------------------------------------------------------------+
| Solver / Market Maker Network (Pre-Settlement RFQ)                      |
|  Sees ONLY: origin_asset, destination_asset, amount_bucket,             |
|             slippage_bps_cap, recipient_commitment, envelope_commitment |
|  NEVER sees before reveal: raw recipient, refundTo, exact amount, salt  |
+-------------------------------------------------------------------------+
```

## 2. 1-Click API Quote Signature Verification (`crypto.py`)

Matching `@defuse-protocol/one-click-sdk-typescript@0.1.26`:
1. Merge the deterministic subset of `quoteRequest` (`dry`, `swapType`, `slippageTolerance`, `originAsset`, `depositType`, `destinationAsset`, `amount`, `refundTo`, `refundType`, `recipient`, `recipientType`, `deadline`, plus non-falsy optional routing keys) with `quote` fields and `timestamp`.
2. Serialize with sorted keys and compact separators (`canonical_json`).
3. Compute `quote_hash = Base58(SHA-256(utf8(canonical_json)))`.
4. Verify `signature` (`ed25519:<base58>`) over `utf8(quote_hash)` against `ONE_CLICK_MANAGER_PUB_KEY = "ed25519:reYaWhvwu8Jzo3WUM3zhn6VrhuMEF4eADL17qtRVifc"` using RFC 8032 Ed25519.

## 3. Confidential Intent Envelope (`envelope.py`)

- `recipient_commitment = SHA-256("BNB_NEAR_RECIPIENT_V1|" + intent_id + "|" + recipient + "|" + salt_hex)`
- `refund_commitment = SHA-256("BNB_NEAR_REFUND_V1|" + intent_id + "|" + refund_to + "|" + salt_hex)`
- `envelope_commitment = SHA-256("BNB_NEAR_CONF_INTENT_V1|" + canonical_json(secret_preimage))`

Any single-character or 1-wei mutation to `exact_amount_raw`, `recipient`, `refund_to`, `max_slippage_bps`, `min_amount_out_raw`, or `salt_hex` breaks `verify_reveal` fail-closed.

## 4. Solver Minimal-Disclosure Policy Auditor (`auditor.py`)

Fail-closed rules enforced before any solver RFQ broadcast:
- Rejects forbidden raw fields (`recipient`, `refundTo`, `exact_amount_raw`, `amount`, `salt_hex`, `nonce`, `private_key`, `jwt`, `api_key`).
- Regex-scans all non-asset-ID string fields for raw EVM `0x[0-9a-fA-F]{40}` addresses, raw `.near` account names, and credential patterns.
- Requires `amount_bucket` to belong to `{TIER_MICRO_0_50, TIER_RETAIL_50_500, TIER_MID_500_5000, TIER_WHALE_5000_PLUS}`.
- Requires `slippage_bps_cap` within `[1, 200]` (configurable policy cap).

## 5. Honest Security Limitations

- **Foreign-to-Foreign Chain Observability**: Even when paired with NEAR Private Shard (`confidentiality="basic"`), on-chain deposits on BSC and withdrawals on Arbitrum/Base/NEAR are public ledger transactions; users should split timing/batches across buckets rather than depositing and withdrawing identical unique amounts within seconds.
- **Partner JWT Gate**: Live `confidentiality="basic"` execution quotes require partner authentication (`HTTP 401` verified live), so our open-source prototype anchors against unauthenticated `dry=true` quotes and simulates the confidential envelope locally without spending mainnet funds (`$0.00`).
