# Batch-generated REAL-app, Toolathlon-quality data (real Gitea)

Answers "can we now batch-generate real Tool-Decathlon-quality data?" — **yes**, demonstrated.

## How
`scripts/awm_realapp_gen.py`: snapshot a REAL self-hosted app's live sqlite db (Gitea's
`gitea.db`, 2 repos / 14 issues / 12 labels / 5 milestones), generate N long-horizon tasks
grounded on the REAL schema+state, and for each generate a hardened verifier + reference
solution in SEPARATE calls (co-emitting both overruns tokens for complex real schemas), gated
by `validate_two_sided` (reject no-op → others AND accept reference → complete, reference applied
to a copy of the real db). Reuses AWM's shipped hardened prompt + gate unchanged.

## Result (real Gitea, one batch)
- **5/5 tasks pass the full TWO-SIDED gate** (v2 with separate reference-call; v1 combined-call
  got 2/5 due to verifier+reference truncation — same co-emission issue as cross-app, same fix).
- Each verifier reads Gitea's REAL tables (issue, label, issue_label, comment, issue_assignees,
  milestone) with real repo_ids/label_ids/milestone_ids from the seeded state.
- Tasks are genuinely long-horizon + real: TRIAGE SWEEP, STALE CLEANUP across both repos, LABEL
  CONSOLIDATION, MILESTONE REBALANCE, OWNERSHIP & CLOSURE AUDIT.

Artifacts: `tasks.jsonl`, `verifier.jsonl` (each verifier carries `code`, `reference_solution`,
`gate_passed`).

## What this proves vs. what full 32-app Toolathlon scale still needs
Achieved now: **real app + real-DB execution verification + two-sided soundness + long-horizon**,
batched automatically. This is Tool-Decathlon-quality data on a real app.

Still needed for full Toolathlon-scale REAL breadth:
- **More real apps stood up** (Toolathlon = 32). Have: git/sqlite/filesystem/memory (real MCP) +
  Gitea. Each additional real app = self-host its OSS (Postgres, Planka, Medusa, MediaWiki,
  Radicale, …) once, then this batch generator runs unchanged against its db.
- **Cross-REAL-app tasks** need ≥2 real apps up simultaneously (the cross-app generator already
  handles multi-db; point it at two real app dbs).
- **Real BRANDED SaaS** (Notion/BigQuery/…) needs accounts/keys (or test-mode, e.g. Stripe test).
