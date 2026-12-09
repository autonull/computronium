"""The campaign supervisor: "X hours" is a contract, in chunks.

One process cannot hold an eight-hour run in this session: a tool call is
capped at 600 s, and a restart kills a background job. The campaign runs in
chunks — each a separate process with a deadline — and the supervisor sums
the completed chunks' wall clock. The accounting is the completed chunks
only: a killed chunk's partial time is not counted. A chunk that dies in
under ``min_chunk_s`` is a defect and spends no budget; three in a row stop
the campaign. A chunk that ran longer was an interruption: it spends its
time and the next chunk resumes from the checkpoint.

The nine launch locks are the contract: one owner, an owned child, a
new-store preflight, the log beside the state, the schedule in the state,
the chunk built from that schedule, a poisoned timeout, an unbuffered
child, and a short failure that spends nothing.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - the supervisor owns one child
import time
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path
    from typing import TextIO

__all__ = [
    "CEILING_S",
    "DEFAULT_CHUNK_S",
    "LAUNCH_LOCKS",
    "MIN_CHUNK_S",
    "NO_WORK_EXIT",
    "TIMEOUT_EXIT",
    "CampaignBusyError",
    "CampaignConfig",
    "CampaignLock",
    "CampaignState",
    "Lock",
    "advance_job",
    "checkpoint",
    "cycle_jobs",
    "finish_cycle",
    "loop_cycle",
    "run_campaign",
    "salvage_cycle",
    "start_cycle",
    "write_checkpoint",
]

#: The default chunk: long enough to clear the short-failure threshold, short
#: enough that a killed restart loses little.
DEFAULT_CHUNK_S: Final = 540.0

#: A chunk shorter than this is the supervisor's defect, not a budget.
MIN_CHUNK_S: Final = 60.0
#: The consecutive defect chunks that stop the campaign.
MAX_FAILURES: Final = 3
#: The grace a chunk gets past its deadline to exit before it is killed.
GRACE_S: Final = 180.0
#: The ceiling one chunk's process may wait: a tool call caps at ten minutes.
CEILING_S: Final = 600.0
#: The grace a killed chunk gets between SIGTERM and SIGKILL.
KILL_GRACE_S: Final = 10.0
#: The exit code of a chunk killed at its deadline.
TIMEOUT_EXIT: Final = -9
#: The exit code of a chunk whose cycle spent no cell: the schedule is exhausted.
NO_WORK_EXIT: Final = 3
#: The file the supervisor's schedule and budget live in.
STATE_FILE: Final = "supervisor.json"
#: The file the child's next cycle lives in.
CHECKPOINT_FILE: Final = "checkpoint.json"
#: The file the supervisor's pid lives in.
OWNER_FILE: Final = "supervisor.pid"


@dataclass(frozen=True, slots=True)
class Lock:
    """One launch guarantee: its name, the promise and the mechanism."""

    name: str
    guarantee: str
    mechanism: str


#: The nine launch locks: a new launch path gets these before its first hour.
LAUNCH_LOCKS: Final[tuple[Lock, ...]] = (
    Lock("L1", "one owner", "supervisor.pid; a second owner is refused"),
    Lock(
        "L2",
        "the supervisor owns its child",
        "the child is killed on exit, deadline and signal",
    ),
    Lock(
        "L3", "a new campaign preflights itself", "an absent store's parent is writable"
    ),
    Lock(
        "L4",
        "the log lives beside the state",
        "the default log path derives from the state dir",
    ),
    Lock("L5", "the schedule is part of the state", "the resolved tasks are persisted"),
    Lock(
        "L6",
        "a chunk builds from the campaign's schedule",
        "the state's tasks are passed to the builder",
    ),
    Lock("L7", "a timeout is a poisoned cycle", "salvage_cycle skips the killed cycle"),
    Lock("L8", "the child speaks unbuffered", "PYTHONUNBUFFERED=1 in the child's env"),
    Lock(
        "L9",
        "a short failure spends no budget",
        "a failed chunk under min_chunk_s spends 0 s",
    ),
)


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
    schedule: tuple[tuple[str, str], ...] = ()
    stopped: str = ""
    updated_at: str = ""

    @property
    def budget_s(self) -> float:
        return self.hours * 3600.0

    @property
    def remaining_s(self) -> float:
        return max(0.0, self.budget_s - self.spent_s)

    @property
    def done(self) -> bool:
        return (
            self.remaining_s <= 0.0
            or self.failures >= MAX_FAILURES
            or bool(self.stopped)
        )

    def record(
        self, duration_s: float, *, ok: bool, timed_out: bool = False
    ) -> CampaignState:
        """Record one completed chunk: its wall clock and its outcome.

        A chunk that failed in under ``MIN_CHUNK_S`` is a defect: it spends
        no budget and counts a failure. A chunk killed at its deadline ran
        too long: it spends its time, counts a timeout, and its in-progress
        cycle is poisoned. A failed chunk that ran longer was an
        interruption: it spends its time and resets the failure run.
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
            schedule=_schedule(data.get("schedule")),
            stopped=str(data.get("stopped", "")),
            updated_at=str(data.get("updated_at", "")),
        )


def _schedule(data: object) -> tuple[tuple[str, str], ...]:
    """The persisted schedule: task/reason pairs, skipping a malformed row."""
    if not isinstance(data, list):
        return ()
    return tuple(
        (str(pair[0]), str(pair[1]))
        for pair in data
        if isinstance(pair, list) and len(pair) >= 2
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
                    "stop it before a second campaign starts"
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


def checkpoint(state_dir: Path) -> dict[str, Any]:
    """The loop's checkpoint: the current cycle and each cycle's status."""
    path = state_dir / CHECKPOINT_FILE
    if not path.exists():
        return {"cycle": 0, "cycle_status": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError, OSError:
        return {"cycle": 0, "cycle_status": {}}
    return data if isinstance(data, dict) else {"cycle": 0, "cycle_status": {}}


def write_checkpoint(state_dir: Path, data: dict[str, Any]) -> None:
    """Persist the loop's checkpoint before its next cycle starts."""
    path = state_dir / CHECKPOINT_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def loop_cycle(state_dir: Path) -> int:
    """The loop's next cycle, from its checkpoint."""
    try:
        return int(checkpoint(state_dir).get("cycle", 0))
    except TypeError, ValueError:
        return 0


def cycle_jobs(state_dir: Path) -> tuple[str, ...]:
    """The jobs the in-flight cycle finished: the chunk's resume point.

    A cycle is a list of jobs; a chunk is a clock. A chunk that ends
    between jobs leaves its cycle ``running`` and names the jobs it did,
    and the next chunk resumes the same cycle after them. A cycle whose
    entry names another cycle has not started; a closed cycle has no jobs.
    """
    data = checkpoint(state_dir)
    job = data.get("cycle_job")
    if not isinstance(job, dict) or job.get("cycle") != loop_cycle(state_dir):
        return ()
    jobs = job.get("jobs")
    return tuple(str(name) for name in jobs) if isinstance(jobs, list) else ()


def advance_job(state_dir: Path, cycle: int, name: str) -> None:
    """Record one finished job, so the next chunk starts after it.

    The job's cells are in the store; this names the job, not its
    evidence. A job whose checkpoint row is lost replays from the store
    and spends no cell it already measured.
    """
    data = checkpoint(state_dir)
    jobs: list[str] = []
    job = data.get("cycle_job")
    if isinstance(job, dict) and job.get("cycle") == cycle:
        jobs = [str(name) for name in job.get("jobs") or ()]
    data["cycle_job"] = {"cycle": cycle, "jobs": [*jobs, name]}
    write_checkpoint(state_dir, data)


def start_cycle(state_dir: Path) -> int:
    """Mark the current cycle in progress before its first job.

    A chunk killed in a cycle leaves it ``running``: the next chunk's
    salvage is what names it, not a silent resume of the same work. A
    cycle that ends on its chunk's clock keeps the jobs it finished, so
    the next chunk resumes it rather than skipping its work.
    """
    data = checkpoint(state_dir)
    cycle = loop_cycle(state_dir)
    statuses = data.get("cycle_status")
    if not isinstance(statuses, dict):
        statuses = {}
        data["cycle_status"] = statuses
    statuses[str(cycle)] = "running"
    job = data.get("cycle_job")
    if not isinstance(job, dict) or job.get("cycle") != cycle:
        data["cycle_job"] = {"cycle": cycle, "jobs": []}
    write_checkpoint(state_dir, data)
    return cycle


def finish_cycle(state_dir: Path, cycle: int, status: str = "done") -> None:
    """Close one cycle and hand the next chunk the next one.

    ``done`` spent evidence, ``repeat`` found nothing to measure (the
    schedule is exhausted), and ``skipped`` is the salvor's row. The
    closed cycle's jobs are forgotten: the next cycle starts at its own.
    """
    data = checkpoint(state_dir)
    statuses = data.get("cycle_status")
    if not isinstance(statuses, dict):
        statuses = {}
        data["cycle_status"] = statuses
    statuses[str(cycle)] = status
    data["cycle"] = cycle + 1
    data.pop("cycle_job", None)
    write_checkpoint(state_dir, data)


def salvage_cycle(state_dir: Path) -> int:
    """Advance past a poisoned cycle after a short or timed-out chunk.

    The checkpoint's in-progress cycle is the one that died before a minute
    or at its deadline: the next chunk resumes it and dies again. The
    salvage marks it ``skipped`` and starts the next cycle; the skip is a
    finding in the report, not a silent retry.
    """
    cycle = loop_cycle(state_dir)
    finish_cycle(state_dir, cycle, "skipped")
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
    deadline = min(chunk_s + grace_s, CEILING_S)
    try:
        return child.wait(timeout=deadline)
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
    schedule: tuple[tuple[str, str], ...] = ()
    log_path: Path | None = None
    cwd: Path | None = None
    min_chunk_s: float = MIN_CHUNK_S
    max_failures: int = MAX_FAILURES
    grace_s: float = GRACE_S
    kill_grace_s: float = KILL_GRACE_S


def _record_chunk(
    state: CampaignState, code: int, duration_s: float, config: CampaignConfig
) -> CampaignState:
    """One chunk's outcome: budget, timeout salvage, and the stop reason.

    A chunk killed at its deadline is as poisoned as a short one: the same
    expensive cycle would hang again on the next resume. A chunk with no
    work left ends the campaign; it is not a failure and not a retry.
    """
    ok = code in {0, NO_WORK_EXIT}
    timed_out = code == TIMEOUT_EXIT
    state = state.record(duration_s, ok=ok, timed_out=timed_out)
    if not ok and (timed_out or duration_s < config.min_chunk_s):
        salvage_cycle(config.state_dir)
    state = replace(state, last_cycle=loop_cycle(config.state_dir))
    if code == NO_WORK_EXIT and not state.stopped:
        state = replace(state, stopped="no work left")
    return state


def run_campaign(
    config: CampaignConfig,
    command: Callable[[float, Path, tuple[str, ...]], Sequence[str]],
    on_chunk: Callable[[CampaignState, float, bool], None] | None = None,
) -> CampaignState:
    """Run the campaign in chunks until its budget is spent.

    Args:
        config: The campaign's budget, chunk shape and state dir.
        command: Builds one chunk's command from its seconds, the state dir
            and the campaign's schedule (the state's, so a resume cannot
            drift onto another task set).
        on_chunk: Called after each chunk with the state, its seconds and ok.

    Returns:
        The final state.

    Raises:
        CampaignBusyError: Another supervisor owns the campaign.
    """
    state_path = config.state_dir.parent / STATE_FILE
    log = (
        config.log_path
        if config.log_path is not None
        else config.state_dir.parent / "chunks.log"
    )
    state = _load(state_path, config.hours)
    if not state.tasks:
        state = replace(
            state, tasks=config.tasks, schedule=config.schedule or state.schedule
        )
    elif not state.schedule:
        reasons = dict(config.schedule)
        if all(task in reasons for task in state.tasks):
            state = replace(
                state,
                schedule=tuple((task, reasons[task]) for task in state.tasks),
            )
    lock = CampaignLock(config.state_dir.parent / OWNER_FILE).acquire()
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
            state = _record_chunk(state, code, duration, config)
            _save(state_path, state)
            ok = code in {0, NO_WORK_EXIT}
            if on_chunk is not None:
                on_chunk(state, duration, ok)
            if state.stopped or state.failures >= config.max_failures:
                break
        return state
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        lock.release()
