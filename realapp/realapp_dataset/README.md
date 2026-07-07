# Real-app Toolathlon-quality dataset (batch-generated, two-sided-gated)

Produced by the one-click pipeline `scripts/realapp_pipeline.sh` over REAL self-hosted apps.

## Contents (26 tasks, 25/26 pass the two-sided gate) — 5 real apps, 4 domains
| set | app(s) | domain | tasks | gate_passed |
|---|---|---|---|---|
| single | gitea (real Gitea 1.22.6, :3999) | git forge | 5 | 5/5 |
| single | tracker (real Gitea 1.22.6, :4001) | git forge | 5 | 5/5 |
| single | shiori (real Shiori 1.8.0) | bookmarks | 5 | 4/5 |
| single | memos (real Memos 0.29.1) | notes | 5 | 5/5 |
| single | gotify (real Gotify 2.9.1) | notifications | 5 | 5/5 |
| cross | gitea × tracker (mirror security issues by title) | git forge | 1 | 1/1 |

The 1 shiori miss = the gate correctly rejecting an over-strict verifier it couldn't fix in-budget
(not shipped). Shiori & Memos are WAL-mode; snapshots use SQLite's backup API to stay
self-contained (a plain file copy misses WAL data → "no such table"). This generalizes the pipeline
across 3 distinct real-app domains, not just Gitea.

- `*_tasks.jsonl` — long-horizon operator tasks grounded on the real app schema+state.
- `*_verifier.jsonl` — per task: `code` (verifier reading the real app DB), `reference_solution`,
  `gate_passed`, `soundness_gate`. Every shipped verifier **rejects the no-op AND accepts a correct
  reference solution** (two-sided gate).
- `dbs/gitea.db`, `dbs/tracker.db` — trimmed real snapshots (8 relevant tables) the tasks/verifiers
  are grounded on. (Full apps have 111 tables; trimming keeps token budgets sane.)

## Quality = Tool-Decathlon grade, on REAL apps
- **Real apps**: actual Gitea 1.22.6 software (real API, real DB), not synthetic reimplementations.
- **Execution-verified**: verifiers query the app's REAL sqlite schema (issue/label/issue_label/
  comment/issue_assignees/milestone).
- **Two-sided sound**: no-op → `others`, correct reference → `complete` (gated at generation time).
- **Long-horizon + cross-app**: multi-step triage/consolidation/audit; cross-real-app issue mirroring.

## Reproduce / extend
Stand up the real apps (single Go binaries, SQLite, no Docker), then:
```
OUT=outputs/realapp_dataset NUM=5 bash scripts/realapp_pipeline.sh
```
Add a real app = one line in the `APPS=(...)` list (name|live_db|tables); add a pair to `PAIRS`.
The generators (`awm_realapp_gen.py`, `awm_crossapp_gen.py`) run unchanged per app.

## Scope / honesty
Two real forges here = the demonstration matrix; full 32-app Toolathlon breadth = stand up more
real OSS apps (Postgres/Planka/Medusa/MediaWiki/Radicale/…) the same way. Real BRANDED SaaS
(Notion/BigQuery) needs accounts/keys (or test-mode). Verifier `reference_solution` writes to a DB
copy purely to gate soundness; a real agent solves via the real app's MCP/API.
