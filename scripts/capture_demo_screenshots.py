#!/usr/bin/env python3
"""Capture 1440x900 Playwright Chrome screenshots of the BNB x NEAR Confidential Intents WebCrypto workbench."""

from __future__ import annotations

import functools
import http.server
import socketserver
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
DEMO_DIR = DOCS_DIR / "demo"


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass


def main() -> int:
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    handler = functools.partial(_QuietHandler, directory=str(DOCS_DIR))
    with socketserver.TCPServer(("127.0.0.1", 0), handler) as httpd:
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{port}"

        errors: list[str] = []
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            page.on("pageerror", lambda err: errors.append(f"pageerror: {err}"))
            page.on(
                "console",
                lambda msg: errors.append(f"console.{msg.type}: {msg.text}") if msg.type == "error" else None,
            )

            page.goto(f"{base_url}/index.html", wait_until="networkidle", timeout=20000)
            page.wait_for_function(
                "() => document.getElementById('verify-status')?.textContent?.includes('BROWSER WEBCRYPTO PASS')",
                timeout=10000,
            )
            page.wait_for_timeout(200)

            top_out = DEMO_DIR / "dashboard_top.png"
            page.screenshot(path=str(top_out), full_page=False)
            print(f"[ok] Saved {top_out} ({top_out.stat().st_size} bytes)")

            # Click "Verify Quote Hash" on first live quote row
            page.locator("button:has-text('Verify Quote Hash')").first.click()
            page.wait_for_function(
                "() => document.getElementById('verify-output')?.textContent?.includes('quote_hash_match\": true')",
                timeout=10000,
            )
            page.locator("#verify-status").scroll_into_view_if_needed()
            page.evaluate("window.scrollBy(0, -160)")
            page.wait_for_timeout(200)
            q_out = DEMO_DIR / "quote_verify.png"
            page.screenshot(path=str(q_out), full_page=False)
            print(f"[ok] Saved {q_out} ({q_out.stat().st_size} bytes)")

            # Click "Seal Envelope (WebCrypto SHA-256)"
            page.locator("#btn-seal-custom").scroll_into_view_if_needed()
            page.locator("#btn-seal-custom").click()
            page.wait_for_function(
                "() => document.getElementById('studio-status')?.textContent?.includes('SEALED & POLICY PASS')",
                timeout=10000,
            )
            page.wait_for_timeout(200)
            seal_out = DEMO_DIR / "studio_sealed.png"
            page.screenshot(path=str(seal_out), full_page=False)
            print(f"[ok] Saved {seal_out} ({seal_out.stat().st_size} bytes)")

            # Click "Simulate Leaky Solver Payload (Fail-Closed)"
            page.locator("#btn-audit-leaky").click()
            page.wait_for_function(
                "() => document.getElementById('studio-status')?.textContent?.includes('FAIL-CLOSED BLOCKED')",
                timeout=10000,
            )
            page.wait_for_timeout(200)
            leaky_out = DEMO_DIR / "studio_leaky_blocked.png"
            page.screenshot(path=str(leaky_out), full_page=False)
            print(f"[ok] Saved {leaky_out} ({leaky_out.stat().st_size} bytes)")

            # Proof page
            page.goto(f"{base_url}/proof.html", wait_until="networkidle", timeout=20000)
            page.wait_for_timeout(200)
            proof_out = DEMO_DIR / "proof_top.png"
            page.screenshot(path=str(proof_out), full_page=False)
            print(f"[ok] Saved {proof_out} ({proof_out.stat().st_size} bytes)")

            browser.close()
        httpd.shutdown()
        if errors:
            raise RuntimeError(f"Browser errors encountered: {errors}")
        print("[ok] 0 console/page errors during WebCrypto verification (console_errors=0, page_errors=0)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
