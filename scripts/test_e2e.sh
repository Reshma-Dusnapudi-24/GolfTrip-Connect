#!/usr/bin/env bash
# Builds the site, starts one isolated stack, and runs the browser tests against it, three files at a time.
# Set E2E_DIST to build elsewhere, so a running demo keeps serving its own build.
cd "$(dirname "$0")/.."
PY=backend/.venv/Scripts/python.exe; O=$(mktemp -d); export PYTHONDONTWRITEBYTECODE=1
if [ -z "$SKIP_BUILD" ]; then (cd frontend && node node_modules/typescript/bin/tsc -b && node node_modules/vite/bin/vite.js build ${E2E_DIST:+--outDir "$E2E_DIST" --emptyOutDir} >"$O/build" 2>&1) || { cat "$O/build"; exit 1; }; fi
$PY scripts/dev.py run python tests/e2e/stack.py >"$O/stack" 2>&1 & S=$!
for _ in $(seq 100); do grep -q '^Site' "$O/stack" && break; sleep 0.3; done
grep -q '^Site' "$O/stack" || { cat "$O/stack"; kill $S; exit 1; }
# Seed the demo once, before files that share it run side by side.
$PY scripts/dev.py run python tests/e2e/stack.py seed >"$O/seed" 2>&1 || { cat "$O/seed"; }
rc=0; P=()
for f in ${@:-tests/e2e/test_*.py}; do
  while [ "$(jobs -rp | wc -l)" -gt 3 ]; do sleep 1; done  # the stack plus three browsers; more makes a laptop time out
  n=$(basename "$f" | tr -c "A-Za-z0-9_\n" "_")
  ($PY scripts/dev.py run python -m pytest -q -s -p no:cacheprovider --tb=short ${JUNIT_DIR:+--junitxml="$JUNIT_DIR/${E2E_BROWSER:-chrome}-$n.xml"} "$f" >"$O/$n" 2>&1; echo $? >"$O/$n.rc") & P+=($!)
done
wait "${P[@]}"
for r in "$O"/*.rc; do n=${r%.rc}; echo "== $(basename "$n")"; grep -E ' ms|^NOTE|^(FAILED|ERROR|E  )' "$n" | cut -c1-400 | head -40; tail -1 "$n"; [ "$(cat "$r")" = 0 ] || rc=1; done
# Stop only the stack this script started, including its children.
taskkill //F //T //PID "$(sed -n 's/^Site.*pid //p' "$O/stack" | tr -d '\r')" >/dev/null 2>&1; wait $S 2>/dev/null
exit $rc
