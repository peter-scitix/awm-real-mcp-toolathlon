# Real-MCP, Toolathlon-quality agentic data synthesis (AWM-based)

Tooling + datasets for generating **long-horizon, execution-verified agent tasks** grounded on
**real applications** — with verifiers that are *soundness-gated at generation time*.

Builds on **AWM / Agent World Model** (Snowflake, arXiv:2602.10090) and is inspired by
**The Tool Decathlon / Toolathlon** (arXiv:2510.25726). Synthesized with `claude-opus-4-8`.

## What's here

### 1. `decathlon/` — real-MCP decathlon (6/6 domains sound)
6 operator domains, 13 long-horizon tasks grounded on **real self-hostable, no-key MCP servers**
(filesystem / git / sqlite / memory / time; 58 tools). Verifiers hardened over 4 rounds:
structured (not substring) / real-schema-only / exact-rows / **no collateral damage** /
**committed-blob** / branch-isolation / **memory exact-set** + a gen-time schema-guard. See
`decathlon/README.md` + `manifest.json`.

### 2. `awm-changes/` — verifier hardening ported into AWM itself
Two changed files (`prompts.py`, `core/verifier.py`) + a `.patch`, applied to Snowflake AWM's
code-mode verifier generation:
- **Anti-gaming disciplines** in the verifier prompt (structured / real-schema / exact-rows / anti-collateral / error-discipline).
- **Schema-guard** (`_SchemaErr`): a verifier querying an invented column is rejected at gen time instead of silently mis-verifying.
- **Two-sided accept-gate** (`validate_two_sided`): a verifier ships only if the no-op state → `others` **and** the model's own reference solution → `complete`. Catches both too-loose and over-strict/unsatisfiable verifiers.

### 3. `realapp/` — REAL-app dataset (5 real apps, 4 domains, 25/26 two-sided-gated)
Batch-generated on **actual self-hosted apps** (not synthetic reimplementations):
| app | domain | tasks | two-sided pass |
|---|---|---|---|
| Gitea 1.22.6 (×2 instances) | git forge | 10 | 10/10 |
| Shiori 1.8.0 | bookmarks | 5 | 4/5 |
| Memos 0.29.1 | notes | 5 | 5/5 |
| Gotify 2.9.1 | notifications | 5 | 5/5 |
| Gitea × Gitea (cross-app) | git forge | 1 | 1/1 |

Verifiers read each app's **real SQLite database**; includes `real_gitea/` (a live-app capstone that
solves via the real Gitea API) and `real_cross/` (cross-real-app). DBs shipped here are
credential-scrubbed. See `realapp/realapp_dataset/README.md`.

### 4. Pipeline + scripts (`scripts/`, `realapp/`)
`realapp_pipeline.sh` — one-click: self-host → snapshot → batch single-app + cross-app → manifest.
`awm_realapp_gen.py`, `awm_crossapp_gen.py`, `mcpenv_gen.py`, `awm_scale_pilot.py`, etc.
Adding a real app = one config line; the generators run unchanged per app (SQLite snapshots use the
backup API so WAL-mode apps like Shiori/Memos are captured self-contained).

## Quality achieved (= Tool-Decathlon grade, on real apps)
Real apps · real-DB execution verification · **two-sided soundness** (reject no-op + accept a correct
reference) · long-horizon · cross-app · batch/one-click. At synthetic scale the pipeline generated
**up to 50 apps / 147 tasks with 0 no-op false-positives** and auto-caught 20+ over-strict verifiers
(see `docs/PILOT_RESULTS_*`).

## Honest scope
- Real breadth here = 4 real apps / 3 domains; full Toolathlon 32-app breadth = self-host more OSS
  apps the same way (each = one config line).
- Real **branded SaaS** (Notion / BigQuery / …) needs accounts/keys (or test-mode, e.g. Stripe test).
- The AWM-generated apps in the scale pilot are synthetic-but-runnable MCP servers (for unbounded scale);
  the `realapp/` data is on genuinely real apps.
- Verifier `reference_solution` writes to a DB copy purely to gate soundness; a real agent solves via
  the app's real MCP/API.

## Attribution
- AWM / Agent World Model — Snowflake, arXiv:2602.10090 (`awm-changes/` patches its verifier gen).
- The Tool Decathlon (Toolathlon) — arXiv:2510.25726 (methodology inspiration).
- Real apps: Gitea, Shiori, Memos (their respective licenses).
