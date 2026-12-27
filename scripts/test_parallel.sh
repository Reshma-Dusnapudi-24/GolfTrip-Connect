#!/usr/bin/env bash
# Runs independent pytest groups at the same time against the test database.
# Each test rolls back its own transaction, so the groups do not interact.
cd "$(dirname "$0")/.."
PY=backend/.venv/Scripts/python.exe; O=$(mktemp -d); export PYTHONDONTWRITEBYTECODE=1
run() { n=$1; shift; $PY scripts/dev.py run python -m pytest -q -p no:cacheprovider --tb=short ${JUNIT_DIR:+--junitxml="$JUNIT_DIR/backend-$n.xml"} "$@" >"$O/$n" 2>&1; echo $? >"$O/$n.rc"; }
G=${1:-4}; i=0; declare -a B
for f in $(ls -S tests/unit/test_*.py tests/integration/test_*.py); do B[$((i % G))]+=" $f"; i=$((i + 1)); done
for k in "${!B[@]}"; do run "g$k" ${B[$k]} & done; wait
rc=0
for k in "${!B[@]}"; do
  tail -1 "$O/g$k"; [ "$(cat "$O/g$k.rc")" = 0 ] || { rc=1; grep -E '^(FAILED|ERROR|E  )' "$O/g$k" | head -${LINES_MAX:-40}; }
done
exit $rc
