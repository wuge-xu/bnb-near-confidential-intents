# BNB Privacy Hackathon Submission Draft — NEAR Intents: Confidential Intents (`HackQuest`)

> **Event**: BNB Privacy Hackathon ($65,000 USD Total Pool)  
> **Target Track**: **NEAR Intents — Confidential Intents** ($10,000 USD Pool)  
> **HackQuest URL**: `https://www.hackquest.io/hackathons/BNB-Privacy-Hackathon`  
> **Deadline**: `2027-01-15 23:59`  
> **Spend / Principal Used**: `$0.00` (read-only live 1-Click API + offline stdlib Confidential Envelope)

---

## 1. 4 Core HackQuest Submission Links

1. **GitHub Repository (`main`)**: `https://github.com/wuge-xu/bnb-near-confidential-intents` *(independent repository, separate from `bsc-nym-anon-rpc` and `openfour-sealed-launch`)*
2. **Live App / Website URL (GitHub Pages `main /docs`)**: `https://wuge-xu.github.io/bnb-near-confidential-intents/` *(Proof Ledger: `https://wuge-xu.github.io/bnb-near-confidential-intents/proof.html` | Live Receipt JSON: `https://wuge-xu.github.io/bnb-near-confidential-intents/live_1click_receipt.json`)*
3. **Demo Video (`92.57s`, 1080p H.264/AAC, `edge-tts` English narration, `4,474,933` bytes)**:
   - GitHub Pages Direct MP4: `https://wuge-xu.github.io/bnb-near-confidential-intents/demo/bnb-near-confidential-intents-demo.mp4`
   - GitHub Repo Blob: `https://github.com/wuge-xu/bnb-near-confidential-intents/blob/main/docs/demo/bnb-near-confidential-intents-demo.mp4`
   - Local Path: `workspace/hackathon_mvps/bnb_privacy_near_intents/docs/demo/bnb-near-confidential-intents-demo.mp4`
4. **X (Twitter) Post**: *(English draft in Section 4 below — publish from account & paste live X URL at submission)*

---

## 2. Judging Criteria Alignment

### Originality
- **Targets an explicitly documented gap in NEAR Intents**: `docs.near-intents.org` warns that foreign-to-foreign swaps (`confidentiality="basic"`) settle on the NEAR Private Shard while origin/destination chain transfers remain public and size/time-correlatable.
- **Pre-settlement Confidential Intent Envelope**: Introduces client-side coarse USD amount bucketing (`TIER_MICRO_0_50` through `TIER_WHALE_5000_PLUS`), salted SHA-256 recipient/refund unlinkability commitments, and a fail-closed Solver Minimal-Disclosure Policy Auditor that blocks leaky RFQ payloads before broadcast.

### Real-World Applicability
- **Anchored to live BSC cross-chain liquidity**: Connects directly to `https://1click.chaindefuser.com/v0/tokens` (`235` total tokens across `39` chains, `16` BSC assets including `BNB`, `USDT`, `USDC`, `ASTER`, `SWEAT`, `RHEA`, `NEAR`, `nrUsdt`, `AURORA`) and verifies live `dry=true` quotes (`BSC BNB -> NEAR wNEAR`, `BSC USDT -> Arbitrum USDC`, `BSC USDC -> Base USDC`).
- **Real auth-boundary verification**: Proves live unauthenticated `confidentiality="basic"` fails closed with `HTTP 401`, motivating our local pre-submission confidentiality & quote-tamper verification layer.

### Production Readiness
- **Zero runtime dependencies**: Built purely with Python `>=3.10` standard library (including full RFC 8032 Ed25519 signature verification matching `@defuse-protocol/one-click-sdk-typescript@0.1.26` against `ed25519:reYaWhvwu8Jzo3WUM3zhn6VrhuMEF4eADL17qtRVifc`) plus a zero-CDN HTML5 `window.crypto.subtle.digest('SHA-256', ...)` workbench.
- **Verified checks**: `10/10` offline `pytest` passing, `0` leaks via `leak_guard.py`, `console_errors=0, page_errors=0` in headless Chrome (`1440x900`), and `92.57s` 1080p H.264/AAC narrated demo MP4.
- **Honest labeling**: Every artifact explicitly distinguishes `LIVE_1CLICK_READONLY_QUOTE` (real API data & signatures) from `LOCAL_CONFIDENTIAL_ENVELOPE_SIMULATION` (local cryptography & solver audit).

---

## 3. Copy-Paste Fields — HackQuest (`https://www.hackquest.io/hackathons/BNB-Privacy-Hackathon`)

- **Project Name**: `BNB x NEAR Confidential Intents`
- **Tagline**: `Zero-dependency Confidential Intent Envelope, live 1-Click Ed25519 quote verifier & solver minimal-disclosure auditor for BNB Chain x NEAR Intents.`
- **Track**: `NEAR Intents — Confidential Intents ($10,000)`
- **GitHub Repository URL**: `https://github.com/wuge-xu/bnb-near-confidential-intents`
- **Live Demo / Website URL**: `https://wuge-xu.github.io/bnb-near-confidential-intents/`
- **Demo Video URL**: `https://wuge-xu.github.io/bnb-near-confidential-intents/demo/bnb-near-confidential-intents-demo.mp4`
- **Description**:
  > `BNB x NEAR Confidential Intents` protects cross-chain BSC users before and during NEAR Intents 1-Click execution. It combines a live `$0.00` read-only 1-Click API client (`235` assets / `16` BSC assets, `3` live `dry=true` quotes verified via pure-Python RFC 8032 Ed25519 against the official 1-Click manager key) with a client-side Confidential Intent Envelope (`SHA-256` commit-reveal, coarse USD amount buckets, salted unlinkable recipient commitments, and slippage bounds) and a fail-closed Solver Minimal-Disclosure Policy Auditor that blocks any RFQ leaking raw addresses, exact amounts, or excessive slippage. Includes a zero-CDN browser `window.crypto.subtle.digest('SHA-256', ...)` workbench to verify both 1-Click quote hashes and confidential envelopes live.

---

## 4. English X (Twitter) Post Draft

```text
Built BNB x NEAR Confidential Intents for the @BNBCHAIN Privacy Hackathon (@NEARProtocol Intents track)!

Cross-chain solvers & observers can correlate raw swap sizes and recipient addresses before settlement. Our zero-dependency toolkit adds:
- Pure-Python Ed25519 verification of live 1-Click BSC quotes (16 BSC assets / 235 total)
- SHA-256 Confidential Intent Envelopes (coarse amount buckets + unlinkable recipients + slippage bounds)
- Fail-closed Solver Minimal-Disclosure Policy Auditor + zero-CDN browser WebCrypto verifier

Live App: https://wuge-xu.github.io/bnb-near-confidential-intents/
Repo: https://github.com/wuge-xu/bnb-near-confidential-intents

#BNBChain #NEARIntents #Privacy #Web3 #Hackathon
```
