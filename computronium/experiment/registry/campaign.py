"""The campaign supervisor: "X hours" is a contract, in chunks.

One process cannot hold an eight-hour run in this session: a tool call is
capped at 600 s, and a restart kills a background job. The loop's checkpoint
resumes the next cycle, so the campaign runs in chunks — each a separate
process with a deadline — and the supervisor sums the chunks' wall clock.

The accounting is the completed chunks only. A killed chunk's partial time is
not counted: the checkpoint preserves cycles, not clock. A chunk that dies in
under ``min_chunk_s`` is a defect and spends no budget; three in a row stop
the campaign. A chunk that ran longer was an interruption: it spends its time
and the next chunk resumes from the checkpoint.

One owner: the state's ``supervisor.pid`` holds the running supervisor's pid,
and a second supervisor refuses to start while that pid is alive. The
supervisor owns its child: it kills the chunk on exit, on a deadline and on
its own signal, so no orphan holds the store's lock.

The task schedule is part of the state: the campaign resolves it once (from
the atlas, or from the caller's list) and every chunk runs that same
schedule, so a resume cannot drift onto another task set.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - the supervisor owns one child
import time
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path
    from typing import TextIO

__all__ = [
    "MIN_CHUNK_S",
    "TIMEOUT_EXIT",
    "CampaignBusyError",
    "CampaignConfig",
    "CampaignLock",
    "CampaignState",
    "loop_cycle",
    "run_campaign",
    "salvage_cycle",
]

#: A chunk shorter than this is the supervisor's defect, not a budget.
MIN_CHUNK_S: Final = 60.0
#: The consecutive defect chunks that stop the campaign.
MAX_FAILURES: Final = 3
#: The grace a chunk gets past its deadline to exit before it is killed.
GRACE_S: Final = 180.0
#: The grace a killed chunk gets between SIGTERM and SIGKILL.
KILL_GRACE_S: Final = 10.0
#: The exit code of a chunk killed at its deadline.
TIMEOUT_EXIT: Final = -9


class CampaignBusyError(RuntimeError):
    """Another supervisor owns this campaign's state."""


@dataclass(frozen=True, slots=True)
class CampaignState:
    """The campaign's persisted budget: what the completed chunks spent."""

    hours: float
    spent_s: float = 0.0
    chunks: int = 0
    failures: int = 0
    timeouts: int = 0
    last_cycle: int = 0
    tasks: tuple[str, ...] = ()
    updated_at: str = ""

    @property
    def budget_s(self) -> float:
        return self.hours * 3600.0

    @property
    def remaining_s(self) -> float:
        return max(0.0, self.budget_s - self.spent_s)

    @property
    def done(self) -> bool:
        return self.remaining_s <= 0.0 or self.failures >= MAX_FAILURES

    def record(
        self, duration_s: float, *, ok: bool, timed_out: bool = False
    ) -> CampaignState:
        """Record one completed chunk: its wall clock and its outcome.

        A chunk that failed in under ``MIN_CHUNK_S`` is a defect: it spends
        no budget and counts a failure. A chunk killed at its deadline ran
        too long: it spends its time, counts a timeout, and its in-progress
        cycle is poisoned. A failed chunk that ran longer was an interruption
        (a restart): it spends its time and resets the failure run, because
        the next chunk resumes from the checkpoint.
        """
        short = not ok and duration_s < MIN_CHUNK_S
        return replace(
            self,
            spent_s=self.spent_s + (0.0 if short else duration_s),
            chunks=self.chunks + 1,
            failures=self.failures + 1 if short else 0,
            timeouts=self.timeouts + 1 if timed_out else self.timeouts,
            updated_at=datetime.now(UTC).isoformat(),
        )

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> CampaignState:
        return cls(
            hours=float(data.get("hours", 8.0)),  # type: ignore[arg-type]
            spent_s=float(data.get("spent_s", 0.0)),  # type: ignore[arg-type]
            chunks=int(data.get("chunks", 0)),  # type: ignore[arg-type]
            failures=int(data.get("failures", 0)),  # type: ignore[arg-type]
            timeouts=int(data.get("timeouts", 0)),  # type: ignore[arg-type]
            last_cycle=int(data.get("last_cycle", 0)),  # type: ignore[arg-type]
            tasks=tuple(str(task) for task in data.get("tasks") or ()),  # type: ignore[union-attr]
            updated_at=str(data.get("updated_at", "")),
        )


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


@dataclass(frozen=True, slots=True)
class CampaignLock:
    """The campaign's one owner: the supervisor's pid beside its state."""

    path: Path
    pid: int = field(default=0, compare=False)
    acquired: bool = field(default=False, compare=False)

    def acquire(self) -> CampaignLock:
        """Take the lock, or refuse while its owner is alive.

        Raises:
            CampaignBusyError: Another supervisor owns the campaign.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            handle = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            owner = self._owner()
            if owner and _alive(owner):
                msg = (
                    f"supervisor {owner} owns {self.path.parent}; "
                    f"stop it before a second campaign starts"
                )
                raise CampaignBusyError(msg) from None
            self.path.unlink(missing_ok=True)
            handle = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(handle, str(os.getpid()).encode())
        os.close(handle)
        return replace(self, pid=os.getpid(), acquired=True)

    def _owner(self) -> int:
        try:
            return int(self.path.read_text(encoding="utf-8").strip() or 0)
        except OSError, ValueError:
            return 0

    def release(self) -> None:
        if self.acquired and self._owner() == self.pid:
            self.path.unlink(missing_ok=True)


def _load(path: Path, hours: float) -> CampaignState:
    if not path.exists():
        return CampaignState(hours=hours)
    return CampaignState.from_dict(json.loads(path.read_text(encoding="utf-8")))


def _save(path: Path, state: CampaignState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state.to_dict(), indent=2), encoding="utf-8")


def loop_cycle(state_dir: Path) -> int:
    """The loop's last completed cycle, from its checkpoint."""
    path = state_dir / "checkpoint.json"
    if not path.exists():
        return 0
    try:
        return int(json.loads(path.read_text(encoding="utf-8")).get("cycle", 0))
    except json.JSONDecodeError, TypeError, ValueError:
        return 0


def salvage_cycle(state_dir: Path) -> int:
    """Advance past a poisoned cycle after a short failed chunk.

    The checkpoint's in-progress cycle is the one that died before a minute:
    the next chunk resumes it and dies again. The salvage marks it
    ``skipped`` and starts the next cycle; the skip is a finding in the
    report, not a silent retry.
    """
    path = state_dir / "checkpoint.json"
    if not path.exists():
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError, OSError:
        return 0
    cycle = int(data.get("cycle", 0))
    data.setdefault("cycle_status", {})[str(cycle)] = "skipped"
    data["cycle"] = cycle + 1
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return cycle


def _exec(
    command: Sequence[str],
    log: TextIO,
    *,
    cwd: Path | None,
    chunk_s: float,
    grace_s: float,
    kill_grace_s: float,
) -> int:
    """Run the child to its deadline, then terminate it: no orphan survives."""
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    child = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - our command
        list(command),
        cwd=None if cwd is None else str(cwd),
        stdout=log,
        stderr=subprocess.STDOUT,
        env=env,
        start_new_session=True,
    )
    try:
        return child.wait(timeout=chunk_s + grace_s)
    except subprocess.TimeoutExpired:
        child.terminate()
        try:
            child.wait(timeout=kill_grace_s)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        return TIMEOUT_EXIT


@dataclass(frozen=True, slots=True)
class CampaignConfig:
    """One campaign's declared contract: its budget and its chunk's shape."""

    state_dir: Path
    hours: float
    chunk_s: float
    tasks: tuple[str, ...] = ()
    log_path: Path | None = None
    cwd: Path | None = None
    min_chunk_s: float = MIN_CHUNK_S
    max_failures: int = MAX_FAILURES
    grace_s: float = GRACE_S
    kill_grace_s: float = KILL_GRACE_S


def run_campaign(
    config: CampaignConfig,
    command: Callable[[float, Path, tuple[str, ...]], Sequence[str]],
    on_chunk: Callable[[CampaignState, float, bool], None] | None = None,
) -> CampaignState:
    """Run the campaign in chunks until its budget is spent.

    Args:
        config: The campaign's budget, chunk shape and state dir.
        command: Builds one chunk's command from its seconds, the state dir and
            the campaign's schedule (the state's, so a resume cannot drift).
        on_chunk: Called after each chunk with the state, its seconds and ok.

    Returns:
        The final state.

    Raises:
        CampaignBusyError: Another supervisor owns the campaign.
    """
    state_path = config.state_dir.parent / "supervisor.json"
    log = (
        config.log_path
        if config.log_path is not None
        else config.state_dir.parent / "chunks.log"
    )
    state = _load(state_path, config.hours)
    if not state.tasks:
        state = replace(state, tasks=config.tasks)
    lock = CampaignLock(config.state_dir.parent / "supervisor.pid").acquire()
    stop = {"now": False}

    def _on_signal(_signum: int, _frame: object) -> None:
        stop["now"] = True

    previous = {
        sig: signal.signal(sig, _on_signal) for sig in (signal.SIGTERM, signal.SIGINT)
    }
    log.parent.mkdir(parents=True, exist_ok=True)
    try:
        while not state.done and not stop["now"]:
            chunk = min(config.chunk_s, state.remaining_s)
            started = time.monotonic()
            with log.open("a", encoding="utf-8") as handle:
                handle.write(
                    f"--- chunk {state.chunks + 1} at "
                    f"{datetime.now(UTC).isoformat()} ({chunk / 60:.0f} min)\n"
                )
                handle.flush()
                code = _exec(
                    command(chunk, config.state_dir, state.tasks),
                    handle,
                    cwd=config.cwd,
                    chunk_s=chunk,
                    grace_s=config.grace_s,
                    kill_grace_s=config.kill_grace_s,
                )
            duration = time.monotonic() - started
            ok = code == 0
            timed_out = code == TIMEOUT_EXIT
            state = state.record(duration, ok=ok, timed_out=timed_out)
            # A chunk killed at its deadline is as poisoned as a short one:
            # the same expensive cycle would hang again on the next resume.
            if not ok and (timed_out or duration < config.min_chunk_s):
                salvage_cycle(config.state_dir)
            state = replace(state, last_cycle=loop_cycle(config.state_dir))
            _save(state_path, state)
            if on_chunk is not None:
                on_chunk(state, duration, ok)
            if state.failures >= config.max_failures:
                break
        return state
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        lock.release()
