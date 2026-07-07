# AWM verifier-generation hardening (patch)

These are changes to **Snowflake's AWM / Agent World Model** (arXiv:2602.10090) code-mode verifier
generation. They are provided as the two changed files plus `awm_changes.patch` (apply on top of the
upstream AWM tree). Not a redistribution of AWM itself — see the AWM repo/paper for the full code.

## Files
- `prompts.py` — `CODE_VERIFICATION_SYSTEM_PROMPT` / `CODE_VERIFICATION_USER_PROMPT`:
  - anti-gaming disciplines: STRUCTURED (not substring), REAL-SCHEMA-ONLY, EXACT-ROWS (cover all),
    NO-COLLATERAL-DAMAGE, INITIAL-VS-FINAL, ERROR-DISCIPLINE;
  - rewrote the example (removed `except: return []` and `count>initial` anti-patterns);
  - added a `reference_solution` field for the two-sided gate.
- `core/verifier.py`:
  - `_SchemaErr` + `_schema_guard_sqlite()` — a verifier querying a non-existent column raises an
    uncatchable error, so gen-time validation rejects invented-schema verifiers (instead of the
    verifier's own `except` masking them as `others`);
  - `execute_verification_code(..., final_db_path=None)` — support a distinct final DB;
  - `validate_two_sided(...)` — the two-sided soundness gate: no-op → `others` AND the model's own
    `reference_solution` applied to a DB copy → `complete`; wired into the generation loop
    (fail either side → regenerate with feedback);
  - verifier-gen `max_tokens` via `AWM_VERIFIER_MAX_TOKENS` (complex verifiers were truncating).

## Why
AWM's original code verifiers were loose (substring/presence checks) and gated only that the verifier
executes — not that it (a) rejects a no-op or (b) accepts a correct solution. That let both too-loose
and over-strict/unsatisfiable verifiers ship. These changes make every generated verifier
two-sided-sound at generation time. Validated at synthetic scale (up to 50 apps / 147 tasks,
0 no-op false-positives, 20+ over-strict verifiers auto-caught) and on real apps (see `../realapp/`).
