#!/usr/bin/env python3
"""Batch-generate REAL-app, Toolathlon-quality data: long-horizon tasks + TWO-SIDED-GATED
verifiers grounded on a REAL self-hosted app's REAL database (e.g. Gitea's gitea.db).

Reuses AWM's shipped hardened code-verifier prompt + validate_two_sided (reject no-op ->
others AND accept a reference_solution -> complete). The reference_solution writes to a COPY
of the app db (never the live app) purely to gate verifier soundness; the shipped artifact is
the (task, verifier) pair, which a real agent would solve via the real app's MCP/API.
"""
import argparse, json, os, shutil, sqlite3, tempfile
from awm.gpt import GPTClient
from awm.tools import tools_robust_json_loads, tools_jsonl_save
from awm.core.verifier import validate_two_sided
from awm.prompts import CODE_VERIFICATION_SYSTEM_PROMPT, CODE_VERIFICATION_USER_PROMPT


def focused_dump(db, tables):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    out = []
    for t in tables:
        try:
            cols = [r[1] for r in c.execute(f"PRAGMA table_info({t})")]
            n = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            sample = c.execute(f"SELECT * FROM {t} LIMIT 5").fetchall()
            out.append(f"TABLE {t}({', '.join(cols)}) — {n} rows; sample: {sample}")
        except Exception as e:
            out.append(f"TABLE {t}: <error {e}>")
    c.close()
    return "\n".join(out)


TASK_SYS = ("You design COMPLEX, LONG-HORIZON operator tasks over a REAL application's live database. "
            "Output valid JSON only, no fences.")


def task_user(appname, dump, n):
    return f"""These are the REAL tables of a live, self-hosted **{appname}** instance (an agent acts on it via {appname}'s real API/MCP). CURRENT REAL STATE:
{dump}

Generate {n} realistic, LONG-HORIZON operator tasks a maintainer would run on this REAL {appname}. HARD REQUIREMENTS:
1. LONG-HORIZON: ~12-20 dependent sub-steps; conditional branches over the live rows ("for each issue/repo where <cond> do A else B"); thresholds/ordering/label logic.
2. EXERCISE THE REAL EDGE CASES visible above: open vs closed, labeled vs unlabeled, assigned vs unassigned, across BOTH repos. A correct solution must perform real changes for the divergent cases and leave the already-correct/out-of-scope ones untouched (no-op is wrong).
3. ONLY REAL TABLES/COLUMNS shown above. Do NOT invent tables/columns. Use exact ids/labels/repo names from the state.
4. SELF-CONTAINED + VERIFIABLE: concrete repo names, issue numbers/labels, exact new values (labels to add, exact comment bodies, assignees, milestones), so every effect is checkable from the final database.
5. Each task is independent (assume it starts from the state above).

Output ONLY JSON: {{"tasks": ["<full task 1>", ... "{n}"]}}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default="Gitea")
    ap.add_argument("--live_db", required=True, help="path to the live app sqlite db (snapshotted, never written)")
    ap.add_argument("--tables", required=True, help="comma-separated relevant tables")
    ap.add_argument("--out_tasks", required=True)
    ap.add_argument("--out_verifier", required=True)
    ap.add_argument("--num_tasks", type=int, default=5)
    ap.add_argument("--max_retry", type=int, default=4)
    a = ap.parse_args()

    tables = [t.strip() for t in a.tables.split(",")]
    snapdir = tempfile.mkdtemp(prefix="realapp_snap_")
    snap = os.path.join(snapdir, "app.db")
    # Use SQLite's online-backup API (not a file copy): it consolidates any WAL into a
    # self-contained single-file snapshot. A plain copy of a WAL-mode db (e.g. Shiori) would
    # miss data still in the -wal sidecar, yielding "no such table" downstream.
    _src = sqlite3.connect(f"file:{a.live_db}?mode=ro", uri=True)
    _dst = sqlite3.connect(snap)
    with _dst:
        _src.backup(_dst)
    _dst.close(); _src.close()
    dump = focused_dump(snap, tables)
    print(f"grounding on REAL {a.app} db snapshot ({len(dump)} chars of real schema+state)")

    client = GPTClient(provider="openai")
    tasks = []
    for _ in range(3):  # task-gen can miss the JSON on a single try; retry before giving up
        resp = client.chat_completion(messages=[{"role": "system", "content": TASK_SYS},
                                                {"role": "user", "content": task_user(a.app, dump, a.num_tasks)}],
                                      model="x", temperature=1.0, max_tokens=20000)
        td = tools_robust_json_loads(resp)
        td = td if isinstance(td, dict) else {}
        tasks = [t for t in td.get("tasks", []) if isinstance(t, str) and t.strip()]
        if tasks:
            break
    trecs = [{"app": a.app, "task_idx": i, "task": t} for i, t in enumerate(tasks)]
    tools_jsonl_save(trecs, a.out_tasks)
    print(f"wrote {len(trecs)} real-{a.app} tasks")

    ref_sys = ("You write a Python `def apply_reference_solution(db_path: str) -> None` that opens the app's "
               "sqlite db READ-WRITE (sqlite3.connect + commit) and applies ONE genuinely-correct, no-collateral "
               "final state for the task, using ONLY real tables/columns, so the given verifier returns 'complete'. "
               "Output valid JSON only.")
    vrecs = []
    for rec in trecs:
        err, code, ref, ok = None, None, None, False
        for _ in range(a.max_retry + 1):
            # 1) VERIFIER ONLY (co-emitting verifier+reference overruns tokens for complex real schemas)
            user = CODE_VERIFICATION_USER_PROMPT.format(scenario=a.app, task=rec["task"], db_dump=dump)
            user += "\n\n## For THIS response output ONLY {reasoning, python_code, function_name}; DO NOT include reference_solution (generated separately)."
            if err:
                user += f"\n\n## Fix this error from the previous attempt:\n{err}"
            r = client.chat_completion(messages=[{"role": "system", "content": CODE_VERIFICATION_SYSTEM_PROMPT},
                                                 {"role": "user", "content": user}],
                                       model="x", temperature=1.0, max_tokens=45000)
            d = tools_robust_json_loads(r)
            d = d if isinstance(d, dict) else {}
            code = d.get("python_code")
            if not code:
                err = "no python_code"; continue
            fn = d.get("function_name", "verify_task_completion")
            # reject-side gate on the verifier alone
            rok, rdetail = validate_two_sided(code, fn, None, snap)
            if not rok:
                err = rdetail; continue
            # 2) REFERENCE SOLUTION in a SEPARATE call, then accept-side gate
            ru = (f"TASK on real {a.app}:\n{rec['task']}\n\nReal db schema+state:\n{dump}\n\n"
                  f"The verifier that will check the result:\n```python\n{code}\n```\n\n"
                  "Write `def apply_reference_solution(db_path: str) -> None` that makes exactly the writes the "
                  "verifier checks (no more, no less), using only real tables/columns. Use `import sqlite3`.\n"
                  'Output ONLY JSON: {"reference_solution":"<full function code>"}')
            rr = client.chat_completion(messages=[{"role": "system", "content": ref_sys}, {"role": "user", "content": ru}],
                                        model="x", temperature=1.0, max_tokens=30000)
            rd = tools_robust_json_loads(rr)
            rd = rd if isinstance(rd, dict) else {}
            ref = rd.get("reference_solution")
            if not ref:
                err = "no reference_solution generated"; continue
            ok, detail = validate_two_sided(code, fn, ref, snap)
            err = detail
            if ok:
                break
        vrecs.append({**rec, "verification": {"code": code, "reference_solution": ref,
                                              "soundness_gate": err, "gate_passed": ok,
                                              "exec_status": "ok" if ok else f"fail: {err}"}})
        print(f"  [{rec['task_idx']}] two-sided gate -> {'PASS' if ok else 'fail: ' + str(err)[:90]}")
    tools_jsonl_save(vrecs, a.out_verifier)
    passed = sum(1 for v in vrecs if v["verification"]["gate_passed"])
    print(f"REALAPP_GEN_SUMMARY app={a.app} tasks={len(trecs)} two_sided_gate_passed={passed}/{len(vrecs)}")
    print("REALAPP_GEN_DONE")


if __name__ == "__main__":
    main()
