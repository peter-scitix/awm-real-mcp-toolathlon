# AWM large-scale synthesis pilot — round 2 (scale + cross-app + accept-side soundness)

Builds on round 1 (5 apps). Model: `claude-opus-4-8` via scitix. Verifiers use the ported
decathlon disciplines (hardened `CODE_VERIFICATION_*` prompt + `verifier.py` schema-guard).

## Track 1 — Scale 5 → 20 apps (`outputs/scale_pilot20/`)
20 real-app scenarios (GitHub, Stripe, Jira, Google Calendar, Salesforce, Slack, Trello,
GitLab, Stack Overflow, QuickBooks, Square, Shopify, Coinbase, Robinhood, DoorDash, Uber,
Zoom, Calendly, Ticketmaster, Basecamp). Stages task→db→sample→verifier(CODE), ~4 min.

| metric | 5-app (r1) | 20-app (r2) |
|---|---|---|
| apps / tasks | 5 / 15 | 20 / 60 |
| sample rows inserted | 372 | 20/20 scenarios (≈0% err, 1 app 4.7%) |
| verifiers gen-valid | 13/15 (87%) | **57/60 (95%)** |
| schema-guard rejections | 0 | **0** (real-schema grounding held) |
| gen-robustness fails | 2 | 3 (2 truncated-syntax, 1 empty) |
| no-op false-positives (`complete`) | 0/13 | **0/57** |

Combined this session: **25 apps, 75 tasks, 70 gen-valid verifiers, 0 no-op false-positives.**
Gen-fail mode is stable (~5-13%): token-truncated or empty generations — AWM's normal retry tail,
independent of the disciplines.

## Track 2 — Cross-app tasks (Toolathlon multi-app signature) (`outputs/scale_pilot/crossapp/`)
`scripts/awm_crossapp_gen.py` generates a task spanning ≥2 AWM apps + a verifier that opens
BOTH databases (`conn(dir,'appA')`, `conn(dir,'appB')`).

| pair | task | verifier |
|---|---|---|
| github → jira | sync open `api-core` GitHub issues into Jira PLATFORM project | gen-valid, no-op rejected, opens both DBs ✓ |
| stripe ↔ salesforce | reconcile Stripe billing-risk into Salesforce (email-domain matching) | gen-valid, no-op rejected, opens both DBs ✓ |

## Track 3 — Behavioral ACCEPT-side soundness (DB-level reference-solve)
Each: build a genuinely-correct final DB, run the verifier, expect `complete` (complements the
0-false-positive reject-side).

| app | result | verdict |
|---|---|---|
| Stripe | complete (1st try) | **SOUND-ACCEPT** — pay 2 open invoices, tag 2 reviewed, 3 untouched, no collateral |
| Salesforce | complete (1st try) | **SOUND-ACCEPT** — opps updated to exact stages/probs, out-of-scope opps untouched |
| GitHub | complete (1st try) | **SOUND-ACCEPT** — close stale issues+label+comment, close PR, delete branch, request reviewer, summary issue |
| Jira | others | **VERIFIER-BUG (over-strict)** — final "highest-estimate remaining issue" check omits `status!='Done'`; a Done 8-pt issue (locked in-sprint) always beats the 6-pt target → verifier unsatisfiable by any correct solution |

**Accept-side: 3/4 sound, 1/4 over-strict.**

## Honest takeaways
- The disciplines strongly suppress FALSE POSITIVES (0/70 no-op accepted) — the RL-critical property.
- But strictness can OVER-constrain: 1/4 sampled verifiers was unsatisfiable (jira Done-filter bug).
  Root cause: gen-time validation currently gates only the **reject** side (no-op→others), not the
  **accept** side. **Next improvement:** add a reference-solution accept-gate to gen-time — generate
  one correct final state and require the verifier to return `complete`, else regenerate (the exact
  loop this Track-3 check runs manually). This closes the over-strict tail.
- Apps remain synthetic (simplified GitHub/Stripe/...), not real branded products — the one gap vs
  Toolathlon that needs real accounts/keys.
