#!/usr/bin/env python3
"""
pluck.py — a zero-dependency Python client for the Pluck agent APIs.

Pluck (https://plucklive.com) exposes 16 pay-per-call ecommerce / TikTok Shop
endpoints for AI agents, paid in USDC on Base via the x402 v2 protocol
(or unlocked with a Pluck Pro `x-pluck-key` header). This script lets you:

  * score a TikTok hook for FREE via Pluck's public hook-scorer tool endpoint
  * inspect the x402 payment challenge of any paid endpoint (decoded, readable)
  * actually call a paid endpoint when you provide either
        PLUCK_API_KEY    -> sent as the `x-pluck-key` header, or
        PLUCK_PRIVATE_KEY + `pip install eth-account`
                         -> signs an EIP-3009 TransferWithAuthorization and
                            retries with a PAYMENT-SIGNATURE header (x402 v2)

No third-party packages are required for the free / challenge commands.

Examples
--------
  python3 pluck.py endpoints
  python3 pluck.py score-hook --hook "POV: your skincare routine is missing THIS" --product "vitamin C serum"
  python3 pluck.py challenge url-markdown --url https://plucklive.com
  python3 pluck.py call shopify-extract --url https://plucklive.com/for/skincare
  python3 pluck.py call score-hook --hook "Stop scrolling if your skin is dull" --product "vitamin C serum"

Docs: https://plucklive.com/agents
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://plucklive.com"
USER_AGENT = "pluck-mcp-x402-starter/1.0 (+https://plucklive.com/agents)"

# ---------------------------------------------------------------------------
# Endpoint catalog (mirrors https://plucklive.com/agents, verified 2026-12-09)
# Each entry: method, path, price in USD, query/body params, one-line summary.
# ---------------------------------------------------------------------------
ENDPOINTS = {
    "url-markdown": {
        "method": "GET", "path": "/api/x402/url-markdown", "price": 0.002,
        "params": ["url"],
        "summary": "Clean Markdown, title, headings, price, links & JSON-LD from any URL",
    },
    "email-verify": {
        "method": "GET", "path": "/api/x402/email-verify", "price": 0.002,
        "params": ["email"],
        "summary": "RFC syntax, live DNS MX, disposable/role checks, provider",
    },
    "domain-intel": {
        "method": "GET", "path": "/api/x402/domain-intel", "price": 0.002,
        "params": ["domain"],
        "summary": "DNS A/MX/NS, SPF/DMARC, DNS provider, live HTTPS security headers",
    },
    "github-repo": {
        "method": "GET", "path": "/api/x402/github-repo", "price": 0.003,
        "params": ["repo"],
        "summary": "Public repo stars, forks, license, topics, latest release, README excerpt",
    },
    "reddit-thread": {
        "method": "GET", "path": "/api/x402/reddit-thread", "price": 0.004,
        "params": ["url"],
        "summary": "Public Reddit post + top 15 comments as clean JSON",
    },
    "store-tech-stack": {
        "method": "GET", "path": "/api/x402/store-tech-stack", "price": 0.003,
        "params": ["url"],
        "summary": "Shopify/Woo/Webflow detector: payment rails, TikTok/Meta pixels, apps",
    },
    "classify-intent": {
        "method": "POST", "path": "/api/x402/classify-intent", "price": 0.003,
        "params": ["comment"],
        "summary": "Classify a shopper comment/DM: ready_to_buy, price_objection, shipping, doubt, spam",
    },
    "seo-meta-audit": {
        "method": "GET", "path": "/api/x402/seo-meta-audit", "price": 0.005,
        "params": ["url"],
        "summary": "Technical SEO + AI/GEO readiness score (0-100), JSON-LD, robots/llms.txt audit",
    },
    "shopify-extract": {
        "method": "GET", "path": "/api/x402/shopify-extract", "price": 0.005,
        "params": ["url"],
        "summary": "Deterministic store extractor: price, currency, variants, stock, images, facts",
    },
    "tiktok-compliance": {
        "method": "GET", "path": "/api/x402/tiktok-compliance", "price": 0.005,
        "params": ["script"],
        "summary": "TikTok Shop / UGC policy screener (medical, before/after, income, dupe claims)",
    },
    "score-hook": {
        "method": "GET", "path": "/api/x402/score-hook", "price": 0.01,
        "params": ["hook", "product"],
        "summary": "0-3 TikTok retention score & verdict for a 3-second opening hook",
    },
    "tiktok-script": {
        "method": "GET", "path": "/api/x402/tiktok-script", "price": 0.02,
        "params": ["product", "audience"],
        "summary": "3 viral opening hooks + timed 30s shot-by-shot TikTok Shop script",
    },
    "objection-replies": {
        "method": "GET", "path": "/api/x402/objection-replies", "price": 0.02,
        "params": ["product", "objection"],
        "summary": "5 EN + FR buyer-objection replies for live hosts & comments, plus camera cue",
    },
    "score-hooks-batch": {
        "method": "POST", "path": "/api/x402/score-hooks-batch", "price": 0.02,
        "params": ["hooks"],
        "summary": "Score & rank up to 10 TikTok hooks in one call, returns sorted list + winner",
    },
    "competitor-audit": {
        "method": "GET", "path": "/api/x402/competitor-audit", "price": 0.03,
        "params": ["url"],
        "summary": "Store URL -> CRO score, missing trust signals, 5 checkout blockers, rewritten hooks",
    },
    "product-pack": {
        "method": "GET", "path": "/api/x402/product-pack", "price": 0.05,
        "params": ["url"],
        "summary": "Full grounded AI shopping-host spec sheet, spoken intro & buyer cue chips",
    },
}

FREE_SCORE_HOOK_URL = BASE_URL + "/api/tools/score-hook"  # free web-tool backend


# ---------------------------------------------------------------------------
# Minimal HTTP helper (stdlib only)
# ---------------------------------------------------------------------------
def http_request(method: str, url: str, body: dict | None = None,
                 headers: dict | None = None, timeout: int = 60):
    """Return (status, headers dict, parsed JSON or raw text)."""
    data = None
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    last_exc = None
    for attempt in range(3):  # bounded retry on transient connection drops
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                return resp.status, dict(resp.headers), _maybe_json(raw)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            return e.code, dict(e.headers or {}), _maybe_json(raw)
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            last_exc = e
            if attempt < 2:
                import time
                time.sleep(1.5 * (attempt + 1))
    raise SystemExit(f"error: request failed after retries: {last_exc}")


def _maybe_json(raw: str):
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return raw


def build_url(spec: dict, values: dict) -> tuple[str, dict | None]:
    """Build (url, json_body) for an endpoint from CLI-provided values."""
    missing = [p for p in spec["params"] if not values.get(p)]
    if missing:
        raise SystemExit(f"error: missing required param(s): {', '.join(missing)}")
    if spec["method"] == "GET":
        qs = urllib.parse.urlencode({p: values[p] for p in spec["params"]})
        return f"{BASE_URL}{spec['path']}?{qs}", None
    body = {}
    for p in spec["params"]:
        v = values[p]
        if p == "hooks":  # comma-separated CLI input -> JSON list
            v = [h.strip() for h in v.split(",") if h.strip()]
        body[p] = v
    return BASE_URL + spec["path"], body


def pretty(obj) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# x402 challenge handling
# ---------------------------------------------------------------------------
def decode_challenge(status: int, headers: dict, body) -> dict | None:
    """Extract the x402 v2 payment requirements from a 402 response."""
    if status != 402:
        return None
    if isinstance(body, dict) and "accepts" in body:
        return body
    header = headers.get("Payment-Required") or headers.get("PAYMENT-REQUIRED")
    if header:
        try:
            return json.loads(base64.b64decode(header).decode("utf-8"))
        except Exception:
            pass
    return body if isinstance(body, dict) else None


def summarize_challenge(ch: dict) -> str:
    lines = []
    res = ch.get("resource", {})
    if res:
        lines.append(f"resource : {res.get('method', '')} {res.get('url', '')}")
        if res.get("description"):
            lines.append(f"about    : {res['description']}")
    for acc in ch.get("accepts", []):
        amount = int(acc.get("amount", "0")) / 1_000_000  # USDC has 6 decimals
        lines.append(
            "accepts  : {scheme} on {network} — pay {amount} USDC "
            "(asset {asset}) to {payTo}".format(
                scheme=acc.get("scheme"), network=acc.get("network"),
                amount=amount, asset=acc.get("asset"), payTo=acc.get("payTo")))
    return "\n".join(lines)


def sign_x402_payment(challenge: dict, private_key: str) -> str:
    """Build a PAYMENT-SIGNATURE header value (x402 v2, scheme 'exact').

    Signs an EIP-3009 TransferWithAuthorization for USDC on Base.
    Requires the optional dependency `eth-account`.
    """
    try:
        from eth_account import Account
        from eth_account.messages import encode_typed_data
    except ImportError:
        raise SystemExit(
            "error: paid x402 calls via wallet need `pip install eth-account` "
            "(or set PLUCK_API_KEY instead).")

    import secrets
    import time

    accepts = challenge["accepts"][0]
    account = Account.from_key(private_key)
    now = int(time.time())
    authorization = {
        "from": account.address,
        "to": accepts["payTo"],
        "value": str(accepts["amount"]),
        "validAfter": str(now - 60),
        "validBefore": str(now + int(accepts.get("maxTimeoutSeconds", 300))),
        "nonce": "0x" + secrets.token_hex(32),
    }
    domain = {
        "name": accepts.get("extra", {}).get("name", "USD Coin"),
        "version": accepts.get("extra", {}).get("version", "2"),
        "chainId": int(accepts["network"].split(":")[-1]),
        "verifyingContract": accepts["asset"],
    }
    types = {
        "TransferWithAuthorization": [
            {"name": "from", "type": "address"},
            {"name": "to", "type": "address"},
            {"name": "value", "type": "uint256"},
            {"name": "validAfter", "type": "uint256"},
            {"name": "validBefore", "type": "uint256"},
            {"name": "nonce", "type": "bytes32"},
        ]
    }
    message = dict(authorization)
    message["value"] = int(message["value"])
    message["validAfter"] = int(message["validAfter"])
    message["validBefore"] = int(message["validBefore"])
    signable = encode_typed_data(domain, types, message)
    signed = account.sign_message(signable)
    payload = {
        "x402Version": 2,
        "scheme": accepts["scheme"],
        "network": accepts["network"],
        "payload": {"signature": signed.signature.hex(), "authorization": authorization},
    }
    return base64.b64encode(json.dumps(payload).encode()).decode()


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
def cmd_endpoints(_args) -> int:
    print(f"Pluck x402 endpoints — pay per call in USDC on Base (https://plucklive.com/agents)\n")
    for name, spec in ENDPOINTS.items():
        print(f"  {name:<18} ${spec['price']:<6} {spec['method']:<4} {spec['path']}")
        print(f"  {'':<18} {spec['summary']}")
    print(f"\nFree extras: POST /api/tools/score-hook (this script's `score-hook-free`) "
          f"and the MCP server at {BASE_URL}/api/mcp (16 tools).")
    return 0


def cmd_score_hook_free(args) -> int:
    """Free: score a hook with Pluck's public hook-scorer tool endpoint."""
    status, _h, body = http_request(
        "POST", FREE_SCORE_HOOK_URL,
        body={"hook": args.hook, "product": args.product})
    print(pretty(body) if not isinstance(body, str) else body)
    return 0 if status == 200 else 1


def _endpoint_or_exit(name: str) -> dict:
    if name not in ENDPOINTS:
        raise SystemExit(f"error: unknown endpoint '{name}'. "
                         f"Run `python3 pluck.py endpoints` for the catalog.")
    return ENDPOINTS[name]


def cmd_challenge(args) -> int:
    spec = _endpoint_or_exit(args.endpoint)
    url, body = build_url(spec, vars(args))
    status, headers, resp = http_request(spec["method"], url, body=body)
    ch = decode_challenge(status, headers, resp)
    if ch is None:
        print(f"HTTP {status} — no payment challenge (endpoint answered directly):")
        print(pretty(resp) if not isinstance(resp, str) else resp)
        return 0
    print(f"HTTP 402 Payment Required — decoded x402 v2 challenge:\n")
    print(summarize_challenge(ch))
    if args.raw:
        print("\nFull challenge JSON:")
        print(pretty(ch))
    return 0


def cmd_call(args) -> int:
    spec = _endpoint_or_exit(args.endpoint)
    url, body = build_url(spec, vars(args))
    headers = {}
    api_key = os.environ.get("PLUCK_API_KEY")
    if api_key:
        headers["x-pluck-key"] = api_key

    status, resp_headers, resp = http_request(spec["method"], url, body=body, headers=headers)
    if status != 402:
        print(pretty(resp) if not isinstance(resp, str) else resp)
        return 0 if status == 200 else 1

    # Payment required. Try the wallet path if a key is configured.
    challenge = decode_challenge(status, resp_headers, resp)
    private_key = os.environ.get("PLUCK_PRIVATE_KEY")
    if not private_key:
        print("HTTP 402 — this endpoint is pay-per-call via x402 v2.\n")
        print(summarize_challenge(challenge) if challenge else pretty(resp))
        print("\nTo unlock it, either:")
        print("  * set PLUCK_API_KEY=<your Pluck Pro key>   (sent as x-pluck-key), or")
        print("  * set PLUCK_PRIVATE_KEY=<funded Base wallet key> and `pip install eth-account`")
        print("See https://plucklive.com/agents for both options.")
        return 2

    print("HTTP 402 received — signing x402 payment and retrying...", file=sys.stderr)
    headers["PAYMENT-SIGNATURE"] = sign_x402_payment(challenge, private_key)
    status, _h, resp = http_request(spec["method"], url, body=body, headers=headers)
    print(pretty(resp) if not isinstance(resp, str) else resp)
    return 0 if status == 200 else 1


# ---------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pluck agent API client (x402 / MCP starter companion). "
                    "Docs: https://plucklive.com/agents")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("endpoints", help="List all 16 Pluck x402 endpoints with prices")

    p_free = sub.add_parser("score-hook-free",
                            help="FREE: score a TikTok hook via Pluck's public tool endpoint")
    p_free.add_argument("--hook", required=True)
    p_free.add_argument("--product", required=True)

    for cmd_name, help_text in (
        ("challenge", "Fetch an endpoint and decode its x402 payment challenge"),
        ("call", "Call an endpoint (unlocks via PLUCK_API_KEY or PLUCK_PRIVATE_KEY)"),
    ):
        p = sub.add_parser(cmd_name, help=help_text)
        p.add_argument("endpoint", choices=sorted(ENDPOINTS))
        # Union of all possible params; build_url() enforces the required ones.
        for param in ("url", "email", "domain", "repo", "hook", "product",
                      "audience", "objection", "script", "comment", "hooks"):
            p.add_argument(f"--{param}")
        if cmd_name == "challenge":
            p.add_argument("--raw", action="store_true", help="Also print the full challenge JSON")

    args = parser.parse_args()
    if args.command == "endpoints":
        return cmd_endpoints(args)
    if args.command == "score-hook-free":
        return cmd_score_hook_free(args)
    if args.command == "challenge":
        return cmd_challenge(args)
    if args.command == "call":
        return cmd_call(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
