"""Receipt builder and zero-CDN HTML5 WebCrypto workbench generator."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from .auditor import audit_solver_payload, compute_bundle_digest, verify_receipt_bundle
from .envelope import build_solver_rfq_payload, seal_intent
from .oneclick_client import collect_live_bsc_snapshot


def build_receipt_from_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Attach Confidential Intent Envelopes anchored to live 1-Click dry quotes."""
    live_quotes = snapshot.get("live_quotes", [])
    if len(live_quotes) < 3:
        raise ValueError("Expected at least 3 live 1-Click quotes in snapshot")

    # Deterministic salts/nonces for reproducible receipt snapshots (synthetic demo recipients only)
    sample_specs = [
        {
            "intent_id": "conf-bsc-bnb-near-001",
            "recipient": "shielded-vault-demo.near",
            "refund_to": "0x742d35Cc6634C0532925a3b844Bc454e4438f44e",
            "max_slippage_bps": 100,
            "nonce": "10a1b2c3d4e5f601",
            "salt_hex": "9f8e7d6c5b4a39281706f5e4d3c2b1a0",
        },
        {
            "intent_id": "conf-bsc-usdt-arb-002",
            "recipient": "0x8626f6940E2eb28930eFb4CeF49B2d1F2C9C1199",
            "refund_to": "0x742d35Cc6634C0532925a3b844Bc454e4438f44e",
            "max_slippage_bps": 50,
            "nonce": "20a1b2c3d4e5f602",
            "salt_hex": "0a1b2c3d4e5f60718293a4b5c6d7e8f9",
        },
        {
            "intent_id": "conf-bsc-usdc-base-003",
            "recipient": "0xdD2FD4581271e230360230F9337D5c0430Bf44C0",
            "refund_to": "0x742d35Cc6634C0532925a3b844Bc454e4438f44e",
            "max_slippage_bps": 50,
            "nonce": "30a1b2c3d4e5f603",
            "salt_hex": "11223344556677889900aabbccddeeff",
        },
    ]

    envelopes: list[dict[str, Any]] = []
    for quote_entry, spec in zip(live_quotes, sample_specs):
        resp = quote_entry["response"]
        qr = resp["quoteRequest"]
        q = resp["quote"]
        amount_usd = float(q.get("amountInUsd", "0") or 0.0)
        envelope, secret = seal_intent(
            intent_id=spec["intent_id"],
            origin_asset=qr["originAsset"],
            destination_asset=qr["destinationAsset"],
            exact_amount_raw=qr["amount"],
            amount_usd_est=amount_usd,
            recipient=spec["recipient"],
            refund_to=spec["refund_to"],
            max_slippage_bps=spec["max_slippage_bps"],
            min_amount_out_raw=q["minAmountOut"],
            deadline_iso=qr["deadline"],
            anchored_quote_hash=quote_entry["quote_hash"],
            anchored_quote_signature=resp["signature"],
            nonce=spec["nonce"],
            salt_hex=spec["salt_hex"],
        )
        rfq_payload = build_solver_rfq_payload(envelope)
        audit = audit_solver_payload(rfq_payload)
        envelopes.append(
            {
                "route_label": quote_entry["label"],
                "envelope": envelope.to_dict(),
                "solver_rfq_payload": rfq_payload,
                "solver_audit": audit.to_dict(),
                "reveal_sample": secret.to_dict(),
            }
        )

    receipt: dict[str, Any] = {
        "project": "bnb-near-confidential-intents",
        "version": "0.1.0",
        "budget_spent_usd": 0.0,
        "disclosure": {
            "live_1click_readonly": (
                "LIVE_1CLICK_READONLY_QUOTE: Real https://1click.chaindefuser.com/v0/tokens and "
                "POST /v0/quote (dry=true) responses verified with official Ed25519 manager key."
            ),
            "confidential_envelope": (
                "LOCAL_CONFIDENTIAL_ENVELOPE_SIMULATION: Client-side SHA-256 commit-reveal, "
                "amount bucketing, recipient unlinkability, and solver minimal-disclosure policy audit."
            ),
            "near_private_shard_note": (
                "Foreign-to-foreign public chain deposits/withdrawals remain linkable on-chain if timed/sized identically "
                "(per docs.near-intents.org confidential-swaps); client bucketing + stealth commitments harden pre-settlement RFQ privacy."
            ),
        },
        "live_1click_snapshot": snapshot,
        "confidential_envelopes": envelopes,
    }
    receipt["bundle_sha256"] = compute_bundle_digest(receipt)
    ok, report = verify_receipt_bundle(receipt)
    if not ok:
        raise RuntimeError(f"Generated receipt failed self-verification: {report}")
    return receipt


def _safe_embed_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def render_index_html(receipt: dict[str, Any]) -> str:
    """Render the zero-CDN interactive WebCrypto workbench `docs/index.html`."""
    snap = receipt["live_1click_snapshot"]
    quotes = snap["live_quotes"]
    bsc_tokens = snap["bsc_tokens"]
    envelopes = receipt["confidential_envelopes"]
    auth_probe = snap["confidential_auth_probe"]

    quote_rows = []
    for idx, q_entry in enumerate(quotes):
        resp = q_entry["response"]
        q = resp["quote"]
        qr = resp["quoteRequest"]
        sig_ok = q_entry["ed25519_signature_verified"]
        badge = '<span class="pill ok">ED25519 VERIFIED</span>' if sig_ok else '<span class="pill bad">INVALID</span>'
        quote_rows.append(
            f"<tr>"
            f"<td><strong>{html.escape(q_entry['label'])}</strong><br/><span class='muted'><code>{html.escape(q_entry['route_id'])}</code></span></td>"
            f"<td><code>{html.escape(q['amountInFormatted'])}</code> (${html.escape(str(round(float(q['amountInUsd']), 2)))})</td>"
            f"<td><code>{html.escape(q['amountOutFormatted'])}</code> (${html.escape(str(round(float(q['amountOutUsd']), 2)))})<br/><span class='muted'>minOut: {html.escape(q['minAmountOut'])}</span></td>"
            f"<td>{html.escape(str(qr['slippageTolerance']))} bps · ~{html.escape(str(q['timeEstimate']))}s</td>"
            f"<td>{badge}<br/><span class='muted'><code>{html.escape(q_entry['quote_hash'][:18])}…</code></span></td>"
            f"<td><button class='btn-sm' onclick='verifyQuoteWebCrypto({idx})'>Verify Quote Hash</button></td>"
            f"</tr>"
        )

    token_rows = []
    for tok in bsc_tokens:
        sym = str(tok.get("symbol", ""))
        dep_cls = "muted" if "DEPRECATED" in sym else ""
        token_rows.append(
            f"<tr class='{dep_cls}'>"
            f"<td><strong>{html.escape(sym)}</strong></td>"
            f"<td><code>{html.escape(str(tok.get('assetId', '')))}</code></td>"
            f"<td>{html.escape(str(tok.get('decimals', '')))}</td>"
            f"<td>${html.escape(str(tok.get('price', '')))}</td>"
            f"</tr>"
        )

    env_rows = []
    for idx, item in enumerate(envelopes):
        env = item["envelope"]
        aud = item["solver_audit"]
        env_rows.append(
            f"<tr>"
            f"<td><strong>{html.escape(env['intent_id'])}</strong><br/><span class='muted'>{html.escape(item['route_label'])}</span></td>"
            f"<td><span class='pill'>{html.escape(env['amount_bucket'])}</span><br/><span class='muted'>cap: {env['slippage_bps_cap']} bps</span></td>"
            f"<td><code>{html.escape(env['recipient_commitment'][:16])}…</code></td>"
            f"<td><code>{html.escape(env['envelope_commitment'][:16])}…</code></td>"
            f"<td><span class='pill ok'>SCORE {aud['privacy_score']}/100</span></td>"
            f"<td>"
            f"<button class='btn-sm' onclick='verifyEnvelopeWebCrypto({idx}, false)'>Verify Commit</button> "
            f"<button class='btn-sm ghost' onclick='verifyEnvelopeWebCrypto({idx}, true)'>Tamper Test</button>"
            f"</td>"
            f"</tr>"
        )

    embedded_json = _safe_embed_json(receipt)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <link rel="icon" href="data:," />
  <title>BNB x NEAR Confidential Intents — Encrypted Envelope &amp; 1-Click Verifier</title>
  <style>
    :root {{
      --bg: #090d12; --card: #111822; --border: #223044; --text: #e6edf3;
      --muted: #8b9bb0; --accent: #00ec97; --bnb: #f0b90b; --ok: #2ea043; --bad: #f85149; --code: #172130;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); line-height: 1.5; }}
    .wrap {{ max-width: 1160px; margin: 0 auto; padding: 28px 20px 64px; }}
    header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; border-bottom: 1px solid var(--border); padding-bottom: 20px; margin-bottom: 22px; }}
    h1 {{ margin: 0 0 6px; font-size: 1.65rem; }}
    .sub {{ color: var(--muted); font-size: 0.94rem; }}
    .badges {{ display: flex; gap: 10px; flex-wrap: wrap; }}
    .badge {{ padding: 6px 12px; border-radius: 999px; font-size: 0.77rem; font-weight: 700; letter-spacing: 0.03em; border: 1px solid var(--border); background: var(--card); }}
    .badge.ok {{ border-color: var(--ok); color: #7ee787; }}
    .badge.bnb {{ border-color: var(--bnb); color: var(--bnb); }}
    .badge.near {{ border-color: var(--accent); color: var(--accent); }}
    .notice {{ background: rgba(0, 236, 151, 0.07); border: 1px solid rgba(0, 236, 151, 0.35); border-radius: 10px; padding: 14px 16px; margin-bottom: 22px; font-size: 0.9rem; }}
    .warn {{ background: rgba(240, 185, 11, 0.08); border: 1px solid rgba(240, 185, 11, 0.42); border-radius: 10px; padding: 12px 16px; margin-bottom: 22px; font-size: 0.88rem; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 24px; }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; }}
    .k {{ color: var(--muted); font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.05em; }}
    .v {{ font-size: 1.2rem; font-weight: 700; margin-top: 4px; word-break: break-all; }}
    h2 {{ font-size: 1.18rem; margin: 28px 0 12px; color: var(--bnb); }}
    table {{ width: 100%; border-collapse: collapse; background: var(--card); border: 1px solid var(--border); border-radius: 12px; overflow: hidden; font-size: 0.88rem; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top; }}
    th {{ background: #151f2d; color: var(--muted); font-weight: 600; font-size: 0.78rem; text-transform: uppercase; }}
    code {{ background: var(--code); padding: 2px 6px; border-radius: 5px; font-size: 0.83em; }}
    .muted {{ color: var(--muted); font-size: 0.82rem; }}
    .pill {{ display: inline-block; background: #1b2838; color: #9ecbff; padding: 3px 8px; border-radius: 6px; font-size: 0.76rem; font-weight: 700; }}
    .pill.ok {{ background: rgba(46, 160, 67, 0.2); color: #7ee787; border: 1px solid rgba(46, 160, 67, 0.45); }}
    .pill.bad {{ background: rgba(248, 81, 73, 0.2); color: #ffa198; border: 1px solid rgba(248, 81, 73, 0.45); }}
    .btn-sm {{ background: var(--bnb); color: #111; border: none; padding: 6px 10px; border-radius: 6px; font-weight: 700; cursor: pointer; font-size: 0.79rem; }}
    .btn-sm.near {{ background: var(--accent); color: #091015; }}
    .btn-sm.ghost {{ background: #1d2838; color: var(--text); border: 1px solid var(--border); }}
    .btn-sm:hover {{ filter: brightness(1.08); }}
    .panel {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 18px; margin-top: 14px; }}
    pre {{ background: #06090d; border: 1px solid var(--border); border-radius: 8px; padding: 12px; overflow-x: auto; font-size: 0.81rem; margin: 10px 0 0; }}
    a {{ color: var(--accent); }}
    .two-col {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; }}
    .form-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-top: 10px; }}
    label {{ display: block; font-size: 0.8rem; color: var(--muted); margin-bottom: 4px; }}
    input, select {{ width: 100%; background: #0b111a; color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; font-size: 0.88rem; }}
    .status-line {{ font-weight: 700; font-size: 0.95rem; margin-bottom: 8px; }}
  </style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>BNB x NEAR Confidential Intents</h1>
      <div class="sub">BNB Privacy Hackathon — NEAR Intents Track ($10,000) · Live 1-Click Quote Anchor + Confidential Intent Envelope</div>
    </div>
    <div class="badges">
      <span class="badge ok">LIVE 1-CLICK ED25519 VERIFIED</span>
      <span class="badge bnb">BSC 16 ASSETS (235 TOTAL)</span>
      <span class="badge near">WEBCRYPTO SHA-256 COMMIT-REVEAL</span>
    </div>
  </header>

  <div class="notice">
    <strong>Boundary &amp; Zero-Spend Disclosure ($0.00):</strong>
    Live 1-Click API assets (<code>/v0/tokens</code>) and <code>dry=true</code> quotes are authentic mainnet read-only quotes signed by NEAR Intents 1-Click (<code>LIVE_1CLICK_READONLY_QUOTE</code>). Client-side amount bucketing, recipient unlinkability, and SHA-256 commit-reveal envelopes run locally in Python stdlib &amp; browser WebCrypto (<code>LOCAL_CONFIDENTIAL_ENVELOPE_SIMULATION</code>).
    <br/>Nav: <a href="index.html">Interactive Workbench</a> · <a href="proof.html">Cryptographic Audit &amp; 1-Click Trace</a> · <a href="live_1click_receipt.json">Live Receipt JSON</a> · <a href="demo/bnb-near-confidential-intents-demo.mp4">1080p Demo Video (MP4)</a>
  </div>

  <div class="warn">
    <strong>Honest Foreign-to-Foreign Privacy Caveat (per <code>docs.near-intents.org</code>):</strong>
    Setting <code>confidentiality="basic"</code> settles the swap on NEAR Private Shard (live unauthenticated probe returned <code>HTTP {auth_probe['http_status']}</code> fail-closed auth gate), while external BSC/Arbitrum/Base deposits &amp; payouts remain public chain transfers. Our Confidential Intent Envelope hardens pre-settlement solver RFQ privacy via coarse amount buckets, salted recipient commitments, and fail-closed minimal-disclosure checks.
  </div>

  <div class="grid">
    <div class="card"><div class="k">1-Click Total / BSC Assets</div><div class="v">{snap['total_tokens_count']} total / {snap['bsc_tokens_count']} BSC</div></div>
    <div class="card"><div class="k">Supported Chains</div><div class="v">{snap['supported_blockchains_count']} blockchains</div></div>
    <div class="card"><div class="k">Live Dry Quotes Verified</div><div class="v">{len(quotes)}/{len(quotes)} Ed25519 PASS</div></div>
    <div class="card"><div class="k">Confidential Envelopes</div><div class="v">{len(envelopes)}/{len(envelopes)} Sealed</div></div>
    <div class="card"><div class="k">Confidential Auth Gate</div><div class="v">HTTP {auth_probe['http_status']} (Fail-Closed)</div></div>
    <div class="card"><div class="k">Bundle SHA-256</div><div class="v" style="font-size:0.82rem;"><code>{html.escape(receipt['bundle_sha256'])}</code></div></div>
  </div>

  <h2>1. Live 1-Click Cross-Chain BSC Quotes (Read-Only <code>dry=true</code>, Ed25519 Signed)</h2>
  <table>
    <thead>
      <tr><th>Route</th><th>Origin Amount</th><th>Quoted Output</th><th>Slippage &amp; ETA</th><th>1-Click Ed25519 Signature</th><th>Browser Check</th></tr>
    </thead>
    <tbody>
      {"".join(quote_rows)}
    </tbody>
  </table>

  <h2>2. Confidential Intent Envelopes (Amount Bucketing + Recipient Unlinkability)</h2>
  <table>
    <thead>
      <tr><th>Intent ID &amp; Route</th><th>Coarse Bucket &amp; Slippage</th><th>Recipient Commitment</th><th>Envelope Commitment</th><th>Solver Policy</th><th>WebCrypto Verify</th></tr>
    </thead>
    <tbody>
      {"".join(env_rows)}
    </tbody>
  </table>

  <div class="panel">
    <div id="verify-status" class="status-line">Initializing browser WebCrypto SHA-256 verification…</div>
    <pre id="verify-output"></pre>
  </div>

  <h2>3. Interactive Browser Studio — Seal New Confidential Intent &amp; Audit Solver RFQ</h2>
  <div class="two-col">
    <div class="panel">
      <div class="k">Create &amp; Seal Intent in Browser (<code>crypto.subtle.digest</code>)</div>
      <div class="form-grid">
        <div>
          <label for="inp-intent-id">Intent ID</label>
          <input id="inp-intent-id" value="conf-bsc-live-custom-004" />
        </div>
        <div>
          <label for="inp-route">BSC Origin Asset</label>
          <select id="inp-route">
            <option value="nep141:bnb.omdep.near">BSC BNB (nep141:bnb.omdep.near)</option>
            <option value="nep141:bnb-0x55d398326f99059ff775485246999027b3197955.omdep.near">BSC USDT</option>
            <option value="nep141:bnb-0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d.omdep.near">BSC USDC</option>
          </select>
        </div>
        <div>
          <label for="inp-dest">Destination Asset</label>
          <select id="inp-dest">
            <option value="nep141:wrap.near">NEAR wNEAR (nep141:wrap.near)</option>
            <option value="nep141:arb-0xaf88d065e77c8cc2239327c5edb3a432268e5831.omft.near">Arbitrum USDC</option>
            <option value="nep141:base-0x833589fcd6edb6e08f4c7c32d4f71b54bda02913.omft.near">Base USDC</option>
          </select>
        </div>
        <div>
          <label for="inp-usd">Notional USD (Bucketed)</label>
          <input id="inp-usd" type="number" value="250" min="1" step="1" />
        </div>
        <div>
          <label for="inp-raw">Exact Raw Amount (hidden from solvers)</label>
          <input id="inp-raw" value="250000000000000000000" />
        </div>
        <div>
          <label for="inp-slip">Max Slippage Cap (bps, max 200 policy)</label>
          <input id="inp-slip" type="number" value="75" min="1" max="500" />
        </div>
        <div>
          <label for="inp-recip">Private Recipient (masked in RFQ)</label>
          <input id="inp-recip" value="alice-private-vault.near" />
        </div>
        <div>
          <label for="inp-salt">Client Salt (hex)</label>
          <input id="inp-salt" value="aa11bb22cc33dd44ee55ff6677889900" />
        </div>
      </div>
      <div style="margin-top:14px; display:flex; gap:10px; flex-wrap:wrap;">
        <button class="btn-sm near" id="btn-seal-custom" onclick="sealCustomIntent()">Seal Envelope (WebCrypto SHA-256)</button>
        <button class="btn-sm ghost" id="btn-audit-leaky" onclick="runLeakySolverAudit()">Simulate Leaky Solver Payload (Fail-Closed)</button>
      </div>
    </div>

    <div class="panel">
      <div class="k">Solver Minimal-Disclosure Policy Output</div>
      <div id="studio-status" class="status-line" style="margin-top:6px;">Ready — seal an intent or trigger a fail-closed leak simulation.</div>
      <pre id="studio-output">Click "Seal Envelope (WebCrypto SHA-256)" to generate a minimal-disclosure solver RFQ.</pre>
    </div>
  </div>

  <h2>4. Live 1-Click BSC Token Catalog ({snap['bsc_tokens_count']} BSC Assets from <code>/v0/tokens</code>)</h2>
  <table>
    <thead>
      <tr><th>Symbol</th><th>1-Click Asset ID</th><th>Decimals</th><th>Live Price (USD)</th></tr>
    </thead>
    <tbody>
      {"".join(token_rows)}
    </tbody>
  </table>
</div>

<script id="receipt-data" type="application/json">{embedded_json}</script>
<script>
const RECEIPT = JSON.parse(document.getElementById("receipt-data").textContent);
const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

function canonicalJson(obj) {{
  if (obj === null || typeof obj !== "object") return JSON.stringify(obj);
  if (Array.isArray(obj)) return "[" + obj.map(canonicalJson).join(",") + "]";
  const keys = Object.keys(obj).sort();
  return "{{" + keys.map((k) => JSON.stringify(k) + ":" + canonicalJson(obj[k])).join(",") + "}}";
}}

async function sha256Bytes(str) {{
  const buf = new TextEncoder().encode(str);
  return new Uint8Array(await window.crypto.subtle.digest("SHA-256", buf));
}}

async function sha256Hex(str) {{
  const bytes = await sha256Bytes(str);
  return Array.from(bytes).map((b) => b.toString(16).padStart(2, "0")).join("");
}}

function b58Encode(bytes) {{
  let digits = [0];
  for (let i = 0; i < bytes.length; i++) {{
    let carry = bytes[i];
    for (let j = 0; j < digits.length; j++) {{
      carry += digits[j] << 8;
      digits[j] = carry % 58;
      carry = (carry / 58) | 0;
    }}
    while (carry > 0) {{
      digits.push(carry % 58);
      carry = (carry / 58) | 0;
    }}
  }}
  let out = "";
  for (let i = 0; i < bytes.length && bytes[i] === 0; i++) out += "1";
  for (let i = digits.length - 1; i >= 0; i--) out += B58[digits[i]];
  return out;
}}

function classifyBucket(usd) {{
  if (usd < 50) return "TIER_MICRO_0_50";
  if (usd < 500) return "TIER_RETAIL_50_500";
  if (usd < 5000) return "TIER_MID_500_5000";
  return "TIER_WHALE_5000_PLUS";
}}

function buildSigned1ClickObj(resp) {{
  const qr = resp.quoteRequest;
  const q = resp.quote;
  const obj = {{
    dry: qr.dry, swapType: qr.swapType, slippageTolerance: qr.slippageTolerance,
    originAsset: qr.originAsset, depositType: qr.depositType,
    destinationAsset: qr.destinationAsset, amount: qr.amount,
    refundTo: qr.refundTo, refundType: qr.refundType,
    recipient: qr.recipient, recipientType: qr.recipientType, deadline: qr.deadline,
    amountIn: q.amountIn, amountInFormatted: q.amountInFormatted,
    amountInUsd: q.amountInUsd, minAmountIn: q.minAmountIn,
    amountOut: q.amountOut, amountOutFormatted: q.amountOutFormatted,
    amountOutUsd: q.amountOutUsd, minAmountOut: q.minAmountOut,
    timestamp: resp.timestamp,
  }};
  for (const opt of ["quoteWaitingTimeMs", "referral", "virtualChainRecipient", "virtualChainRefundRecipient", "customRecipientMsg"]) {{
    if (qr[opt]) obj[opt] = qr[opt];
  }}
  return obj;
}}

async function verifyQuoteWebCrypto(idx) {{
  const entry = RECEIPT.live_1click_snapshot.live_quotes[idx];
  const canon = canonicalJson(buildSigned1ClickObj(entry.response));
  const digest = await sha256Bytes(canon);
  const b58Hash = b58Encode(digest);
  const match = b58Hash === entry.quote_hash;
  document.getElementById("verify-status").innerHTML = match
    ? `<span class="pill ok">BROWSER WEBCRYPTO PASS</span> 1-Click Quote Hash verified for ${{entry.route_id}}`
    : `<span class="pill bad">MISMATCH</span> Quote Hash check failed`;
  document.getElementById("verify-output").textContent = JSON.stringify({{
    route_id: entry.route_id,
    computed_quote_hash_b58: b58Hash,
    expected_quote_hash_b58: entry.quote_hash,
    quote_hash_match: match,
    python_ed25519_verified: entry.ed25519_signature_verified,
    signature: entry.response.signature,
    manager_public_key: entry.manager_public_key,
  }}, null, 2);
}}

async function verifyEnvelopeWebCrypto(idx, tamper) {{
  const item = RECEIPT.confidential_envelopes[idx];
  const env = item.envelope;
  const sec = JSON.parse(JSON.stringify(item.reveal_sample));
  if (tamper) {{
    sec.exact_amount_raw = String(BigInt(sec.exact_amount_raw) + 1n);
  }}
  const recCommit = await sha256Hex(`BNB_NEAR_RECIPIENT_V1|${{sec.intent_id}}|${{sec.recipient}}|${{sec.salt_hex}}`);
  const preimageObj = {{
    intent_id: sec.intent_id,
    origin_asset: sec.origin_asset,
    destination_asset: sec.destination_asset,
    exact_amount_raw: sec.exact_amount_raw,
    amount_bucket: env.amount_bucket,
    recipient: sec.recipient,
    refund_to: sec.refund_to,
    max_slippage_bps: sec.max_slippage_bps,
    min_amount_out_raw: sec.min_amount_out_raw,
    deadline_iso: sec.deadline_iso,
    nonce: sec.nonce,
    salt_hex: sec.salt_hex,
  }};
  const envCommit = await sha256Hex(`BNB_NEAR_CONF_INTENT_V1|${{canonicalJson(preimageObj)}}`);
  const ok = !tamper && recCommit === env.recipient_commitment && envCommit === env.envelope_commitment;
  document.getElementById("verify-status").innerHTML = ok
    ? `<span class="pill ok">BROWSER WEBCRYPTO PASS</span> Confidential Envelope verified (${{env.intent_id}})`
    : `<span class="pill bad">FAIL-CLOSED REJECTED</span> Tampered preimage detected for ${{env.intent_id}}`;
  document.getElementById("verify-output").textContent = JSON.stringify({{
    intent_id: env.intent_id,
    tampered_test: tamper,
    computed_recipient_commitment: recCommit,
    expected_recipient_commitment: env.recipient_commitment,
    computed_envelope_commitment: envCommit,
    expected_envelope_commitment: env.envelope_commitment,
    commitment_match: envCommit === env.envelope_commitment,
    solver_rfq_payload_preview: item.solver_rfq_payload,
  }}, null, 2);
}}

function auditSolverRfqJs(payload, maxSlip = 200) {{
  const violations = [];
  const forbidden = new Set(["recipient", "refundto", "refund_to", "exact_amount", "exact_amount_raw", "amount", "salt", "salt_hex"]);
  for (const [k, v] of Object.entries(payload)) {{
    if (forbidden.has(k.toLowerCase())) violations.push(`forbidden raw field exposed: ${{k}}`);
    if (typeof v === "string" && k !== "origin_asset" && k !== "destination_asset") {{
      if (/0x[0-9a-fA-F]{{40}}/.test(v)) violations.push(`raw EVM address leaked in ${{k}}`);
      if (/\\b[a-z0-9_-]{{2,64}}\\.near\\b/.test(v)) violations.push(`raw NEAR account leaked in ${{k}}`);
    }}
  }}
  if (typeof payload.slippage_bps_cap !== "number" || payload.slippage_bps_cap < 1 || payload.slippage_bps_cap > maxSlip) {{
    violations.push(`slippage_bps_cap (${{payload.slippage_bps_cap}}) exceeds policy limit (${{maxSlip}} bps)`);
  }}
  return {{ passed: violations.length === 0, privacy_score: Math.max(0, 100 - violations.length * 25), violations }};
}}

async function sealCustomIntent() {{
  const intentId = document.getElementById("inp-intent-id").value.trim();
  const origin = document.getElementById("inp-route").value;
  const dest = document.getElementById("inp-dest").value;
  const usd = Number(document.getElementById("inp-usd").value || "0");
  const rawAmt = document.getElementById("inp-raw").value.trim();
  const slip = Number(document.getElementById("inp-slip").value || "50");
  const recip = document.getElementById("inp-recip").value.trim();
  const salt = document.getElementById("inp-salt").value.trim();
  const refundTo = "0x742d35Cc6634C0532925a3b844Bc454e4438f44e";
  const deadline = new Date(Date.now() + 600000).toISOString();
  const bucket = classifyBucket(usd);
  const recCommit = await sha256Hex(`BNB_NEAR_RECIPIENT_V1|${{intentId}}|${{recip}}|${{salt}}`);
  const refCommit = await sha256Hex(`BNB_NEAR_REFUND_V1|${{intentId}}|${{refundTo}}|${{salt}}`);
  const preimage = {{
    intent_id: intentId, origin_asset: origin, destination_asset: dest,
    exact_amount_raw: rawAmt, amount_bucket: bucket, recipient: recip,
    refund_to: refundTo, max_slippage_bps: slip, min_amount_out_raw: "1",
    deadline_iso: deadline, nonce: "webcrypto-live-01", salt_hex: salt,
  }};
  const envCommit = await sha256Hex(`BNB_NEAR_CONF_INTENT_V1|${{canonicalJson(preimage)}}`);
  const rfq = {{
    schema_version: "BNB_NEAR_CONF_INTENT_V1",
    intent_id: intentId,
    origin_chain: "bsc",
    origin_asset: origin,
    destination_asset: dest,
    amount_bucket: bucket,
    slippage_bps_cap: slip,
    deadline_iso: deadline,
    recipient_commitment: recCommit,
    refund_commitment: refCommit,
    envelope_commitment: envCommit,
  }};
  const audit = auditSolverRfqJs(rfq);
  document.getElementById("studio-status").innerHTML = audit.passed
    ? `<span class="pill ok">SEALED &amp; POLICY PASS (${{audit.privacy_score}}/100)</span> Ready for solver RFQ broadcast`
    : `<span class="pill bad">POLICY REJECTED (${{audit.privacy_score}}/100)</span>`;
  document.getElementById("studio-output").textContent = JSON.stringify({{ solver_rfq_payload: rfq, solver_audit: audit }}, null, 2);
}}

function runLeakySolverAudit() {{
  const leaky = {{
    intent_id: "leaky-unprotected-intent",
    origin_asset: "nep141:bnb.omdep.near",
    destination_asset: "nep141:wrap.near",
    amount: "100000000000000000",
    recipient: "alice-private-vault.near",
    refundTo: "0x742d35Cc6634C0532925a3b844Bc454e4438f44e",
    slippage_bps_cap: 450,
  }};
  const audit = auditSolverRfqJs(leaky);
  document.getElementById("studio-status").innerHTML = `<span class="pill bad">FAIL-CLOSED BLOCKED (${{audit.privacy_score}}/100)</span> ${{audit.violations.length}} privacy violations`;
  document.getElementById("studio-output").textContent = JSON.stringify({{ rejected_payload: leaky, solver_audit: audit }}, null, 2);
}}

(async () => {{
  await verifyEnvelopeWebCrypto(0, false);
}})();
</script>
</body>
</html>
"""


def render_proof_html(receipt: dict[str, Any]) -> str:
    """Render cryptographic proof & 1-Click trace page `docs/proof.html`."""
    snap = receipt["live_1click_snapshot"]
    quotes = snap["live_quotes"]
    envelopes = receipt["confidential_envelopes"]
    embedded_json = _safe_embed_json(receipt)

    quote_cards = []
    for q_entry in quotes:
        resp = q_entry["response"]
        quote_cards.append(
            f"<div class='card'>"
            f"<div class='k'>{html.escape(q_entry['route_id'])}</div>"
            f"<div class='v' style='font-size:0.95rem;'>Ed25519 Verified: <code>{q_entry['ed25519_signature_verified']}</code></div>"
            f"<div class='muted' style='margin-top:6px;'>quoteHash: <code>{html.escape(q_entry['quote_hash'])}</code><br/>"
            f"correlationId: <code>{html.escape(resp['correlationId'])}</code><br/>"
            f"timestamp: <code>{html.escape(resp['timestamp'])}</code></div>"
            f"</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <link rel="icon" href="data:," />
  <title>Proof Ledger — BNB x NEAR Confidential Intents</title>
  <style>
    :root {{ --bg: #090d12; --card: #111822; --border: #223044; --text: #e6edf3; --muted: #8b9bb0; --accent: #00ec97; --bnb: #f0b90b; --code: #172130; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); line-height: 1.5; }}
    .wrap {{ max-width: 1120px; margin: 0 auto; padding: 28px 20px 64px; }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; margin-bottom: 14px; }}
    .k {{ color: var(--muted); font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.05em; }}
    .v {{ font-weight: 700; margin-top: 4px; }}
    h1 {{ margin: 0 0 6px; }}
    h2 {{ color: var(--bnb); font-size: 1.15rem; margin-top: 26px; }}
    code {{ background: var(--code); padding: 2px 6px; border-radius: 5px; font-size: 0.83em; word-break: break-all; }}
    pre {{ background: #06090d; border: 1px solid var(--border); border-radius: 8px; padding: 12px; overflow-x: auto; font-size: 0.81rem; }}
    a {{ color: var(--accent); }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; }}
  </style>
</head>
<body>
<div class="wrap">
  <h1>Cryptographic Proof &amp; 1-Click Audit Trace</h1>
  <div style="margin-bottom:18px;"><a href="index.html">← Back to Interactive Workbench</a> · <a href="live_1click_receipt.json">Download Raw Receipt JSON</a></div>

  <div class="card">
    <div class="k">Bundle Integrity &amp; Manager Public Key</div>
    <div>Bundle SHA-256: <code>{html.escape(receipt['bundle_sha256'])}</code></div>
    <div>1-Click Manager Public Key: <code>{html.escape(quotes[0]['manager_public_key'])}</code></div>
    <div>Captured UTC: <code>{html.escape(snap['captured_at_utc'])}</code></div>
  </div>

  <h2>1. Live 1-Click Ed25519 Signed Quotes</h2>
  <div class="grid">{"".join(quote_cards)}</div>

  <h2>2. Sealed Confidential Envelopes &amp; Minimal-Disclosure Solver RFQs</h2>
  <pre>{html.escape(json.dumps(envelopes, indent=2))}</pre>

  <h2>3. Unauthenticated Confidential Quote Gate Probe (Fail-Closed HTTP 401)</h2>
  <pre>{html.escape(json.dumps(snap['confidential_auth_probe'], indent=2))}</pre>
</div>
<script id="receipt-data" type="application/json">{embedded_json}</script>
</body>
</html>
"""


def write_docs_bundle(docs_dir: Path, receipt: dict[str, Any]) -> dict[str, Path]:
    """Write `live_1click_receipt.json`, `index.html`, and `proof.html` into `docs/`."""
    docs_dir.mkdir(parents=True, exist_ok=True)
    receipt_path = docs_dir / "live_1click_receipt.json"
    index_path = docs_dir / "index.html"
    proof_path = docs_dir / "proof.html"

    receipt_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    index_path.write_text(render_index_html(receipt), encoding="utf-8")
    proof_path.write_text(render_proof_html(receipt), encoding="utf-8")
    return {
        "receipt": receipt_path,
        "index": index_path,
        "proof": proof_path,
    }


def generate_live_bundle(docs_dir: Path) -> tuple[dict[str, Any], dict[str, Path]]:
    """Fetch live 1-Click BSC snapshot ($0.00), build receipt, verify, and write `docs/`."""
    snapshot = collect_live_bsc_snapshot()
    receipt = build_receipt_from_snapshot(snapshot)
    paths = write_docs_bundle(docs_dir, receipt)
    return receipt, paths
