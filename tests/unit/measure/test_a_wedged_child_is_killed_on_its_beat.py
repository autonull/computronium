"""Lock: the runner kills a wedged child and lets a beating one finish.

The heartbeat is written by a thread in the child, so its age is the only
evidence the parent has about whether the child is alive or wedged. A beat
older than two intervals is a wedge: the parent kills the process the file
names and writes a timeout row that says why. A child that keeps beating is
never killed, however long its cell runs — the wall-clock watchdog still
caps it.

The children here are real processes and the kills are real signals; the
future is a stand-in, because the question is the kill rule, not a run.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from typing import TYPE_CHECKING

import pytest

from computronium.experiment.schema.coordinate import DEFAULT_AXES, Coordinate
from computronium.measure.batch import Result
from computronium.measure.loop import _schedule_for
from computronium.measure.runner import Job, Pool, StaleHeartbeatError

if TYPE_CHECKING:
    from pathlib import Path

_BEAT_S = 0.02


class _Future:
    """A future that answers after ``polls`` polls, or times out after them."""

    def __init__(self, payload: dict[str, object] | None, polls: int = 3) -> None:
        self._payload = payload
        self._left = polls
        self._finished = False

    def result(self, timeout: float | None = None) -> dict[str, object]:
        time.sleep(timeout or 0.0)
        if self._left > 0:
            self._left -= 1
            raise TimeoutError("no result yet")
        self._finished = True
        if self._payload is None:
            raise TimeoutError("Task timeout")
        return self._payload

    def done(self) -> bool:
        return self._finished


def _coordinate() -> Coordinate:
    return Coordinate(**DEFAULT_AXES, params={})


def _job(beat: Path) -> Job:
    return Job(
        coordinate=_coordinate(),
        schedule=_schedule_for("confirm", "xor", 0, "cpu"),
        heartbeat_path=str(beat),
    )


def _child() -> subprocess.Popen[bytes]:
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])


def _ago(path: Path, seconds: float) -> None:
    stamp = time.time() - seconds
    os.utime(path, (stamp, stamp))


def _stop(child: subprocess.Popen[bytes]) -> None:
    if child.poll() is None:
        child.kill()
    child.wait(timeout=10)


def test_a_stale_beat_is_killed(tmp_path: Path) -> None:
    """A child that stops beating is killed on its own file's pid."""
    beat = tmp_path / "wedged.hb"
    child = _child()
    beat.write_text(str(child.pid), encoding="utf-8")
    _ago(beat, 10.0)
    pool = Pool(workers=1, heartbeat_s=_BEAT_S)
    try:
        with pytest.raises(StaleHeartbeatError):
            pool._await(_Future(None, polls=1), _job(beat))
    finally:
        pool.close()
    assert child.wait(timeout=10) == -9, "the wedged child was not killed"


def test_a_beating_child_is_not_killed(tmp_path: Path) -> None:
    """A slow child that keeps beating finishes: the beat is not a budget."""
    beat = tmp_path / "beating.hb"
    child = _child()
    beat.write_text(str(child.pid), encoding="utf-8")
    stop = threading.Event()

    def _beat() -> None:
        while not stop.wait(_BEAT_S / 2):
            beat.write_text(str(child.pid), encoding="utf-8")

    threading.Thread(target=_beat, daemon=True).start()
    payload = Result(
        key="k",
        system=_coordinate().to_dict(),
        system_hash=_coordinate().cell_key(),
        task="xor",
        seed=0,
        status="ok",
        metric="val_acc",
        metrics={"val_acc": 0.9},
        bar=0.5,
    ).to_dict()
    pool = Pool(workers=1, heartbeat_s=_BEAT_S)
    try:
        assert pool._await(_Future(payload, polls=8), _job(beat)) == payload
    finally:
        stop.set()
        pool.close()
    assert child.poll() is None, "a beating child was killed"
    _stop(child)


def test_the_timeout_row_names_the_stale_cause(tmp_path: Path) -> None:
    """The row carries the age and the cause, not "no result within"."""
    beat = tmp_path / "wedged.hb"
    child = _child()
    beat.write_text(str(child.pid), encoding="utf-8")
    _ago(beat, 10.0)
    pool = Pool(workers=1, heartbeat_s=_BEAT_S)
    try:
        row, pool_broke = pool._resolve(_Future(None, polls=1), _job(beat), 1.0, 600.0)
    finally:
        pool.close()
        _stop(child)
    assert row.status == "timeout"
    assert row.cause == "stale heartbeat"
    assert row.heartbeat_age_s is not None
    assert row.heartbeat_age_s >= 9.0
    assert "stale heartbeat" in (row.error or "")
    assert pool_broke, "the pool lost a worker and must be replaced"


def test_a_job_without_a_beat_file_is_never_stale(tmp_path: Path) -> None:
    """No beat to read is no evidence of a wedge: the watchdog decides."""
    beat = tmp_path / "never-written.hb"
    pool = Pool(workers=1, heartbeat_s=_BEAT_S)
    try:
        with pytest.raises(TimeoutError):
            pool._await(_Future(None, polls=2), _job(beat))
    finally:
        pool.close()
    assert not beat.exists()
