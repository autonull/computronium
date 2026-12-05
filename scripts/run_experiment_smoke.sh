#!/usr/bin/env bash
# TODO109 W90: the experiment loop's own smoke and cost table.
#
# The release gate answers "may this tree be released" and the fast gate asks
# "is the machine coherent"; neither runs the experiment loop. This script
# does: one cell, the readiness campaign, the two readers that turn a store
# into evidence, and a replay of the one cell. It prints each step's wall and
# peak RSS, fails on a missing artifact, and holds the <=5 min single-cell
# rule from AGENTS.experimenting.md. It reuses configs/readiness_campaign.yaml;
# a second campaign would be a second declaration to drift.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR/.."

# shellcheck source=scripts/_gpu_idle.sh
source "$SCRIPT_DIR/_gpu_idle.sh"
warn_foreign_gpu_allocations

PYTHON="${PYTHON:-.venv/bin/python}"
if [ ! -x "$PYTHON" ]; then
    printf 'smoke: %s is not executable; run `uv sync --dev --group test-full`\n' "$PYTHON" >&2
    exit 1
fi

WORK="${SMOKE_DIR:-$(mktemp -d "${TMPDIR:-/tmp}/computronium-smoke.XXXXXX")}"
mkdir -p "$WORK"
COSTS="$WORK/costs.tsv"
: > "$COSTS"

CELL_STORE="$WORK/cell.duckdb"
CAMPAIGN_STORE="$WORK/campaign.duckdb"
COVERAGE_OUT="$WORK/coverage.txt"
REPORT_OUT="$WORK/report.json"
REPRO_OUT="$WORK/repro.json"

# One child per step, so RUSAGE_CHILDREN's max RSS is that step's. `uv run`
# would hide the training process behind uv's own child, hence the direct
# interpreter (the venv is the environment uv resolved).
measure() {
    local label="$1"
    shift
    "$PYTHON" - "$label" "$COSTS" "$@" <<'PY'
import resource
import subprocess
import sys
import time

label, costs, *command = sys.argv[1:]
start = time.monotonic()
result = subprocess.run(command, check=False)
wall = time.monotonic() - start
peak_mb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
with open(costs, "a", encoding="utf-8") as sink:
    sink.write(f"{label}\t{wall:.1f}\t{peak_mb:.0f}\n")
print(f"smoke: {label}: {wall:.1f}s, {peak_mb:.0f} MB peak", file=sys.stderr)
raise SystemExit(result.returncode)
PY
}

measure "one cell" "$PYTHON" -m computronium.experiment.surface.cli run \
    --spec configs/readiness_cell.yaml --store "$CELL_STORE" \
    --device cpu --max-workers 1

RUN_ID=$("$PYTHON" - "$CELL_STORE" <<'PY'
import sys

from computronium.experiment.evidence import RecordStore, StoreConfig

with RecordStore(StoreConfig(path=sys.argv[1], read_only=True)) as store:
    print(store.latest_run_id())
PY
)

measure "40-cell campaign" "$PYTHON" -m computronium.experiment.surface.cli run \
    --spec configs/readiness_campaign.yaml --store "$CAMPAIGN_STORE" \
    --device cpu --max-workers 1

measure "coverage" "$PYTHON" -m computronium.experiment.surface.cli \
    coverage report --store "$CAMPAIGN_STORE" > "$COVERAGE_OUT"

measure "report" "$PYTHON" -m computronium.experiment.surface.cli report \
    --store "$CAMPAIGN_STORE" --format json --output "$REPORT_OUT"

measure "replay" "$PYTHON" -m computronium.experiment.surface.cli repro \
    --store "$CELL_STORE" --run-id "$RUN_ID" --device cpu \
    --format json --output "$REPRO_OUT"

for artifact in "$CELL_STORE" "$CAMPAIGN_STORE" "$COVERAGE_OUT" \
    "$REPORT_OUT" "$REPRO_OUT"; do
    if [ ! -s "$artifact" ]; then
        printf 'smoke: missing or empty artifact %s\n' "$artifact" >&2
        exit 1
    fi
done

"$PYTHON" - "$REPRO_OUT" <<'PY'
import json
import sys

result = json.loads(open(sys.argv[1], encoding="utf-8").read())
if not result["passed"]:
    raise SystemExit(f"smoke: replay failed: {result['mismatches']}")
PY

CELL_WALL=$(awk -F'\t' '$1 == "one cell" {print $2}' "$COSTS")
if ! awk -v wall="$CELL_WALL" 'BEGIN {exit !(wall < 300)}'; then
    printf 'smoke: the one-cell wall %ss is over the 300 s rule\n' "$CELL_WALL" >&2
    exit 1
fi

printf '\nExperiment smoke cost table (wall, peak RSS)\n'
printf '  pass log: %s\n\n' "$WORK"
printf '  %-20s %8s %10s\n' step seconds peak_mb
while IFS=$'\t' read -r label wall peak; do
    printf '  %-20s %8s %10s\n' "$label" "$wall" "$peak"
done < "$COSTS"
printf '\n  artifacts: %s\n' "$WORK"
