# Sample outputs — captured live from plucklive.com

Every file in this folder is **real output captured on 2026-12-09** by running
the scripts in this repo against the live Pluck API — nothing is hand-written
or mocked.

| File | Produced by | What it shows |
| --- | --- | --- |
| `sample-output-score-hook.json` | `python3 pluck.py score-hook-free --hook "POV: your skincare routine is missing THIS one step" --product "vitamin C serum"` | Free hook-scorer result: score 1.61 / "strong", engine `gemini-decision-1` |
| `sample-output-mcp-tools-list.json` | `python3 mcp_smoke_test.py --json` | Full JSON-RPC `tools/list` response from `https://plucklive.com/api/mcp` — all 16 tools with schemas |
| `sample-output-x402-challenge.json` | `python3 pluck.py challenge url-markdown --url https://plucklive.com --raw` | The x402 v2 payment challenge (HTTP 402) for `url-markdown`: $0.002 USDC on Base (`eip155:8453`) |

Re-run any of the commands above to reproduce them against the live service.
