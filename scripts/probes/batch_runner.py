"""Thin caller for the batch runner (TODO115 P1).

The runner is reusable infrastructure; it lives at
``computronium.experiment.execution.batch``. This probe keeps the documented
command path stable::

    uv run python scripts/probes/batch_runner.py --spec batch_spec.json
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from computronium.experiment.execution.batch import main  # ruff: ignore[module-import-not-at-top-of-file]

__all__ = ["main"]


if __name__ == "__main__":
    sys.exit(main())
