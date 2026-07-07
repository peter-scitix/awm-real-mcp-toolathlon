#!/usr/bin/env python3
"""Re-run ONLY the CODE verifier stage over an existing pilot dir, WITH the two-sided
soundness gate (no-op->others AND reference_solution->complete). Reuses the pilot's
tasks + databases; writes a separate gated output so the ungated run is preserved.
"""
import os
from awm.core.verifier import Config as VC, VerificationMode, run as run_verifier

D = os.environ.get("PILOT_DIR", "outputs/scale_pilot")
model = os.environ["AWM_SYN_OVERRIDE_MODEL"]

vc = VC(
    input_task=f"{D}/gen_tasks.jsonl",
    output=f"{D}/gen_verifier_gated.jsonl",
    database_dir=f"{D}/databases",
    mode=VerificationMode.code,
    model=model,
    max_retry=4,
)
vc.pre_process()
run_verifier(vc)

# summary: how many carry a passed two-sided gate
import json
recs = [json.loads(l) for l in open(f"{D}/gen_verifier_gated.jsonl")]
gated_ok = sum(1 for r in recs if (r.get("verification") or {}).get("gate_passed"))
has_ref = sum(1 for r in recs if (r.get("verification") or {}).get("reference_solution"))
print(f"GATED_SUMMARY total={len(recs)} gate_passed={gated_ok} have_reference_solution={has_ref}")
for r in recs:
    v = r.get("verification") or {}
    print(f"  {r.get('scenario')}[{r.get('task_idx')}] gate_passed={bool(v.get('gate_passed'))} :: {str(v.get('soundness_gate'))[:90]}")
print("GATED_DONE_SENTINEL")
