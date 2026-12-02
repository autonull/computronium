"""Run one batch cell under its pre-registered watchdog (TODO114/TODO115).

The batch runner is the one launch path for a confirmation, a rung-3 claim or
a Hyperband sweep. A spec is committed before the run: the pilot walltime
prices the watchdog, the gates decide whether the cell may launch, and the
poll interval is the runner's own clock, never the experiment's.

A long cell is silent unless it says otherwise. When the spec names a
progress file, the runner kills the launch when that file stops moving for
``heartbeat_multiplier`` cell prices, so a hung cell costs a heartbeat, not a
watchdog.

Spec JSON::

    {
      "name": "batch_ladder_confirm",
      "command": "uv run python scripts/probes/batch_ladder_confirm.py",
      "pilot_walltime_s": 120.0,
      "watchdog_multiplier": 2.0,
      "poll_interval_sec": 120,
      "kill_on_watchdog": true,
      "log_dir": "logs",
      "progress_file": "results/todo115/progress.jsonl",
      "heartbeat_multiplier": 3.0,
      "gates": ["tests/composition/test_legal_space_composes.py::..."]
    }

``command`` is a string (run through the shell) or an argv list. The runner
writes one log and one result JSON per launch, kills the whole process group
at the watchdog, and never re-runs a green gate.

Run::

    uv run python scripts/probes/batch_runner.py --spec batch_spec.json
    uv run python scripts/probes/batch_runner.py --spec batch_spec.json --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - the runner's contract is to launch a committed command
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Final, Literal

__all__ = ["BatchResult", "BatchSpec", "BatchStatus", "run_batch"]

ROOT: Final = Path(__file__).resolve().parents[3]
POLL_FLOOR_S: Final = 1.0
KILL_GRACE_S: Final = 5.0
DEFAULT_GATE_COMMAND: Final = (
    "uv",
    "run",
    "python",
    "-m",
    "pytest",
    "-q",
    "--no-header",
)

type BatchStatus = Literal[
    "dry-run", "gate-failed", "done", "killed", "stalled", "error"
]


@dataclass(frozen=True, slots=True)
class BatchSpec:
    """One batch cell: its command, its pilot price and its gates."""

    name: str
    command: str | tuple[str, ...]
    pilot_walltime_s: float
    watchdog_multiplier: float = 2.0
    poll_interval_sec: float = 120.0
    kill_on_watchdog: bool = True
    log_dir: str = "logs"
    gates: tuple[str, ...] = field(default_factory=tuple)
    gate_command: tuple[str, ...] = DEFAULT_GATE_COMMAND
    progress_file: str | None = None
    heartbeat_multiplier: float = 3.0

    @classmethod
    def load(cls, path: Path) -> BatchSpec:
        """Read a committed spec; a missing price is a declaration error."""
        data = json.loads(path.read_text(encoding="utf-8"))
        if "pilot_walltime_s" not in data:
            msg = (
                f"{path}: the spec declares no pilot_walltime_s; a watchdog "
                "is priced from a measured pilot, never guessed"
            )
            raise ValueError(msg)
        command = data["command"]
        if isinstance(command, list):
            command = tuple(str(part) for part in command)
        return cls(
            name=str(data["name"]),
            command=command,
            pilot_walltime_s=float(data["pilot_walltime_s"]),
            watchdog_multiplier=float(data.get("watchdog_multiplier", 2.0)),
            poll_interval_sec=float(data.get("poll_interval_sec", 120.0)),
            kill_on_watchdog=bool(data.get("kill_on_watchdog", True)),
            log_dir=str(data.get("log_dir", "logs")),
            gates=tuple(str(gate) for gate in data.get("gates", ())),
            gate_command=tuple(
                str(part) for part in data.get("gate_command", DEFAULT_GATE_COMMAND)
            ),
            progress_file=(
                None
                if data.get("progress_file") is None
                else str(data["progress_file"])
            ),
            heartbeat_multiplier=float(data.get("heartbeat_multiplier", 3.0)),
        )

    @property
    def watchdog_s(self) -> float:
        """The pre-registered kill time: the pilot's price times its multiple."""
        return self.pilot_walltime_s * self.watchdog_multiplier

    @property
    def heartbeat_s(self) -> float:
        """The silence a live cell may keep before it is killed."""
        return self.pilot_walltime_s * self.heartbeat_multiplier


@dataclass(frozen=True, slots=True)
class BatchResult:
    """One launch: its verdict, its walltime, its log and its gate."""

    name: str
    status: BatchStatus
    walltime_s: float
    watchdog_s: float
    log: str | None
    exit_code: int | None
    gate_ok: bool
    gate_log: str | None
    reason: str | None = None
    progress_lines: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _gate_log_path(spec: BatchSpec, root: Path, stamp: int) -> Path:
    return root / spec.log_dir / f"{spec.name}_gate_{stamp}.log"


def _run_gates(spec: BatchSpec, root: Path) -> tuple[bool, Path | None]:
    """Run the committed gates before the cell; a red gate spends nothing."""
    if not spec.gates:
        return True, None
    stamp = int(time.time())
    log_path = _gate_log_path(spec, root, stamp)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    command = [*spec.gate_command, *spec.gates]
    with log_path.open("w", encoding="utf-8") as log:
        completed = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv from a committed spec
            command,
            cwd=root,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=False,
        )
    return completed.returncode == 0, log_path


def _command(spec: BatchSpec) -> str | list[str]:
    return list(spec.command) if isinstance(spec.command, tuple) else spec.command


def _kill_group(process: subprocess.Popen[bytes]) -> None:
    """Kill the launch's whole group: a worker holding the device must die."""
    if process.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGTERM)
        process.wait(timeout=KILL_GRACE_S)
    except ProcessLookupError:
        return
    except subprocess.TimeoutExpired:
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        process.wait()


def _progress_path(spec: BatchSpec, root: Path) -> Path | None:
    return None if spec.progress_file is None else root / spec.progress_file


def _progress_age_s(path: Path) -> float:
    """Seconds since the progress file last moved; a missing file is fresh."""
    try:
        return max(0.0, time.time() - path.stat().st_mtime)
    except FileNotFoundError:
        return 0.0


def _count_lines(path: Path | None) -> int:
    if path is None:
        return 0
    try:
        with path.open(encoding="utf-8") as handle:
            return sum(1 for _ in handle)
    except FileNotFoundError:
        return 0


def _watch(
    process: subprocess.Popen[bytes],
    spec: BatchSpec,
    started: float,
    root: Path,
) -> tuple[BatchStatus, int | None, str | None]:
    """Poll the launch against its kill time and its heartbeat."""
    poll_s = max(spec.poll_interval_sec, POLL_FLOOR_S)
    progress = _progress_path(spec, root)
    while True:
        exit_code = process.poll()
        if exit_code is not None:
            return ("done", exit_code, None)
        elapsed = time.monotonic() - started
        if elapsed >= spec.watchdog_s:
            if spec.kill_on_watchdog:
                _kill_group(process)
                return (
                    "killed",
                    process.returncode,
                    f"watchdog {spec.watchdog_s:.1f}s exceeded",
                )
            process.wait()
            return ("done", process.returncode, None)
        if progress is not None:
            age = _progress_age_s(progress)
            if age >= spec.heartbeat_s:
                if spec.kill_on_watchdog:
                    _kill_group(process)
                    return (
                        "stalled",
                        process.returncode,
                        f"no progress for {age:.1f}s (limit {spec.heartbeat_s:.1f}s)",
                    )
                process.wait()
                return ("done", process.returncode, None)
        time.sleep(min(poll_s, max(spec.watchdog_s - elapsed, POLL_FLOOR_S)))


def run_batch(
    spec_path: Path, *, dry_run: bool = False, root: Path | None = None
) -> BatchResult:
    """Launch one batch cell after its gates, under its watchdog."""
    spec = BatchSpec.load(spec_path)
    base = ROOT if root is None else root
    if dry_run:
        return BatchResult(
            name=spec.name,
            status="dry-run",
            walltime_s=0.0,
            watchdog_s=spec.watchdog_s,
            log=None,
            exit_code=None,
            gate_ok=True,
            gate_log=None,
            progress_lines=_count_lines(_progress_path(spec, base)),
        )
    gate_ok, gate_log = _run_gates(spec, base)
    if not gate_ok:
        return BatchResult(
            name=spec.name,
            status="gate-failed",
            walltime_s=0.0,
            watchdog_s=spec.watchdog_s,
            log=None,
            exit_code=None,
            gate_ok=False,
            gate_log=None if gate_log is None else str(gate_log),
        )
    stamp = int(time.time())
    log_path = base / spec.log_dir / f"{spec.name}_{stamp}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with log_path.open("wb") as log:
        process = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - argv from a committed spec
            _command(spec),
            cwd=base,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            shell=isinstance(spec.command, str),
        )
        status, exit_code, reason = _watch(process, spec, started, base)
    result = BatchResult(
        name=spec.name,
        status=status,
        walltime_s=time.monotonic() - started,
        watchdog_s=spec.watchdog_s,
        log=str(log_path),
        exit_code=exit_code,
        gate_ok=True,
        gate_log=None if gate_log is None else str(gate_log),
        reason=reason,
        progress_lines=_count_lines(_progress_path(spec, base)),
    )
    _write_result(result, spec, base)
    return result


def _write_result(result: BatchResult, spec: BatchSpec, root: Path) -> None:
    path = root / spec.log_dir / f"{spec.name}_result.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result.to_dict(), indent=2), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    result = run_batch(args.spec, dry_run=args.dry_run)
    print(json.dumps(result.to_dict(), indent=2))
    return 0 if result.status in {"done", "dry-run"} else 1


if __name__ == "__main__":
    sys.exit(main())
