#!/usr/bin/env python3
"""Generate long-horizon tasks + execution verifiers for an environment built on REAL MCP servers.

The action space is the REAL tools of real self-hostable MCP servers (filesystem, git, sqlite,
memory) introspected via list_tools. We generate (a) long-horizon cross-server tasks that use ONLY
those real tool names over a REAL workspace state, and (b) verifiers that check the REAL end-state
(files on disk, git log, sqlite rows). Toolathlon-style, but generated on top of real MCP.
"""
import argparse, json, os, sqlite3, subprocess
from awm.gpt import GPTClient
from awm.tools import tools_robust_json_loads, tools_jsonl_save


def describe_state(ws):
    lines = []
    files = []
    for root, dirs, fs in os.walk(ws):
        if ".git" in root:
            continue
        for f in fs:
            files.append(os.path.relpath(os.path.join(root, f), ws))
    lines.append("Files: " + ", ".join(sorted(files)))
    try:
        log = subprocess.run(["git", "-C", ws, "log", "--oneline"], capture_output=True, text=True).stdout.strip()
        lines.append("Git log:\n" + log)
    except Exception:
        pass
    db = os.path.join(ws, "data.db")
    if os.path.exists(db):
        c = sqlite3.connect(db)
        tabs = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        for t in tabs:
            cols = [r[1] for r in c.execute(f"PRAGMA table_info({t})")]
            n = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            sample = c.execute(f"SELECT * FROM {t} LIMIT 3").fetchall()
            lines.append(f"DB table {t}({', '.join(cols)}) — {n} rows; sample: {sample}")
        c.close()
    # Ground the model on REAL file contents (so tasks/verifiers use the actual CSV columns /
    # file text, never invented ones). CSV: exact header + a sample row. Small text files: head.
    for f in sorted(files):
        p = os.path.join(ws, f)
        try:
            if f.endswith(".csv"):
                rows = open(p, encoding="utf-8", errors="ignore").read().splitlines()
                hdr = rows[0] if rows else ""
                samp = rows[1] if len(rows) > 1 else ""
                lines.append(f"CSV {f}: EXACT header columns = [{hdr}]; {max(len(rows) - 1, 0)} data rows; sample row: {samp}")
            elif f.endswith((".md", ".py", ".txt", ".log", ".json", ".yaml", ".yml", ".toml", ".ini")) and os.path.getsize(p) < 4000:
                head = "\n".join(open(p, encoding="utf-8", errors="ignore").read().splitlines()[:20])
                lines.append(f"FILE {f} (first lines):\n{head}")
        except Exception:
            pass
    lines.append("NOTE: memory.json is git-ignored in this workspace (the memory MCP server writes it there); "
                 "do NOT require a clean git tree in a way that conflicts with a mandated memory write.")
    return "\n".join(lines)


def tool_catalog(tools_json, servers):
    d = json.load(open(tools_json))
    return {s: d[s] for s in servers if s in d}


TASK_SYS = ("You design COMPLEX, LONG-HORIZON agent tasks over REAL Model Context Protocol (MCP) servers. "
            "The agent may ONLY call the exact real tool names provided. Output valid JSON only, no fences.")


def task_user(cat, state, n):
    tools_block = "\n".join(f"- server `{s}` real tools: {', '.join(ts)}" for s, ts in cat.items())
    servers = list(cat)
    return f"""The agent operates over these REAL MCP servers (use ONLY these exact tool names):
{tools_block}

They all act on ONE shared workspace directory `ws/` (filesystem edits files in it; git operates on the repo at ws/; sqlite operates on ws/data.db). CURRENT REAL STATE:
{state}

Generate {n} realistic, LONG-HORIZON operator tasks. HARD REQUIREMENTS:
1. CROSS-SERVER: each task MUST require tools from AT LEAST 2 of these servers ({servers}), with explicit dependencies (e.g., read a file with filesystem -> update rows with sqlite write_query -> git_add + git_commit -> record a memory entity).
2. LONG-HORIZON: target ~18-20 real tool calls; many dependent sub-steps; conditional logic over the live state ("for each row/file where <cond>, do X else Y"); thresholds/ordering/tie-breaks.
3. EXERCISE EDGE CASES IN THE REAL STATE: the workspace above contains deliberate edge cases (rows/values that DIFFER between sources, items present in one place but missing in another, mixed statuses). Your task MUST force the agent to detect and handle EACH branch (update-vs-insert, present-vs-missing, drift-vs-match) so that a correct solution performs REAL writes for the divergent cases — never a no-op. Do NOT write tasks whose branches are all trivially satisfied by the current data.
4. ONLY REAL TOOLS: reference only the exact tool names listed above. Do NOT invent tools.
5. SELF-CONTAINED + VERIFIABLE: include concrete filenames, sku/ids, thresholds, exact commit messages / note text / db values, so EVERY effect is deterministically checkable from the FINAL files + git commit contents + sqlite rows + the memory knowledge-graph JSON.
6. MEMORY step must be substantive: create specific entities (with entityType + observations) and/or relations that encode the run's results, so the memory graph can be validated by structure, not by coincidence.
7. Realistic ops workflows (reconciliation with real drift, restock+ticket pipelines, code TODO/FIXME sweeps + changelog + issue triage, etc.).

Output ONLY JSON: {{"tasks": [{{"task": "<full task>", "servers": ["<servers used>"]}}, ... {n}]}}"""


VER_SYS = ("You write deterministic Python that verifies whether a long-horizon MCP task was completed, "
           "by inspecting the REAL final workspace: files on disk, `git log`, and the sqlite DB (ws/data.db). "
           "Output valid JSON only. Return {\"result\":\"complete\"} ONLY if 100% certain, else {\"result\":\"others\"}. Never raise.")


def ver_user(task, state):
    return f"""TASK:
{task}

Initial workspace state:
{state}

Write a Python function with EXACTLY this signature:
    def verify_task_completion(workspace_initial: str, workspace_final: str, final_answer: str | None = None) -> dict:
`workspace_final` is the final workspace dir (edited files, the git repo, data.db, and memory.json).
Use `import os, sqlite3, subprocess, json, csv`. Verify EVERY effect the task mandates — including the FINAL step. STRICT rules (avoid loose/gameable checks):
  - STRUCTURED, not substring: parse report/markdown/csv content and check EXACT values (specific rows, per-item qty/threshold, exact counts/tallies). Do NOT accept a bare substring like '3' or 'created' (which also matches column names/dates).
  - REAL SCHEMA ONLY: use ONLY the exact table and column names that appear in the DB dump above. NEVER invent columns (e.g. do not SELECT a `file`/`symbol` column if the table has `path`/`marker`). A query on a non-existent column is a fatal verifier bug — inspect the dump and match it verbatim.
  - REQUIRE the exact sqlite rows to EXIST: for each mandated change, assert the specific row (matching entity/sku AND action AND detail AND the exact new values) is present; a passing solution must not be able to OMIT a required row. Cover ALL affected entities/SKUs/files — never hardcode a subset.
  - IN-COMMIT check: find the commit whose message EXACTLY equals the required message (parse `git -C <ws> log --pretty=%H %s`), get its hash, and confirm each required file is in THAT commit via `git -C <ws> show --name-only --pretty=format: <hash>`. Do NOT pass merely because the file exists on disk or the message appears somewhere.
  - MEMORY graph (EXACT, not subset): the memory MCP server persists to `<workspace_final>/memory.json` (MEMORY_FILE_PATH is set into the workspace). Parse memory.json as JSON and validate the ACTUAL structure. Use SET-EQUALITY, never issubset/"exists": the set of entities of each mandated entityType MUST EQUAL the mandated set (reject ANY extra entity); each mandated entity's observations MUST EQUAL the mandated set (reject extras); relations of the mandated relationType MUST match exactly. If memory.json is absent, or lacks a required item, OR contains any extra entity/observation/relation of the mandated types, return "others". Do NOT substring-grep and do NOT tolerate collateral memory writes.
  - initial-vs-final where relevant: use workspace_initial to confirm a change actually happened (not pre-existing).
  - COMMITTED BLOB, not working tree: when a step commits a file, verify the CONTENT that is IN the commit via `git -C <ws> show <hash>:<path>` (or `git cat-file`), NOT the working-tree file. A solution that commits garbage but leaves correct content uncommitted must FAIL.
  - NO COLLATERAL DAMAGE (anti-over-eager): assert the mandated set is EXACT, not just present — reject solutions that create EXTRA/spurious rows, tickets, changelog/audit entries, files, or memory entities/relations beyond what the task specifies (compare counts / diff against workspace_initial), and reject changes to entities the task said to leave untouched. Presence-only checks are NOT acceptable.
  - BRANCH ISOLATION: if the task mandates doing work on a specific git branch, verify the commit is actually on THAT branch (e.g. `git -C <ws> branch --contains <hash>` / the branch ref points at it) and that the base branch was not mutated.
  - ERROR DISCIPLINE: do NOT wrap the whole function in a blanket `try/except: return others`. Guard individual lookups, but let a genuinely CORRECT final state return complete; a missing workspace/db/git is a harness error, not task-incomplete — it is fine to let such truly-exceptional cases raise rather than silently returning others.
Return {{"result":"complete"}} ONLY if ALL mandated effects hold EXACTLY (including memory, committed content, and no collateral damage), else {{"result":"others"}}.
Output ONLY JSON: {{"reasoning":"...","python_code":"<full function>","function_name":"verify_task_completion"}}"""


class _SchemaErr(BaseException):
    """Raised (uncatchable by the verifier's `except Exception`) when it queries a
    non-existent table/column, so gen-time validate() can reject invented-schema verifiers
    instead of letting the verifier's own catch-all mask them as a false-negative 'others'."""


def _schema_guard_sqlite():
    """A sqlite3 shim whose cursor/connection .execute converts OperationalError ->
    _SchemaErr (a BaseException), surfacing invented columns past the verifier's try/except."""
    import types
    shim = types.ModuleType("sqlite3")
    for a in dir(sqlite3):
        try: setattr(shim, a, getattr(sqlite3, a))
        except Exception: pass
    def _wrap_exec(orig):
        def ex(sql, *p, **k):
            try:
                return orig(sql, *p, **k)
            except sqlite3.OperationalError as e:
                if "no such column" in str(e) or "no such table" in str(e):
                    raise _SchemaErr(f"invented schema: {e} | SQL: {str(sql)[:120]}")
                raise
        return ex
    def connect(*a, **k):
        con = sqlite3.connect(*a, **k)
        try: con.execute = _wrap_exec(con.execute)
        except Exception: pass
        _oc = con.cursor
        def cursor(*ca, **ck):
            cu = _oc(*ca, **ck)
            try: cu.execute = _wrap_exec(cu.execute)
            except Exception: pass
            return cu
        try: con.cursor = cursor
        except Exception: pass
        return con
    shim.connect = connect
    return shim


def validate(code, ws):
    ns = {}
    try:
        exec(code, {"os": os, "sqlite3": _schema_guard_sqlite(), "subprocess": subprocess, "__builtins__": __builtins__}, ns)
        fn = ns.get("verify_task_completion")
        if not callable(fn):
            return False, "no function"
        r = fn(workspace_initial=ws, workspace_final=ws, final_answer="EMPTY RESPONSE FOR TESTING")
        if not isinstance(r, dict) or str(r.get("result", "")).lower() not in ("complete", "others"):
            return False, f"bad return {r}"
        return True, "ok"
    except _SchemaErr as e:
        return False, str(e)
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--tools_json", default="/tmp/mcp_real_tools.json")
    ap.add_argument("--servers", default="filesystem,git,sqlite,memory")
    ap.add_argument("--out_tasks", required=True)
    ap.add_argument("--out_verifier", required=True)
    ap.add_argument("--num_tasks", type=int, default=3)
    ap.add_argument("--max_retry", type=int, default=3)
    a = ap.parse_args()

    cat = tool_catalog(a.tools_json, a.servers.split(","))
    state = describe_state(a.workspace)
    print("grounding servers:", list(cat)); print("state:\n" + state)

    client = GPTClient(provider="openai")
    resp = client.chat_completion(messages=[{"role": "system", "content": TASK_SYS},
                                            {"role": "user", "content": task_user(cat, state, a.num_tasks)}],
                                  model="x", temperature=1.0, max_tokens=32000)
    data = tools_robust_json_loads(resp) or {}
    tasks = data.get("tasks", []) if isinstance(data, dict) else data
    trecs = [{"servers": t.get("servers", []), "task_idx": i, "task": t.get("task", "")}
             for i, t in enumerate(tasks) if isinstance(t, dict) and t.get("task")]
    tools_jsonl_save(trecs, a.out_tasks)
    print(f"\nwrote {len(trecs)} tasks -> {a.out_tasks}")
    for r in trecs:
        print(f"  [{r['task_idx']}] servers={r['servers']}\n      {r['task'][:220]}")

    vrecs = []
    for rec in trecs:
        err, code, ok = None, None, False
        for _ in range(a.max_retry + 1):
            u = ver_user(rec["task"], state)
            if err:
                u += f"\n\n## Fix this error from the previous attempt:\n{err}"
            resp = client.chat_completion(messages=[{"role": "system", "content": VER_SYS}, {"role": "user", "content": u}],
                                          model="x", temperature=1.0, max_tokens=20000)
            d = tools_robust_json_loads(resp)
            d = d if isinstance(d, dict) else {}
            code = d.get("python_code")
            if not code:
                err = "no python_code"; continue
            ok, err = validate(code, a.workspace)
            if ok:
                break
        vrecs.append({**rec, "verification": {"code": code, "exec_status": "ok" if ok else f"fail: {err}"}})
        print(f"  verifier[{rec['task_idx']}] -> {vrecs[-1]['verification']['exec_status']}")
    tools_jsonl_save(vrecs, a.out_verifier)
    print(f"wrote {len(vrecs)} verifiers -> {a.out_verifier}")


if __name__ == "__main__":
    main()
