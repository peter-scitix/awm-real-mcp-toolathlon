#!/usr/bin/env python3
"""Cross-app (Toolathlon-signature) task+verifier generator for AWM-synthesized apps.

Given >=2 AWM app databases ({app}.db), generate a LONG-HORIZON task that spans them
(read from app A, reconcile/sync into app B) and a hardened CODE verifier that opens
BOTH databases and checks the real end-state with the decathlon disciplines
(structured / real-schema-only / exact-rows / anti-collateral in EITHER db / initial-vs-final).

Verifier signature (multi-DB):
    def verify_task_completion(initial_dir: str, final_dir: str, final_answer: str | None = None) -> dict
where <dir>/<app>.db exists for each app. Returns {"result":"complete"|"others"}.
"""
import argparse, json, os, sqlite3, shutil, tempfile
from awm.gpt import GPTClient
from awm.tools import tools_robust_json_loads, tools_jsonl_save
from awm.core.verifier import _schema_guard_sqlite, _SchemaErr


def dump_db(path, max_rows=3):
    c = sqlite3.connect(path)
    out = []
    tabs = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    for t in tabs:
        cols = [r[1] for r in c.execute(f"PRAGMA table_info({t})")]
        n = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        sample = c.execute(f"SELECT * FROM {t} LIMIT {max_rows}").fetchall()
        out.append(f"  {t}({', '.join(cols)}) — {n} rows; sample: {sample}")
    c.close()
    return "\n".join(out)


TASK_SYS = ("You design COMPLEX, LONG-HORIZON CROSS-APPLICATION agent tasks. The agent operates several "
            "independent apps (each a separate SQLite-backed MCP server) and must move/reconcile data BETWEEN "
            "them. Output valid JSON only, no fences.")

VER_SYS = ("You write deterministic Python that verifies a long-horizon CROSS-APP task by inspecting the REAL "
           "final state of MULTIPLE sqlite databases. Output valid JSON only. Return {\"result\":\"complete\"} "
           "ONLY if 100% certain, else {\"result\":\"others\"}. Never raise on logic.")


def task_user(apps, dumps):
    blocks = "\n".join(f"## App `{a}` (database <dir>/{a}.db):\n{dumps[a]}" for a in apps)
    return f"""These independent apps each have their own SQLite database:
{blocks}

Generate ONE realistic, LONG-HORIZON cross-application operator task. HARD REQUIREMENTS:
1. CROSS-APP: it MUST read from at least one app and write to at least one OTHER app (e.g. for each qualifying record in `{apps[0]}`, create/update a matching record in `{apps[1]}`), with explicit per-record dependencies.
2. LONG-HORIZON: ~15-20 dependent steps; conditional branches over the live data ("for each X where <cond> do A else B"); explicit thresholds / ordering / matching keys.
3. EXERCISE EDGE CASES present in the real data above: records that already have a counterpart (skip/update) vs. those missing one (create); mismatched fields (fix) vs. matching (leave). A correct solution must perform REAL writes for the divergent cases and must NOT touch the already-correct ones.
4. ONLY REAL TABLES/COLUMNS shown above (both apps). Do NOT invent tables or columns. Reference exact names.
5. SELF-CONTAINED + VERIFIABLE: concrete matching keys, exact target field values, exact counts — every effect checkable from the final databases.

Output ONLY JSON: {{"task": "<full task>", "apps": {json.dumps(apps)}, "reads": ["<app>"], "writes": ["<app>"]}}"""


def ver_user(task, apps, dumps):
    blocks = "\n".join(f"## App `{a}` (<dir>/{a}.db):\n{dumps[a]}" for a in apps)
    applist = ", ".join(f"'{a}'" for a in apps)
    return f"""CROSS-APP TASK:
{task}

Initial databases:
{blocks}

Write a Python function with EXACTLY this signature:
    def verify_task_completion(initial_dir: str, final_dir: str, final_answer: str | None = None) -> dict:
For each app in [{applist}], the database is at os.path.join(<dir>, '<app>.db'). Open each with
`sqlite3.connect(f"file:{{path}}?mode=ro", uri=True)`. Use `import os, sqlite3, json`.
Verify EVERY effect the task mandates, across BOTH apps. STRICT rules:
  - STRUCTURED, not substring: parse rows and assert EXACT field values (matching key AND each new value). Never a bare substring/count>0.
  - REAL SCHEMA ONLY (both apps): use ONLY the exact tables/columns shown above for each app's db. A query on a non-existent column is a fatal bug — do NOT swallow it with a bare except.
  - REQUIRE EXACT ROWS, COVER ALL: for every source record that qualifies, assert its counterpart exists in the target app with the exact mandated values. Cover ALL qualifying records, never a subset.
  - NO COLLATERAL DAMAGE in EITHER app: diff final vs initial for both dbs; the changed set must be EXACTLY the mandated set. Reject extra/spurious rows and any mutation of records the task said to leave untouched (including the source app if it should be read-only).
  - INITIAL-VS-FINAL: confirm each change actually happened (compare final_dir db to initial_dir db); do not pass a state already true initially.
  - ERROR DISCIPLINE: do NOT wrap the whole body in try/except:others. Guard only connections; let a genuinely-correct final state return complete.
Return {{"result":"complete"}} ONLY if ALL mandated cross-app effects hold EXACTLY (no collateral), else {{"result":"others"}}.

Your verifier is cross-checked at generation time: the UNTOUCHED initial dirs must verify as "others", AND a genuinely-correct final state must verify as "complete". So never assert a condition no correct, no-collateral solution can satisfy.
Output ONLY JSON: {{"reasoning":"...","python_code":"<verify_task_completion>","function_name":"verify_task_completion"}}"""


REF_SYS = ("You write a deterministic Python reference solution that PRODUCES the correct final state "
           "for a long-horizon CROSS-APP task by editing MULTIPLE sqlite databases. Output valid JSON only.")


def ref_user(task, apps, dumps, verifier_code):
    blocks = "\n".join(f"## App `{a}` (<dir>/{a}.db):\n{dumps[a]}" for a in apps)
    return f"""CROSS-APP TASK:
{task}

Initial databases:
{blocks}

The verifier that will check the result:
```python
{verifier_code}
```

Write `def apply_reference_solution(final_dir: str) -> None` that opens EACH app's db at
os.path.join(final_dir, '<app>.db') READ-WRITE (`sqlite3.connect(path)` then commit) and applies
ONE genuinely-correct, no-collateral final state: EVERY effect the task mandates and NOTHING extra,
using ONLY real tables/columns. It must make the verifier above return "complete". Do the exact
writes the verifier checks for — no more, no less. Use `import os, sqlite3`.
Output ONLY JSON: {{"reference_solution":"<full apply_reference_solution function code>"}}"""


def _run_verifier(code, initial_dir, final_dir):
    """exec verifier with schema-guard, call it, return (result_str|None, err|None)."""
    ns = {}
    exec(code, {"os": os, "sqlite3": _schema_guard_sqlite(), "json": json, "__builtins__": __builtins__}, ns)
    fn = ns.get("verify_task_completion")
    if not callable(fn):
        return None, "no function"
    r = fn(initial_dir=initial_dir, final_dir=final_dir, final_answer="EMPTY RESPONSE FOR TESTING")
    if not isinstance(r, dict) or str(r.get("result", "")).lower() not in ("complete", "others"):
        return None, f"bad return {r}"
    return str(r.get("result")).lower(), None


def validate(code, ref_code, db_dir, apps):
    """Two-sided gate: no-op(final==initial)->others AND reference_solution->complete."""
    try:
        # reject-side
        val, err = _run_verifier(code, db_dir, db_dir)
        if err:
            return False, f"reject-side: {err}"
        if val != "others":
            return False, "FALSE-POSITIVE on no-op (returned complete with no changes) -> too loose"
        if not ref_code:
            return False, "no reference_solution (accept-side cannot be gated)"
        # accept-side: copy all app dbs into a temp final_dir, apply reference, expect complete
        tmp = tempfile.mkdtemp(prefix="awm_xacc_")
        try:
            for app in apps:
                shutil.copy(os.path.join(db_dir, f"{app}.db"), os.path.join(tmp, f"{app}.db"))
            rns = {"os": os, "sqlite3": sqlite3, "json": json, "__builtins__": __builtins__}
            exec(ref_code, rns)
            apply_fn = rns.get("apply_reference_solution")
            if not callable(apply_fn):
                return False, "reference_solution has no apply_reference_solution(final_dir)"
            apply_fn(tmp)
            val2, err2 = _run_verifier(code, db_dir, tmp)
            if err2:
                return False, f"accept-side exec: {err2}"
            if val2 != "complete":
                return False, "accept-side: verifier REJECTED its OWN reference solution -> over-strict/unsatisfiable"
            return True, "two-sided ok (no-op->others, reference->complete)"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    except _SchemaErr as e:
        return False, str(e)
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apps", required=True, help="comma-separated, e.g. github,jira")
    ap.add_argument("--db_dir", required=True)
    ap.add_argument("--out_tasks", required=True)
    ap.add_argument("--out_verifier", required=True)
    ap.add_argument("--max_retry", type=int, default=3)
    a = ap.parse_args()

    apps = [x.strip() for x in a.apps.split(",")]
    dumps = {app: dump_db(os.path.join(a.db_dir, f"{app}.db")) for app in apps}
    client = GPTClient(provider="openai")

    resp = client.chat_completion(messages=[{"role": "system", "content": TASK_SYS},
                                            {"role": "user", "content": task_user(apps, dumps)}],
                                  model="x", temperature=1.0, max_tokens=32000)
    td = tools_robust_json_loads(resp)
    td = td if isinstance(td, dict) else {}
    task = td.get("task", "")
    trec = {"apps": apps, "reads": td.get("reads", []), "writes": td.get("writes", []), "task_idx": 0, "task": task}
    tools_jsonl_save([trec], a.out_tasks)
    print(f"wrote cross-app task ({'+'.join(apps)}):\n  {task[:300]}")

    # Generate verifier and reference_solution in SEPARATE calls (co-emitting both overruns
    # the token budget for large-schema pairs). Two-sided gate: reject-side (no-op->others)
    # on the verifier, then accept-side (reference->complete) after generating the reference.
    err, code, ref_code, ok = None, None, None, False
    for _ in range(a.max_retry + 1):
        u = ver_user(task, apps, dumps)
        if err:
            u += f"\n\n## Fix this error from the previous attempt:\n{err}"
        resp = client.chat_completion(messages=[{"role": "system", "content": VER_SYS}, {"role": "user", "content": u}],
                                      model="x", temperature=1.0, max_tokens=45000)
        d = tools_robust_json_loads(resp)
        d = d if isinstance(d, dict) else {}
        code = d.get("python_code")
        if not code:
            err = "no python_code"; continue
        # reject-side gate on the verifier alone (no-op must be 'others')
        rej_ok, rej_err = validate(code, None, a.db_dir, apps)  # None -> reject-side only path
        if not rej_ok and "no reference_solution" not in str(rej_err):
            err = rej_err; continue
        # generate the reference solution separately, then run the accept-side gate
        rresp = client.chat_completion(messages=[{"role": "system", "content": REF_SYS},
                                                 {"role": "user", "content": ref_user(task, apps, dumps, code)}],
                                       model="x", temperature=1.0, max_tokens=30000)
        rd = tools_robust_json_loads(rresp)
        rd = rd if isinstance(rd, dict) else {}
        ref_code = rd.get("reference_solution")
        if not ref_code:
            err = "no reference_solution generated"; continue
        ok, err = validate(code, ref_code, a.db_dir, apps)
        if ok:
            break
    tools_jsonl_save([{**trec, "verification": {"code": code, "reference_solution": ref_code,
                                                "soundness_gate": err if ok else None,
                                                "exec_status": "ok" if ok else f"fail: {err}"}}], a.out_verifier)
    print(f"verifier -> {'ok (two-sided)' if ok else 'fail: ' + str(err)}")


if __name__ == "__main__":
    main()
