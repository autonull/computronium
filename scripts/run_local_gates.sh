#!/usr/bin/env bash
# The local release gate. GitHub Actions is disabled (TODO107 D1); this
# sequence is the release. The stage list is configs/gates.toml and the
# runner is scripts/run_gates.py: a red stage stops the release and the log
# names it. The base lane runs first, so a family package on the cell path
# fails before the full env pays the property shard.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR/.."

# shellcheck source=scripts/_gpu_idle.sh
source "$SCRIPT_DIR/_gpu_idle.sh"
warn_foreign_gpu_allocations

export UV_LINK_MODE=copy

exec uv run python scripts/run_gates.py "$@"
