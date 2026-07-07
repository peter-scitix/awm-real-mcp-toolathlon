# Real-MCP Decathlon — Toolathlon-style long-horizon agent tasks on real MCP servers

Six operator domains, 13 long-horizon tasks, each grounded on **real self-hostable, no-key
MCP servers** and paired with a **deterministic execution verifier** (`complete`/`others`,
RL-ready). This is the "real-MCP" counterpart to AWM's fully-synthetic apps: instead of
inventing an app, tasks are written against the *actual* tools of off-the-shelf MCP servers
over a real workspace state (a git repo + a SQLite DB + CSV/markdown fixtures).

See [`manifest.json`](manifest.json) for the machine-readable index.

## Real MCP servers (probed: 58 tools, all no-key via npx/uvx)

| server | tools | used for |
|---|---|---|
| filesystem | 14 | read/write/edit/search files, directory tree |
| git | 12 | status/diff/add/commit/log/show/branch/checkout |
| sqlite | 6 | read_query/write_query/create_table/list_tables/describe_table |
| memory | 9 | create_entities/relations, add/delete observations, read_graph |
| time | 2 | get_current_time / convert_time |
| fetch, everything, sequentialthinking | 1+13+1 | (available; not central to these 6 domains) |

## Domains (all 6 verified SOUND)

| domain | workspace | tasks | servers | verified steps | theme |
|---|---|---|---|---|---|
| ops | `ws_ops/` | 3 | filesystem·git·sqlite·memory | ~18 | inventory CSV↔DB drift + restock/ticket pipeline + TODO/FIXME sweep |
| dev | `ws_devrepo/` | 2 | filesystem·git·sqlite·memory | ~16 | code-scan table vs real source markers; security-issue triage |
| sched | `ws_sched/` | 2 | time·sqlite·filesystem·git·memory | 17 | double-booking audit + room-roster reconciliation (hidden branch) |
| etl | `ws_etl/` | 2 | filesystem·sqlite | 497 | ETL load + orphan/dedupe; price-drift raw-catalog vs supplier-feed |
| wiki | `ws_wiki/` | 2 | filesystem·git | 13 | docs link-hygiene + verified snapshot commit (committed-blob checked) |
| incident | `ws_incident/` | 2 | filesystem·git·sqlite·memory | ~18 | incident tracker logs↔DB↔manifest; severity-escalation + branch report |

## What "sound" means here (verifier disciplines)

Each verifier was hardened across 4 adversarial rounds to reject gameable solutions:

- **Structured, not substring** — parse rows/markdown/CSV and assert exact values, never a bare substring.
- **Real schema only** — query only columns that exist; a gen-time `_SchemaErr` guard rejects invented-column verifiers.
- **Exact rows, all affected** — every mandated row must exist with exact values; no subset spot-checks.
- **No collateral damage** — the changed set must be *exactly* the mandated set; extra rows/tickets/changelog/memory entries → `others`.
- **Committed blob, not working tree** — file content is read from the commit (`git show <hash>:<path>`); committing garbage while leaving correct content uncommitted fails.
- **Branch isolation** — branch-scoped work must land on that branch, base branch untouched.
- **Memory exact-set** — `memory.json` knowledge-graph validated by set-equality (extras rejected), not `issubset`.
- **Error discipline** — no blanket `try/except: others` that masks a genuinely-correct final state.

Verification method: reference-solve reaches `complete` **and** the no-op/unsolved state reaches
`others`; an adversarial "commit garbage" variant is rejected.

## Reproduce

Generation (per domain) uses `scripts/mcpenv_gen.py` against scitix `claude-opus-4-8`:

```bash
cd awm && source .venv-awm/bin/activate
export AWM_SYN_LLM_PROVIDER=openai OPENAI_BASE_URL=https://api.scitix.ai/model-api/v1 \
  OPENAI_API_KEY=$(cat /volume/exploration/.secrets/scitix-api-key) \
  AWM_SYN_OVERRIDE_MODEL=claude-opus-4-8 ANTHROPIC_MAX_TOKENS=32000
python3 -u ../scripts/mcpenv_gen.py --workspace ../data/mcp-env/ws_ops \
  --servers "filesystem,git,sqlite,memory" --tools_json /tmp/mcp_real_tools_more.json \
  --out_tasks ../data/mcp-env/ops_tasks.jsonl --out_verifier ../data/mcp-env/ops_verifier.jsonl --num_tasks 3
```

Regen helpers live in `scripts/regen_*.sh`. Cross-app (multi-server, Toolathlon signature)
tasks: `scripts/crossapp_*`.

## Relationship to AWM & scaling

This decathlon is quality-first but bounded by the ~8 no-key MCP servers. For **Toolathlon-scale
breadth** (hundreds/thousands of apps), the AWM pipeline is the scale engine — its generated
FastAPI-as-MCP servers are real, bootable MCP servers, and the decathlon's verifier disciplines
have been ported back into AWM's code-verifier (`awm/awm/prompts.py` `CODE_VERIFICATION_*` +
`awm/awm/core/verifier.py` schema-guard). Pilot: `scripts/awm_scale_pilot.py`.

The one gap vs. Toolathlon: its 32 apps are **real branded products** (Notion / Kubernetes /
BigQuery) requiring accounts/keys — that realism cannot be synthesized; everything else
(long-horizon, cross-app, execution-verified, real MCP tools) is reproduced here.
