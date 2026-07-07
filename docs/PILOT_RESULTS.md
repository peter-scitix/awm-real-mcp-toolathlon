# AWM large-scale synthesis pilot — results

**Goal:** show AWM's own pipeline doing Toolathlon-flavored large-scale synthesis, with the
real-MCP decathlon's verifier disciplines ported in.

**Run:** `scripts/awm_scale_pilot.py` over 5 real-app scenarios (subset of AWM's 100 seeds):
GitHub, Stripe, Jira, Google Calendar, Salesforce. Stages: task → db → sample → verifier(CODE).
Model: `claude-opus-4-8` via scitix. Scenario-gen skipped (no embedding model on scitix).

## What AWM produced (one batch, ~5 min)
- **5 apps**, **15 long-horizon tasks** (3 each) — reconciliation / triage / migration workflows
  ("for each X where <cond> do Y"), the Toolathlon task shape.
- **5 SQLite schemas** + **372 sample rows** inserted (5/5 scenarios, 0.85% insert-error tail).
- **15 code-verifiers** generated with the HARDENED prompt (structured / real-schema / exact-rows
  / anti-collateral / error-discipline) and the gen-time schema-guard armed.

## Verifier quality (gen-time)
| metric | result |
|---|---|
| verifiers gen-valid (execute + valid verdict) | **13 / 15** |
| schema-guard rejections (invented columns) | **0** (real-schema grounding held) |
| generation-robustness fails | 2 (github[2] empty response; jira[2] truncated syntax) |
| **no-op behavior: correctly reject `others`** | **13 / 13** |
| **false-positive on no-op (`complete`)** | **0 / 13** |

The 2 fails are AWM's normal retry-tail (empty / token-truncated generation), not discipline
failures. `schema_rejected=0` means the DB-dump grounding stopped the model inventing columns;
`0/13` no-op false-positives means no hardened verifier accepts "agent did nothing".

## Scope / honesty
- "Sound" here = **gen-time validity + no-op rejection**. Full behavioral soundness
  (reference-solve → `complete`) needs an agent driving the generated FastAPI-as-MCP server;
  the 10 existing runnable servers under `outputs/servers/` prove the env stage boots.
- Apps are **synthetic** (simplified GitHub/Stripe/... ), not the real branded products —
  that gap (real Notion/K8s/BigQuery) requires accounts/keys and cannot be synthesized.
- Extrapolation: this batch = 5 apps in ~5 min; AWM's design target is 1000 (its released set).
