#!/usr/bin/env python3
"""
mcp_smoke_test.py — smoke-test Pluck's hosted MCP server in ~1 second.

Connects to https://plucklive.com/api/mcp (Streamable HTTP transport),
runs `initialize`, then `tools/list`, and prints the live tool catalog.
No API key, wallet, or third-party package is needed for the handshake
and catalog listing; individual tool calls are pay-per-call via x402
(or an `x-pluck-key` header) — pass --call with PLUCK_API_KEY set to try one.

Usage
-----
  python3 mcp_smoke_test.py
  python3 mcp_smoke_test.py --json > examples/sample-output-mcp-tools-list.json
  PLUCK_API_KEY=<key> python3 mcp_smoke_test.py --call score_tiktok_hook \
      --args '{"hook": "Stop scrolling if your skin is dull", "product": "vitamin C serum"}'

Prefer the one-line install instead? In Claude Code:

  claude mcp add --transport http pluck https://plucklive.com/api/mcp

Official MCP Registry entry: com.plucklive/pluck
Docs: https://plucklive.com/agents
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

MCP_URL = "https://plucklive.com/api/mcp"
USER_AGENT = "pluck-mcp-x402-starter/1.0 (+https://plucklive.com/agents)"


def rpc(method: str, params: dict, req_id: int, extra_headers: dict | None = None):
    payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "User-Agent": USER_AGENT,
    }
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(MCP_URL, data=json.dumps(payload).encode(),
                                 headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return resp.status, _parse_mcp_body(raw)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        return e.code, _parse_mcp_body(raw)


def _parse_mcp_body(raw: str):
    """MCP Streamable HTTP may answer with plain JSON or an SSE stream."""
    raw = raw.strip()
    if raw.startswith("{"):
        return json.loads(raw)
    for line in raw.splitlines():
        if line.startswith("data:"):
            try:
                return json.loads(line[5:].strip())
            except ValueError:
                continue
    return {"raw": raw}


def main() -> int:
    ap = argparse.ArgumentParser(description="Smoke-test the Pluck MCP server.")
    ap.add_argument("--json", action="store_true",
                    help="Print the raw tools/list JSON-RPC response only")
    ap.add_argument("--call", metavar="TOOL",
                    help="Also call one tool, e.g. score_tiktok_hook (needs PLUCK_API_KEY)")
    ap.add_argument("--args", default="{}", help="JSON arguments for --call")
    args = ap.parse_args()

    status, init = rpc("initialize", {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "pluck-mcp-starter-smoke-test", "version": "1.0.0"},
    }, req_id=1)
    if status != 200 or "result" not in init:
        print(f"initialize failed (HTTP {status}): {json.dumps(init)[:400]}", file=sys.stderr)
        return 1
    server = init["result"].get("serverInfo", {})

    status, listing = rpc("tools/list", {}, req_id=2)
    if status != 200 or "result" not in listing:
        print(f"tools/list failed (HTTP {status}): {json.dumps(listing)[:400]}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(listing, indent=2))
        return 0

    tools = listing["result"].get("tools", [])
    print(f"Connected to {server.get('name')} v{server.get('version')} at {MCP_URL}")
    print(f"{len(tools)} tools available:\n")
    for tool in tools:
        desc = (tool.get("description") or "").split("\n")[0]
        print(f"  {tool['name']:<26} {desc[:95]}")

    if args.call:
        headers = {}
        key = os.environ.get("PLUCK_API_KEY")
        if key:
            headers["x-pluck-key"] = key
        status, result = rpc("tools/call",
                             {"name": args.call, "arguments": json.loads(args.args)},
                             req_id=3, extra_headers=headers)
        print(f"\ntools/call {args.call} -> HTTP {status}")
        print(json.dumps(result, indent=2)[:2000])
        if status == 402:
            print("\nThis tool is pay-per-call. Set PLUCK_API_KEY or pay via x402 "
                  "(see pluck.py).", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
