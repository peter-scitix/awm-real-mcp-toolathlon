#!/usr/bin/env bash
# One-click REAL-app Toolathlon-quality data pipeline.
#   self-hosted real apps (SQLite-backed) -> trimmed snapshots -> batch single-app + cross-app
#   tasks with TWO-SIDED-gated verifiers (reject no-op + accept a reference), reading real DBs.
#
# Configure real apps as "name|live_db_path|relevant_tables" and pairs as "appA,appB".
# Each app must be a running/real SQLite-backed app; the generators run unchanged per app.
set -u
cd /volume/exploration/Agent-World/awm && source .venv-awm/bin/activate
export AWM_SYN_LLM_PROVIDER=openai OPENAI_BASE_URL=https://api.scitix.ai/model-api/v1 \
  OPENAI_API_KEY=$(cat /volume/exploration/.secrets/scitix-api-key) \
  AWM_SYN_OVERRIDE_MODEL=claude-opus-4-8 ANTHROPIC_MAX_TOKENS=60000 AWM_VERIFIER_MAX_TOKENS=60000
flt(){ grep -vE "Failed to get token|anthropic\] POST|Using (provider|model)|HTTP Request"; }

OUT=${OUT:-outputs/realapp_dataset}
NUM=${NUM:-5}
DBS=$OUT/dbs; mkdir -p $DBS
TABLES="repository,user,issue,label,issue_label,comment,issue_assignees,milestone"

# --- configure your real apps here (name|live_db|tables) and pairs ---
APPS=(
  "gitea|/home/forge/realforge/data/gitea.db|$TABLES"
  "tracker|/home/forge/realforge2/data/gitea.db|$TABLES"
)
PAIRS=( "gitea,tracker" )

echo "=== [1/3] snapshot + trim real app DBs ==="
for spec in "${APPS[@]}"; do
  IFS='|' read -r name db tbls <<< "$spec"
  [ -f "$db" ] || { echo "  !! $name db missing: $db (is the app running?)"; continue; }
  python3 - "$db" "$DBS/$name.db" "$tbls" <<'PY'
import sqlite3, os, sys
src,dst,tbls=sys.argv[1],sys.argv[2],sys.argv[3].split(",")
s=sqlite3.connect(f"file:{src}?mode=ro",uri=True)
if os.path.exists(dst): os.remove(dst)
d=sqlite3.connect(dst)
for t in tbls:
    ddl=s.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?",(t,)).fetchone()
    if not ddl or not ddl[0]: continue
    d.execute(ddl[0]); rows=s.execute(f"SELECT * FROM {t}").fetchall()
    if rows: d.executemany(f"INSERT INTO {t} VALUES ({','.join('?'*len(rows[0]))})",rows)
d.commit(); print(f"  trimmed {os.path.basename(dst)}")
PY
done

echo "=== [2/3] batch single-app data (per real app) ==="
for spec in "${APPS[@]}"; do
  IFS='|' read -r name db tbls <<< "$spec"
  [ -f "$DBS/$name.db" ] || continue
  python3 -u ../scripts/awm_realapp_gen.py --app "$name" --live_db "$DBS/$name.db" --tables "$tbls" \
    --out_tasks $OUT/${name}_tasks.jsonl --out_verifier $OUT/${name}_verifier.jsonl --num_tasks $NUM 2>&1 | flt
done

echo "=== [3/3] cross-real-app data (per pair) ==="
for pair in "${PAIRS[@]}"; do
  nm=$(echo $pair | tr ',' '_')
  python3 -u ../scripts/awm_crossapp_gen.py --apps "$pair" --db_dir $DBS \
    --out_tasks $OUT/${nm}_task.jsonl --out_verifier $OUT/${nm}_verifier.jsonl --max_retry 5 2>&1 | flt
done

echo "=== manifest ==="
python3 - "$OUT" <<'PY'
import json, glob, os, sys
OUT=sys.argv[1]; man={"single":{}, "cross":{}}
for f in glob.glob(f"{OUT}/*_verifier.jsonl"):
    recs=[json.loads(l) for l in open(f)]
    passed=sum(1 for r in recs if (r.get("verification") or {}).get("gate_passed") or "ok" in str((r.get("verification") or {}).get("exec_status","")))
    key=os.path.basename(f).replace("_verifier.jsonl","")
    (man["cross"] if "_" in key and key.count("_")>=1 and os.path.exists(f"{OUT}/{key}_task.jsonl") else man["single"])[key]={"tasks":len(recs),"gate_passed":passed}
json.dump(man, open(f"{OUT}/manifest.json","w"), indent=2)
print(json.dumps(man, indent=2))
PY
echo "REALAPP_PIPELINE_DONE"
