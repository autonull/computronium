"""Execution: one training path, worker processes, failures as rows.

Workers call ``evaluate_cell`` from ``experiment.kernel`` — the one
training path. A crash, timeout or error is a result row, never an
exception across the pool; the worker is replaced and the batch stands.
"""

from __future__ import annotations

import atexit
import math
import multiprocessing as mp
import os
import shutil
import signal
import tempfile
import threading
import time
import weakref
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Final, Self

from computronium.measure.batch import ExperimentBatch, Result
from computronium.measure.systems import ruler_for

if TYPE_CHECKING:
    from pebble import ProcessPool

    from computronium.experiment.schema.coordinate import Coordinate, Schedule

__all__ = [
    "Job",
    "Pool",
    "StaleHeartbeatError",
    "cause_of",
    "execute_jobs",
    "expired_row",
    "is_cuda_context_error",
    "run_experiment",
    "starts_up",
]

#: The heartbeat interval: a long experiment writes one line while it runs.
HEARTBEAT_S: Final = 15.0
#: Missed beats after which a job is stale: no live child reaches it, so the
#: kill names a wedge rather than a slow cell.
STALE_BEATS: Final = 2
#: How long a worker may take to import the experiment's world once per lane.
_WARMUP_TIMEOUT_S: Final = 300.0
#: The signals an outside kill sends: SIGKILL (a scheduler or the OOM killer)
#: and SIGTERM. A worker that takes any other signal failed on its own.
_EXTERNAL_KILLS: Final[frozenset[int]] = frozenset({9, 15})
#: The sticky context: a worker whose CUDA context an earlier assert
#: poisoned reports this on every later experiment.
_STICKY_CONTEXT: Final = "Sticky error detected"
_ASSERT_PHRASE: Final = "device-side assert triggered"

#: What a device failure looks like when it reaches an experiment: the
#: instrument reports through messages, so this tuple is the one place
#: it is read. A machine failure is not a verdict about a system.
INSTRUMENT_TOKENS: Final[tuple[str, ...]] = (
    "CUBLAS_STATUS",
    "CUDNN_STATUS",
    "out of memory",
    "no CUDA-capable device",
    "driver shutting down",
    "Cannot re-initialize CUDA",
    _STICKY_CONTEXT,
)


def is_instrument_text(text: str) -> bool:
    """Whether a failure message names the machine, not the system."""
    return any(token in text for token in INSTRUMENT_TOKENS)


def is_cuda_context_error(text: str) -> bool:
    """Whether an error says its worker's CUDA context is gone."""
    return _ASSERT_PHRASE in text or _STICKY_CONTEXT in text


def cause_of(error: BaseException) -> str | None:
    """The instrument's cause when the failure is the device's, else ``None``."""
    import torch

    from computronium.experiment.schema.record import FailureCause

    if isinstance(error, torch.OutOfMemoryError | MemoryError) or is_instrument_text(
        str(error)
    ):
        return FailureCause.INSTRUMENT.value
    if _ASSERT_PHRASE in str(error):
        return FailureCause.RUNTIME_ERROR.value
    return None


@dataclass(frozen=True, slots=True)
class Job:
    """One declared experiment plus its execution limits (not its identity)."""

    coordinate: Coordinate
    schedule: Schedule
    timeout_s: float = 600.0
    threads: int = 1
    heartbeat_path: str | None = None

    @property
    def key(self) -> str:
        """The experiment key: system, task, seed and schedule, hashed."""
        return self.coordinate.measurement_key(self.schedule)


def _jsonable(value: object) -> object:
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, tuple | list):
        return [_jsonable(v) for v in value]
    if isinstance(value, int | float | str | bool) or value is None:
        return value
    return str(value)


def _start_heartbeat(
    path: str | None, interval: float = HEARTBEAT_S
) -> threading.Event | None:
    if not path:
        return None
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()

    def _write() -> None:
        # The file names the writer: the parent kills a stale beat by pid.
        target.write_text(f"{os.getpid()}", encoding="utf-8")

    def _beat() -> None:
        while not stop.wait(interval):
            try:
                _write()
            except OSError:
                return

    _write()
    threading.Thread(target=_beat, daemon=True).start()
    return stop


def _stop_heartbeat(stop: threading.Event | None, path: str | None) -> None:
    if stop is None or not path:
        return
    stop.set()
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        return


class StaleHeartbeatError(Exception):
    """A job whose beat thread stopped: the child is wedged, not slow."""

    def __init__(self, age_s: float) -> None:
        super().__init__(f"no heartbeat for {age_s:.1f} s")
        self.age_s = age_s


def _kill_from_beat(path: str | None) -> None:
    """Kill the process whose beat went stale; its own file names the pid."""
    if not path:
        return
    try:
        pid = int(Path(path).read_text(encoding="utf-8").split()[0])
    except OSError, ValueError, IndexError:
        return
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        return


def run_experiment(
    coordinate: Coordinate,
    schedule: Schedule,
    *,
    threads: int = 1,
    heartbeat_path: str | None = None,
    heartbeat_s: float = HEARTBEAT_S,
) -> Result:
    """Train one experiment and measure it; a failure is a row, not a traceback.

    This is the worker's only entry point. It imports the trainer lazily so
    the parent process does not pay torch's import for a report or a design.
    """
    import torch

    from computronium.experiment.kernel.evaluate import EvaluationError, evaluate_cell

    torch.set_num_threads(max(1, int(threads)))
    metric, direction, bar = ruler_for(schedule.task_id)
    base = {
        "key": coordinate.measurement_key(schedule),
        "system": coordinate.to_dict(),
        "system_hash": coordinate.cell_key(),
        "task": schedule.task_id,
        "seed": schedule.seed,
        "metric": metric,
        "direction": direction,
        "bar": bar,
        "conditions": dict(schedule.to_dict()),
    }
    stop = _start_heartbeat(heartbeat_path, heartbeat_s)
    started = time.monotonic()
    try:
        evaluation = evaluate_cell(coordinate, schedule)
    except EvaluationError as exc:
        epochs = exc.context.get("epochs_completed", 0)
        return Result(
            status="error",
            error=str(exc),
            cause=exc.cause,
            epochs_run=int(epochs) if isinstance(epochs, int) else 0,
            walltime_s=time.monotonic() - started,
            **base,  # type: ignore[arg-type]
        )
    except Exception as exc:  # ruff: ignore[blind-except] - one experiment must not kill the pool
        return Result(
            status="error",
            error=f"{type(exc).__name__}: {exc}",
            cause=cause_of(exc),
            walltime_s=time.monotonic() - started,
            **base,  # type: ignore[arg-type]
        )
    finally:
        _stop_heartbeat(stop, heartbeat_path)
    metrics = {
        str(name): float(value)
        for name, value in evaluation.metrics.items()
        if isinstance(value, int | float) and math.isfinite(float(value))
    }
    conditions = dict(schedule.to_dict())
    conditions["effective_params"] = _jsonable(dict(evaluation.params))
    return Result(
        status="ok",
        metrics=metrics,
        param_count=evaluation.param_count,
        walltime_s=evaluation.walltime_s,
        epochs_run=evaluation.epochs_completed,
        nonfinite=evaluation.nonfinite_metrics,
        curve=tuple(evaluation.convergence_curve or ()),
        **{**base, "conditions": conditions},  # type: ignore[arg-type]
    )


def starts_up(result: Result, coordinate: Coordinate) -> tuple[bool, tuple[str, ...]]:
    """Whether one result proves the system starts: composes, trains, moves.

    The check is a measurement at one seed over at least two epochs (the
    curve must show the loss move), scoring above the task's pass mark —
    unless the credit is declared error-blind, where a nonzero update is
    the whole check and chance-level accuracy is expected.
    """
    if result.status != "ok":
        return False, (result.error or result.status,)
    failures: list[str] = []
    loss = result.metrics.get("train_loss")
    if result.param_count <= 0 or loss is None or not math.isfinite(loss):
        failures.append("the experiment produced no finite train_loss or no parameters")
    curve = result.curve
    moved = len(curve) >= 2 and curve[0].get("train_loss") != curve[-1].get(
        "train_loss"
    )
    if not moved:
        failures.append(
            "the update did not move train_loss across 2 steps "
            "(a starts-up check needs a curve of at least two epochs)"
        )
    from computronium.core.system_trainer.spec import error_blind_credit

    try:
        error_blind = error_blind_credit(coordinate.credit)
    except Exception:  # ruff: ignore[blind-except] - an unreadable credit is not error-blind
        error_blind = False
    if not error_blind and result.bar is not None and not result.clears():
        failures.append("the experiment did not score above chance")
    return not failures, tuple(failures)


def _worker(payload: Mapping[str, object]) -> dict[str, object]:
    """One worker process: reconstruct, run, return the row as transport data."""
    from computronium.experiment.schema.coordinate import Coordinate, Schedule

    coordinate = Coordinate.from_dict(dict(payload["coordinate"]))  # type: ignore[arg-type]
    schedule = Schedule.from_dict(dict(payload["schedule"]))  # type: ignore[arg-type]
    result = run_experiment(
        coordinate,
        schedule,
        threads=int(payload.get("threads", 1)),  # type: ignore[arg-type]
        heartbeat_path=(
            None
            if payload.get("heartbeat_path") is None
            else str(payload["heartbeat_path"])
        ),
        heartbeat_s=float(payload.get("heartbeat_s", HEARTBEAT_S)),  # type: ignore[arg-type]
    )
    return result.to_dict()


def _import_worker_deps() -> bool:
    """Warm one worker: import exactly what :func:`run_experiment` imports."""
    import torch  # ruff: ignore[unused-import]

    from computronium.experiment.kernel.evaluate import evaluate_cell  # ruff: ignore[unused-import]
    from computronium.experiment.registry.task_registry import (  # ruff: ignore[unused-import]
        get_task_registry,
    )
    from computronium.experiment.schema.coordinate import Coordinate, Schedule  # ruff: ignore[unused-import]
    from computronium.measure.systems import ruler_for  # ruff: ignore[unused-import]

    return True


def expired_row(job: Job, elapsed_s: float, timeout_s: float, exc: Exception) -> Result:
    """One lost worker: a budget spent, an outside kill, or a crash."""
    from computronium.experiment.schema.record import FailureCause

    metric, direction, bar = ruler_for(job.schedule.task_id)
    base = {
        "key": job.key,
        "system": job.coordinate.to_dict(),
        "system_hash": job.coordinate.cell_key(),
        "task": job.schedule.task_id,
        "seed": job.schedule.seed,
        "metric": metric,
        "direction": direction,
        "bar": bar,
        "conditions": dict(job.schedule.to_dict()),
        "walltime_s": elapsed_s,
    }
    if elapsed_s >= timeout_s:
        return Result(
            status="timeout",
            error=f"no result within {timeout_s:g} s (worker lost after {elapsed_s:.0f}s)",
            **base,  # type: ignore[arg-type]
        )
    code = getattr(exc, "exitcode", None)
    if isinstance(code, int) and -code in _EXTERNAL_KILLS:
        return Result(
            status="error",
            error=f"{exc}: signal {-code} from outside",
            cause=FailureCause.INSTRUMENT.value,
            **base,  # type: ignore[arg-type]
        )
    return Result(
        status="crash",
        error=str(exc),
        **base,  # type: ignore[arg-type]
    )


class _FailedFuture:
    """A future already failed at schedule time: raises the stored error."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def result(self, timeout: float | None = None) -> object:
        raise self._exc


#: Pools with live workers, closed at interpreter exit.
_OPEN: Final = weakref.WeakSet()


def _close_open_pools() -> None:
    for pool in list(_OPEN):
        pool.close()


atexit.register(_close_open_pools)


class Pool:
    """Run jobs in worker processes, concurrent and isolated job by job.

    Workers are warm for the life of a :class:`Pool` instance: the first
    map imports the experiment's world in each worker — outside every
    job's watchdog — and later maps reuse those workers.
    """

    def __init__(
        self,
        workers: int = 1,
        timeout_s: float = 600.0,
        heartbeat_s: float = HEARTBEAT_S,
    ) -> None:
        self._workers = max(1, int(workers))
        self._timeout_s = float(timeout_s)
        self._heartbeat_s = float(heartbeat_s)
        # The parent reads the beat once per interval, so a stale beat is
        # visible two beats after the child stopped writing.
        self._poll_s = max(0.005, min(self._heartbeat_s, 1.0))
        self._pool: ProcessPool | None = None
        self._lock = threading.Lock()
        _OPEN.add(self)

    def close(self) -> None:
        """Stop the workers; a later ``map`` spawns a fresh, warm pool."""
        lock = getattr(self, "_lock", None)
        if lock is None:
            return
        with lock:
            pool, self._pool = self._pool, None
        if pool is not None:
            try:
                pool.stop()  # type: ignore[attr-defined]
                pool.join()  # type: ignore[attr-defined]
            except Exception:  # ruff: ignore[blind-except, try-except-pass] - closing must not raise
                pass

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def __del__(self) -> None:
        self.close()

    def map(self, jobs: Iterable[Job]) -> Iterator[Result]:
        """Yield one result per job, in completion order, never raising."""
        items = list(jobs)
        if not items:
            return
        yield from self._run(items)

    def run(self, job: Job) -> Result:
        """Run one job through the pool."""
        return next(self.map([job]))

    def _ensure_pool(self, jobs: list[Job]):
        from pebble import ProcessPool

        with self._lock:
            if self._pool is not None:
                return self._pool
            # Spawn, never fork: the parent holds torch threads, and a forked
            # worker inherits locks it can never release.
            workers = min(self._workers, len(jobs))
            pool = ProcessPool(max_workers=workers, context=mp.get_context("spawn"))
            self._pool = pool
            self._warm(pool, workers)
            return pool

    @staticmethod
    def _warm(pool, workers: int) -> None:
        """Import the experiment's world in every worker, once, outside any watchdog."""
        futures = []
        for _ in range(workers):
            try:
                futures.append(
                    pool.schedule(_import_worker_deps, timeout=_WARMUP_TIMEOUT_S)
                )
            except Exception:  # ruff: ignore[blind-except] - a broken import is a cell row, not a run
                break
        for future in futures:
            try:
                future.result(timeout=_WARMUP_TIMEOUT_S)
            except Exception:  # ruff: ignore[blind-except, try-except-continue] - a broken import is a row
                continue

    def _discard(self, pool) -> None:
        """Drop a pool: forget it under the lock, then stop it best-effort."""
        with self._lock:
            if self._pool is pool:
                self._pool = None
        try:
            pool.stop()  # type: ignore[attr-defined]
            pool.join()  # type: ignore[attr-defined]
        except Exception:  # ruff: ignore[blind-except, try-except-pass] - discarding must not raise
            pass

    @staticmethod
    def _heartbeat_age(job: Job) -> float | None:
        if not job.heartbeat_path:
            return None
        target = Path(job.heartbeat_path)
        try:
            return max(0.0, time.time() - target.stat().st_mtime)
        except OSError:
            return None

    def _await(self, future, job: Job) -> object:
        """The job's payload; raises :class:`StaleHeartbeatError` when its beat stops.

        A live child writes every ``HEARTBEAT_S``, so a beat older than
        ``STALE_BEATS`` intervals is a wedge: the parent kills it and the row
        says so, instead of the wall-clock watchdog cutting a live cell.
        """
        from concurrent.futures import TimeoutError as FutureTimeout

        stale_s = STALE_BEATS * self._heartbeat_s
        while True:
            try:
                return future.result(timeout=self._poll_s)
            except FutureTimeout:
                if future.done():
                    raise
                age = self._heartbeat_age(job)
                if age is None or age <= stale_s:
                    continue
                _kill_from_beat(job.heartbeat_path)
                raise StaleHeartbeatError(age) from None

    def _resolve(
        self, future, job: Job, elapsed_s: float, timeout_s: float
    ) -> tuple[Result, bool]:
        """One scheduled job's row; the flag says the pool itself broke."""
        from concurrent.futures import TimeoutError as FutureTimeout
        from concurrent.futures.process import BrokenProcessPool

        from pebble import ProcessExpired

        try:
            return Result.from_dict(self._await(future, job)), False  # type: ignore[arg-type]
        except StaleHeartbeatError as exc:
            metric, direction, bar = ruler_for(job.schedule.task_id)
            row = Result(
                key=job.key,
                system=job.coordinate.to_dict(),
                system_hash=job.coordinate.cell_key(),
                task=job.schedule.task_id,
                seed=job.schedule.seed,
                status="timeout",
                error=f"stale heartbeat: no beat for {exc.age_s:.1f} s",
                cause="stale heartbeat",
                metric=metric,
                direction=direction,
                bar=bar,
                conditions=dict(job.schedule.to_dict()),
                walltime_s=elapsed_s,
                heartbeat_age_s=exc.age_s,
            )
            return row, True
        except BrokenProcessPool:
            metric, direction, bar = ruler_for(job.schedule.task_id)
            return (
                Result(
                    key=job.key,
                    system=job.coordinate.to_dict(),
                    system_hash=job.coordinate.cell_key(),
                    task=job.schedule.task_id,
                    seed=job.schedule.seed,
                    status="error",
                    error=f"BrokenProcessPool: no worker survived for {job.key}",
                    metric=metric,
                    direction=direction,
                    bar=bar,
                    conditions=dict(job.schedule.to_dict()),
                ),
                True,
            )
        except FutureTimeout:
            metric, direction, bar = ruler_for(job.schedule.task_id)
            row = Result(
                key=job.key,
                system=job.coordinate.to_dict(),
                system_hash=job.coordinate.cell_key(),
                task=job.schedule.task_id,
                seed=job.schedule.seed,
                status="timeout",
                error=f"no result within {job.timeout_s:g} s",
                metric=metric,
                direction=direction,
                bar=bar,
                conditions=dict(job.schedule.to_dict()),
                walltime_s=elapsed_s,
                heartbeat_age_s=self._heartbeat_age(job),
            )
            return row, False
        except ProcessExpired as exc:
            row = expired_row(job, elapsed_s, timeout_s, exc)
            age = self._heartbeat_age(job)
            if age is not None and row.heartbeat_age_s is None:
                row = replace(row, heartbeat_age_s=age)
            return row, False
        except Exception as exc:  # ruff: ignore[blind-except] - a result row, not a crash
            metric, direction, bar = ruler_for(job.schedule.task_id)
            return (
                Result(
                    key=job.key,
                    system=job.coordinate.to_dict(),
                    system_hash=job.coordinate.cell_key(),
                    task=job.schedule.task_id,
                    seed=job.schedule.seed,
                    status="error",
                    error=f"{type(exc).__name__}: {exc}",
                    metric=metric,
                    direction=direction,
                    bar=bar,
                    conditions=dict(job.schedule.to_dict()),
                    walltime_s=elapsed_s,
                ),
                False,
            )

    def _run(self, jobs: list[Job]) -> Iterator[Result]:
        from concurrent.futures.process import BrokenProcessPool

        heartbeat_dir = Path(tempfile.mkdtemp(prefix="measure-hb-"))
        try:
            # Jobs are scheduled one worker-width at a time: a worker whose
            # CUDA context an assert poisoned is discarded at the chunk
            # boundary.
            for start in range(0, len(jobs), self._workers):
                chunk = [
                    replace(
                        job,
                        heartbeat_path=str(heartbeat_dir / f"{job.key}.hb")
                        if job.heartbeat_path is None
                        else job.heartbeat_path,
                    )
                    for job in jobs[start : start + self._workers]
                ]
                pool = self._ensure_pool(chunk)
                scheduled: list[tuple[object, Job]] = []
                submitted: list[float] = []
                broken = False
                for job in chunk:
                    submitted.append(time.monotonic())
                    payload = {
                        "coordinate": job.coordinate.to_dict(),
                        "schedule": job.schedule.to_dict(),
                        "threads": job.threads,
                        "heartbeat_path": job.heartbeat_path,
                        "heartbeat_s": self._heartbeat_s,
                    }
                    try:
                        future = pool.schedule(
                            _worker,
                            args=(payload,),
                            timeout=job.timeout_s or self._timeout_s,
                        )
                    except BrokenProcessPool, RuntimeError:
                        self._discard(pool)
                        pool = self._ensure_pool(chunk)
                        try:
                            future = pool.schedule(
                                _worker,
                                args=(payload,),
                                timeout=job.timeout_s or self._timeout_s,
                            )
                        except (BrokenProcessPool, RuntimeError) as exc:
                            broken = True
                            future = _FailedFuture(exc)
                    scheduled.append((future, job))
                poisoned = False
                for index, (future, job) in enumerate(scheduled):
                    result, pool_broke = self._resolve(
                        future,
                        job,
                        time.monotonic() - submitted[index],
                        job.timeout_s or self._timeout_s,
                    )
                    broken = broken or pool_broke
                    if result.error and is_cuda_context_error(result.error):
                        poisoned = True
                    yield result
                if broken or poisoned:
                    self._discard(pool)
        finally:
            shutil.rmtree(heartbeat_dir, ignore_errors=True)


def execute_jobs(
    batch: ExperimentBatch,
    jobs: Iterable[Job],
    *,
    workers: int = 1,
    timeout_for: Callable[[Job], float] | None = None,
) -> list[Result]:
    """Run the missing jobs into ``batch``; return the rows written.

    An ``ok`` row settles the key. A refusal settles it only while the live
    legality code refuses the same system: a refusal row from a retired rule
    is stale and the job is retried; a current refusal is not rewritten.
    Failures retry as new attempts. A refusal is written by the parent from
    the legality code — it spends no measurement.
    """
    from computronium.measure.systems import refusal_for

    ok = batch.ok_keys()
    refused = batch.refused_keys()
    written: list[Result] = []
    legal: list[Job] = []
    for job in jobs:
        if job.key in ok:
            continue
        refusal = refusal_for(
            job.coordinate, job.schedule.task_id, device=job.schedule.device
        )
        if refusal is not None:
            if job.key in refused:
                continue
            metric, direction, bar = ruler_for(job.schedule.task_id)
            row = Result(
                key=job.key,
                system=job.coordinate.to_dict(),
                system_hash=job.coordinate.cell_key(),
                task=job.schedule.task_id,
                seed=job.schedule.seed,
                status="refused",
                cause=refusal,
                error=refusal,
                metric=metric,
                direction=direction,
                bar=bar,
                conditions=dict(job.schedule.to_dict()),
            )
            attempt = batch.append(row)
            if attempt is not None:
                written.append(replace(row, attempt=attempt))
                refused.add(job.key)
            continue
        timeout_s = timeout_for(job) if timeout_for is not None else job.timeout_s
        legal.append(replace(job, timeout_s=timeout_s))
    if legal:
        with Pool(workers=workers) as pool:
            for result in pool.map(legal):
                attempt = batch.append(result)
                if attempt is not None:
                    written.append(replace(result, attempt=attempt))
    return written
