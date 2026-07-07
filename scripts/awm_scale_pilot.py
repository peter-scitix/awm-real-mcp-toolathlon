#!/usr/bin/env python3
"""AWM large-scale synthesis pilot (Toolathlon-flavored).

Runs AWM's OWN pipeline stages task -> db -> sample -> verifier(CODE mode) over a set of
real-app scenarios, using the HARDENED code-verifier prompt + gen-time schema-guard that
were ported in from the real-MCP decathlon. Scenario-gen is skipped (scitix has no embedding
model); we feed a scenario file directly. This demonstrates that AWM scales the
task/db/sample/verifier machinery across many apps while emitting decathlon-grade verifiers.

The env stage (FastAPI-as-MCP code) is intentionally not re-run here — the 10 existing
runnable servers under outputs/servers/ already prove AWM produces bootable MCP servers.
"""
import os
from awm.core.task import Config as TC, run as run_task
from awm.core.db import Config as DBC, run as run_db
from awm.core.sample import Config as SMC, run as run_sample
from awm.core.verifier import Config as VC, VerificationMode, run as run_verifier

D = os.environ.get("PILOT_DIR", "outputs/scale_pilot")
model = os.environ["AWM_SYN_OVERRIDE_MODEL"]
n_tasks = int(os.environ.get("N_TASKS", "3"))

scen = f"{D}/gen_scenario.jsonl"      # provided (subset of seeds)
tasks = f"{D}/gen_tasks.jsonl"
db = f"{D}/gen_db.jsonl"
samp = f"{D}/gen_sample.jsonl"
ver = f"{D}/gen_verifier.jsonl"
dbdir = f"{D}/databases"
os.makedirs(dbdir, exist_ok=True)

print("=== STAGE task ===", flush=True)
tc = TC(input=scen, output=tasks, num_tasks=n_tasks, model=model)
tc.pre_process(); run_task(tc)

print("=== STAGE db ===", flush=True)
dbc = DBC(input=tasks, output=db, database_dir=dbdir, model=model)
dbc.pre_process(); run_db(dbc)

print("=== STAGE sample ===", flush=True)
smc = SMC(input_task=tasks, input_db=db, output=samp, database_dir=dbdir, model=model)
smc.pre_process(); run_sample(smc)

print("=== STAGE verifier (CODE, hardened) ===", flush=True)
vc = VC(input_task=tasks, output=ver, database_dir=dbdir, mode=VerificationMode.code, model=model)
vc.pre_process(); run_verifier(vc)

# --- gen-quality summary: re-validate each verifier against its scenario DB ---
print("=== VALIDATE generated verifiers (schema-guard active) ===", flush=True)
import json
from awm.core.verifier import execute_verification_code
from awm.tools import tools_jsonl_load, normalize_scenario_name
recs = tools_jsonl_load(ver)
ok = bad = schema_rej = 0
by_scen = {}
for r in recs:
    code = (r.get("verification") or {}).get("code") or ""
    scen = normalize_scenario_name(r.get("scenario", ""))
    dbp = f"{dbdir}/{scen}.db"
    fn = "verify_task_completion"
    for line in code.split("\n"):
        s = line.strip()
        if s.startswith("def verify_") and "(" in s:
            fn = s.split("(")[0].replace("def ", "").strip(); break
    if not code or not os.path.exists(dbp):
        bad += 1; by_scen.setdefault(scen, []).append("nocode/nodb"); continue
    res = execute_verification_code(code, fn, dbp, mode=VerificationMode.code)
    st = res.get("execution_status")
    if st == "success":
        ok += 1; by_scen.setdefault(scen, []).append("ok")
    else:
        msg = res.get("error_message", "")
        if "Invented schema" in msg:
            schema_rej += 1; by_scen.setdefault(scen, []).append("schema-rej")
        else:
            bad += 1; by_scen.setdefault(scen, []).append(f"fail:{msg[:60]}")
gate_passed = sum(1 for r in recs if (r.get("verification") or {}).get("gate_passed"))
print(f"VERIFIER_GEN_SUMMARY total={len(recs)} sound={ok} schema_rejected={schema_rej} other_fail={bad} two_sided_gate_passed={gate_passed}")
for s, v in by_scen.items():
    print(f"  {s}: {v}")
print("AWM_PILOT_DONE", flush=True)
