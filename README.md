# Pluck MCP + x402 Starter Kit

A clean, runnable starter for building AI agents on **[Pluck](https://plucklive.com)** — ecommerce & TikTok Shop APIs that agents pay for per call in USDC on Base via the **x402 v2** protocol, plus a hosted **MCP server** with 16 tools. No API keys or subscriptions required to start.

**Start here:** [plucklive.com](https://plucklive.com) · **Agent docs:** [plucklive.com/agents](https://plucklive.com/agents)

This repo gives you both integration paths from the Pluck agent hub:

1. **MCP starter kit** — connect Claude Code / Cursor / Claude Desktop to Pluck's hosted MCP server in one line.
2. **Python agent script** (`pluck.py`) — a zero-dependency CLI that calls Pluck's live APIs, decodes x402 payment challenges, and can pay per call with a wallet or a Pluck Pro key.

---

## Quickstart A — MCP (60 seconds)

In [Claude Code](https://claude.com/product/claude-code), run:

```bash
claude mcp add --transport http pluck https://plucklive.com/api/mcp
```

That's it — 16 Pluck tools (Shopify extraction, SEO/GEO audit, TikTok hook scoring, buyer-intent classification, and more) appear in your agent. This repo also ships ready-made configs:

| Client        | File in this repo     | Notes                                   |
| ------------- | --------------------- | --------------------------------------- |
| Claude Code   | `.mcp.json`           | Project-scoped MCP config               |
| Cursor        | `.cursor/mcp.json`    | Same hosted server, Cursor format       |
| Claude Desktop / Codex | —            | Paste the JSON block below into your client's MCP config |

```json
{
  "mcpServers": {
    "pluck": {
      "url": "https://plucklive.com/api/mcp"
    }
  }
}
```

Verify the connection with the included smoke test (Python 3.10+, no installs):

```bash
python3 mcp_smoke_test.py
```

```
Connected to pluck-mcp v1.2.0 at https://plucklive.com/api/mcp
16 tools available:

  extract_url_markdown       Extract clean Markdown, title, headings, price, links, and JSON-LD types from any public URL.
  extract_shopify_product    Extract deterministic structured title, price, currency, variants, stock, images, and facts
  score_tiktok_hook          Score a 3-second TikTok Shop opening hook (0-3 retention scale + verdict) via Google Jev.
  ... (13 more)
```

Pluck's official MCP Registry entry is **`com.plucklive/pluck`**.

## Quickstart B — Python script (zero dependencies)

`pluck.py` uses only the Python standard library. Three things work out of the box:

```bash
# 1. Browse the full endpoint catalog with prices
python3 pluck.py endpoints

# 2. Score a TikTok hook for FREE (Pluck's public hook-scorer tool endpoint)
python3 pluck.py score-hook-free \
  --hook "POV: your skincare routine is missing THIS one step" \
  --product "vitamin C serum"

# 3. Inspect what a paid endpoint costs — decodes its x402 v2 challenge
python3 pluck.py challenge url-markdown --url https://plucklive.com
```

Real output of command 2, captured live from [plucklive.com](https://plucklive.com) (full captures in [`examples/`](examples/)):

```json
{
  "score": 1.61,
  "verdict": "strong",
  "probabilities": { "0": 0.0968, "1": 0.3461, "2": 0.4108, "3": 0.1463 },
  "engine": "gemini-decision-1",
  "latencyMs": 247
}
```

Real output of command 3:

```
HTTP 402 Payment Required — decoded x402 v2 challenge:

resource : GET https://plucklive.com/api/x402/url-markdown?url=https%3A%2F%2Fplucklive.com
about    : Deterministic zero-LLM clean Markdown, headings, price, links & JSON-LD extractor from any public URL ($0.002 Base USDC)
accepts  : exact on eip155:8453 — pay 0.002 USDC (asset 0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913) to 0xF6e3166Bf52751813215A0e2BF2f96B6f7DdC228
```

## Calling the paid endpoints

Every `/api/x402/*` endpoint answers `402 Payment Required` with an x402 v2 challenge (scheme `exact`, network `eip155:8453`, USDC). `pluck.py call` handles the unlock for you — pick either path:

```bash
# Path 1 — Pluck Pro key (simplest; get one at https://plucklive.com/agents)
export PLUCK_API_KEY=<your Pluck Pro key>
python3 pluck.py call shopify-extract --url https://plucklive.com/for/skincare

# Path 2 — pay per call from your own Base wallet (USDC on Base)
pip install eth-account            # optional dependency, only for this path
export PLUCK_PRIVATE_KEY=<key of a Base wallet holding a little USDC>
python3 pluck.py call score-hook --hook "Stop scrolling if your skin is dull" --product "vitamin C serum"
```

With Path 2 the script signs an EIP-3009 `TransferWithAuthorization` and retries with a `PAYMENT-SIGNATURE` header — the standard x402 v2 flow, implemented in ~80 lines you can audit in `pluck.py`.

## Endpoint catalog

| Endpoint | Price (USDC) | What it returns |
| --- | ---: | --- |
| `url-markdown` | $0.002 | Clean Markdown, title, headings, price, links & JSON-LD from any URL |
| `email-verify` | $0.002 | RFC syntax, live DNS MX, disposable/role checks, provider |
| `domain-intel` | $0.002 | DNS A/MX/NS, SPF/DMARC, DNS provider, HTTPS security headers |
| `github-repo` | $0.003 | Repo stars, forks, license, topics, latest release, README excerpt |
| `store-tech-stack` | $0.003 | Platform detector: payment rails, TikTok/Meta pixels, apps |
| `classify-intent` | $0.003 | Shopper comment/DM intent: ready_to_buy, price_objection, shipping, doubt, spam |
| `reddit-thread` | $0.004 | Reddit post + top 15 comments as clean JSON |
| `seo-meta-audit` | $0.005 | Technical SEO + AI/GEO readiness score (0–100), JSON-LD, robots/llms.txt |
| `shopify-extract` | $0.005 | Price, currency, variants, stock, images & facts from any store URL |
| `tiktok-compliance` | $0.005 | TikTok Shop / UGC policy screener (medical, before/after, income, dupe claims) |
| `score-hook` | $0.01 | 0–3 TikTok retention score & verdict for a 3-second hook |
| `tiktok-script` | $0.02 | 3 viral hooks + timed 30s shot-by-shot TikTok Shop script |
| `objection-replies` | $0.02 | 5 EN + FR buyer-objection replies + camera cue |
| `score-hooks-batch` | $0.02 | Score & rank up to 10 hooks in one call |
| `competitor-audit` | $0.03 | CRO score, missing trust signals, 5 checkout blockers, rewritten hooks |
| `product-pack` | $0.05 | Full AI shopping-host spec sheet, spoken intro & buyer cue chips |

Discovery manifests: [`/.well-known/x402.json`](https://plucklive.com/.well-known/x402.json) · [`/.well-known/mcp.json`](https://plucklive.com/.well-known/mcp.json) · [`/openapi.json`](https://plucklive.com/openapi.json) · [Agent docs](https://plucklive.com/agents)

## Repo layout

```
.
├── README.md               <- you are here
├── LICENSE                 <- MIT
├── .mcp.json               <- Claude Code MCP config (hosted Pluck server)
├── .cursor/mcp.json        <- Cursor MCP config
├── pluck.py                <- zero-dependency Python CLI for the live APIs
├── mcp_smoke_test.py       <- initialize + tools/list against the MCP server
└── examples/
    ├── sample-output-score-hook.json       <- real live output (free tool)
    ├── sample-output-mcp-tools-list.json   <- real live output (MCP tools/list)
    └── sample-output-x402-challenge.json   <- real live output (x402 challenge)
```

## Notes

- The free `score-hook-free` command uses Pluck's public web-tool endpoint (`POST /api/tools/score-hook`) — the same engine as the paid `score-hook`, handy for trying the workflow before spending anything.
- Paid calls settle in USDC on Base mainnet (`eip155:8453`); Pluck also advertises Tempo MPP in the `WWW-Authenticate` header of each 402 response.
- Prices above were verified live against [plucklive.com/agents](https://plucklive.com/agents) on 2026-12-09.

> Built as an open-source example for a Pluck Taskmarket bounty.

## License

MIT — see [LICENSE](LICENSE).
