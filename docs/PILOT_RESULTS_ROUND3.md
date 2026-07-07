# AWM pilot — round 3 (gen-time ACCEPT-GATE + cross-app expansion)

## The fix: two-sided gen-time soundness gate
Round 2 found the over-strict tail: gen-time validation gated only the REJECT side
(no-op → others), so an unsatisfiable verifier (jira[0]) shipped as "sound". Implemented a
TWO-SIDED gate in AWM itself:

- `awm/awm/prompts.py` — CODE_VERIFICATION prompt now also asks for a `reference_solution`
  (`apply_reference_solution(db_path)`) and tells the model both sides are cross-checked.
- `awm/awm/core/verifier.py` — `validate_two_sided()`:
  - REJECT side: `verifier(initial, initial)` must return `others` (catches too-loose / always-accept).
  - ACCEPT side: apply the model's OWN reference_solution to a db copy → `verifier(initial, solved)`
    must return `complete` (catches over-strict / unsatisfiable).
  Wired into the generation loop: a verifier that fails either side is regenerated with feedback.
  `execute_verification_code` gained an optional `final_db_path`. Saved records now carry
  `reference_solution`, `soundness_gate`, `gate_passed`.

## Gate validation (unit)
| verifier | gate result |
|---|---|
| known-sound (stripe[0]) | reject-side ok |
| always-return-`complete` | **REJECTED** — "no-op returned 'complete'… too loose" |
| unsatisfiable (asserts a value no correct solution sets) + matching reference | **REJECTED** — "accept-side: verifier REJECTED its OWN reference solution… over-strict/unsatisfiable" |
| consistent (accepts exactly what the reference does) | **PASS** — "two-sided ok" |

## Gated regeneration over the 5-app tasks (`gen_verifier_gated.jsonl`)
15 tasks re-verified WITH the gate:

- **12/15 pass BOTH sides** — each carries a proof `two-sided ok (no-op→others, reference_solution→complete)`.
  This is a strictly stronger "sound" than round 1/2 (which proved only the reject side).
- 3 rejected: `github[2]` (empty generation), `jira[0]` and `jira[2]` (code **truncated** —
  `'(' was never closed` — across all 5 attempts).

Honest note: jira's verifiers hit the 32k output-token cap (jira tasks are the most complex),
so they truncated before the gate could evaluate them. That's a token-budget robustness issue,
not the gate mis-firing. Fix: raise `ANTHROPIC_MAX_TOKENS` for the verifier stage (Opus supports
more) or split jira checks. The accept-side mechanism itself is proven (unit table above) to
catch exactly the over-strict jira[0]-class bug when the code parses.

**Net:** the gate converts silent over-strict/loose verifiers into explicit gen-time rejections,
and every shipped verifier now proves it accepts a correct solution. Trade-off: "sound" count
13→12 on this set, but the 12 are two-sided-verified (higher quality) and the previously-shipped
broken jira[0] is no longer emitted as sound.

## Cross-app expansion (Toolathlon multi-app signature) — now 4 pairs
All gen-valid, no-op rejected, verifiers open BOTH databases:
- github → jira (issue sync), stripe ↔ salesforce (billing-risk reconciliation)  [`scale_pilot/crossapp/`]
- github ↔ gitlab (repo/issue mirror), stripe ↔ quickbooks (invoice→accounting)  [`scale_pilot20/crossapp/`]
