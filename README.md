# BNB x NEAR Confidential Intents (`bnb-near-confidential-intents`)

> **BNB Privacy Hackathon — NEAR Intents: Confidential Intents ($10,000 USD Track)**  
> Zero-dependency Python `>=3.10` stdlib Confidential Intent Envelope, pure-Python Ed25519 1-Click Quote Signature verifier, fail-closed Solver Minimal-Disclosure Policy Auditor, and zero-CDN HTML5 WebCrypto (`crypto.subtle.digest`) workbench.

- **Live WebCrypto Workbench (GitHub Pages)**: `https://wuge-xu.github.io/bnb-near-confidential-intents/`
- **Cryptographic Proof Trace**: `https://wuge-xu.github.io/bnb-near-confidential-intents/proof.html`
- **Live 1-Click Receipt JSON**: `https://wuge-xu.github.io/bnb-near-confidential-intents/live_1click_receipt.json`
- **1080p Narrated Demo Video**: `https://wuge-xu.github.io/bnb-near-confidential-intents/demo/bnb-near-confidential-intents-demo.mp4`

---

## 1. Problem & Protocol Alignment

As documented in NEAR Intents' own [Confidential Swaps guide](https://docs.near-intents.org/integration/distribution-channels/1click-api/quickstart/confidential-swaps):

> *"Foreign-to-foreign swaps: confidentiality covers the swap, not the deposit and payout. The deposit on the origin chain and the payout on the destination chain are still public transactions. They usually happen close in time and carry similar value, so an observer can often pair them and trace the swap end to end."*

Furthermore, live probing of `POST https://1click.chaindefuser.com/v0/quote` with `confidentiality="basic"` without partner JWT credentials returns `HTTP 401 ("User authentication is required for confidential intent quotes")`.

**`bnb-near-confidential-intents` solves both pre-settlement solver RFQ privacy and quote-integrity verification:**
1. **Live 1-Click Read-Only Quote Anchor (`LIVE_1CLICK_READONLY_QUOTE`, `$0.00` spent)**:
   - Fetches the live asset catalog from `GET https://1click.chaindefuser.com/v0/tokens` (`235` cross-chain tokens across `39` blockchains, including `16` BSC assets: `BNB`, `USDT`, `USDC`, `ASTER`, `SWEAT`, `RHEA`, `NEAR`, `nrUsdt`, `AURORA`, and legacy aliases).
   - Requests live `dry=true` cross-chain quotes from `POST https://1click.chaindefuser.com/v0/quote` (`BSC BNB -> NEAR wNEAR`, `BSC USDT -> Arbitrum USDC`, `BSC USDC -> Base USDC`).
   - Verifies every returned `ed25519:...` quote signature in **pure Python stdlib** (RFC 8032) against the official 1-Click manager public key (`ed25519:reYaWhvwu8Jzo3WUM3zhn6VrhuMEF4eADL17qtRVifc`) using the exact `Base58(SHA-256(canonical_json({...quoteRequest, ...quote, timestamp})))` formula from `@defuse-protocol/one-click-sdk-typescript`.
2. **Confidential Intent Envelope (`LOCAL_CONFIDENTIAL_ENVELOPE_SIMULATION`)**:
   - **Coarse Amount Bucketing**: Quantizes exact swap notionals into privacy tiers (`TIER_MICRO_0_50`, `TIER_RETAIL_50_500`, `TIER_MID_500_5000`, `TIER_WHALE_5000_PLUS`) so RFQ solvers cannot fingerprint exact sizes.
   - **Unlinkable Recipient & Refund Commitments**: Replaces raw EVM/NEAR addresses in pre-settlement RFQ payloads with salted domain-separated SHA-256 commitments (`BNB_NEAR_RECIPIENT_V1` / `BNB_NEAR_REFUND_V1`).
   - **Slippage Bound Protection**: Enforces strict `slippage_bps_cap` and `min_amount_out_floor` invariants across commit and reveal.
   - **Fail-Closed Solver Minimal-Disclosure Policy Auditor**: Inspects outbound solver payloads and rejects (`0` tolerance) raw EVM `0x...` addresses, raw `.near` accounts, exact `amount` fields, salts, bearer/API keys, or excessive slippage caps (`> 200 bps` default policy).
3. **Zero-CDN Browser WebCrypto Workbench (`docs/index.html`)**:
   - Independently recomputes `window.crypto.subtle.digest('SHA-256', ...)` for both 1-Click quote hashes and Confidential Intent Envelope commitments right in the browser, with an interactive Seal Studio and Fail-Closed Leak Simulator.

---

## 2. Explicit Simulation vs. Live Mainnet Boundaries

| Component | Label | Cost | What Is Real vs. Simulated |
|---|---|---|---|
| 1-Click Token Catalog & `dry=true` Quotes | `LIVE_1CLICK_READONLY_QUOTE` | `$0.00` | Authentic live HTTPS responses from `1click.chaindefuser.com` + verified production `ed25519` signatures |
| Confidential Auth Gate Check | `LIVE_1CLICK_CONFIDENTIAL_AUTH_PROBE` | `$0.00` | Authentic live `HTTP 401` response confirming server-side JWT gate for `confidentiality="basic"` |
| Confidential Intent Envelope & Solver Audit | `LOCAL_CONFIDENTIAL_ENVELOPE_SIMULATION` | `$0.00` | Deterministic local SHA-256 commit-reveal, amount bucketing, and minimal-disclosure RFQ filtering (`0` mainnet deposits executed) |

---

## 3. Quickstart (Zero Runtime Dependencies, Python `>=3.10`)

```bash
# 1. Verify the captured live 1-Click receipt, Ed25519 quote signatures, and sealed envelopes
PYTHONPATH=src python -m bnb_near_confidential_intents verify --receipt docs/live_1click_receipt.json

# 2. Fetch a fresh live $0.00 1-Click BSC snapshot and rebuild docs/
PYTHONPATH=src python -m bnb_near_confidential_intents snapshot --docs-dir docs

# 3. Seal a new Confidential Intent Envelope and run the fail-closed solver policy audit
PYTHONPATH=src python -m bnb_near_confidential_intents seal \
  --intent-id demo-001 \
  --origin-asset nep141:bnb.omdep.near \
  --destination-asset nep141:wrap.near \
  --amount-raw 100000000000000000 \
  --usd 43.57 \
  --recipient shielded-alice.near \
  --refund-to 0x742d35Cc6634C0532925a3b844Bc454e4438f44e

# 4. Run full offline unit test suite
python -m pytest tests -v
```

---

## 4. Repository Structure

- `src/bnb_near_confidential_intents/crypto.py` — Pure-Python stdlib Base58, canonical JSON, RFC 8032 Ed25519 verification, and 1-Click `quoteHash` verifier
- `src/bnb_near_confidential_intents/oneclick_client.py` — Zero-fee read-only client for `/v0/tokens`, `/v0/quote` (`dry=true`), and `confidentiality=basic` auth probe
- `src/bnb_near_confidential_intents/envelope.py` — Amount bucketing, unlinkable recipient commitments, slippage guardrails, and SHA-256 commit-reveal
- `src/bnb_near_confidential_intents/auditor.py` — Fail-closed Solver Minimal-Disclosure Policy Auditor & full receipt bundle verifier
- `src/bnb_near_confidential_intents/generator.py` — Receipt & zero-CDN HTML5 WebCrypto workbench generator
- `docs/index.html`, `docs/proof.html`, `docs/live_1click_receipt.json` — Live GitHub Pages WebCrypto verifier & proof trace
- `tests/` — Offline `pytest` suite (`test_crypto_1click.py`, `test_envelope_and_reveal.py`, `test_auditor_and_receipt.py`)

## License

MIT License — see [LICENSE](LICENSE).
