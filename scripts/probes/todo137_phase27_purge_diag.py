"""TODO137 Phase 27 diag: dead ``KernelConfig.extra`` writes.

``kernel_config_of`` threads fourteen keys into ``extra``; literal
reads across the acceleration package (including helper call sites
like ``_cfg_float(config, "learning_rate", ...)``) cover only six:
``learning_rate``, ``momentum``, ``beta``, ``max_steps``,
``train_biases``, ``grad_clip``. The geometry keys (``input_dim``,
``output_dim``, ``hidden_dim``, ``num_layers``,
``neurons_per_tile``, ``tiles_per_layer``) have no reader — dims
come from the bound geometry since the bound-only purge (P11) —
and ``world_size``/``rank`` are written nowhere else and read
nowhere at all. After: ``extra`` carries exactly the read keys.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACC = ROOT / "computronium/acceleration"
KEYS = (
    "input_dim",
    "output_dim",
    "hidden_dim",
    "num_layers",
    "learning_rate",
    "momentum",
    "beta",
    "max_steps",
    "neurons_per_tile",
    "tiles_per_layer",
    "train_biases",
    "grad_clip",
    "world_size",
    "rank",
)


def main() -> None:
    files = {f: f.read_text() for f in sorted(ACC.glob("*.py"))}
    for key in KEYS:
        pat = re.compile(rf'["\']{key}["\']')
        hits = []
        for f, text in files.items():
            for i, line in enumerate(text.splitlines(), 1):
                if pat.search(line) and not (
                    f.name == "coordinate.py" and f'"{key}":' in line
                ):
                    hits.append(f"{f.name}:{i}")
        print(f"{key}: {len(hits)} accel reads {hits[:3]}")


if __name__ == "__main__":
    main()
