"""One supervisor: a second is refused while the first lives.

The supervised child is killed at its deadline; output is unbuffered
and a normal exit leaves no orphan. A fake child runs in well under a
second.
"""

from __future__ import annotations

import sys
import time
from typing import TYPE_CHECKING

import pytest

from computronium.measure.loop import SecondSupervisorError, Supervisor, run_loop

if TYPE_CHECKING:
    from pathlib import Path


def test_a_second_supervisor_is_refused_while_the_first_lives(tmp_path: Path) -> None:
    first = Supervisor(tmp_path)
    first.acquire()
    try:
        with pytest.raises(SecondSupervisorError, match="second supervisor is refused"):
            Supervisor(tmp_path).acquire()
        with pytest.raises(SecondSupervisorError):
            run_loop(
                results_dir=tmp_path, budget_results=1, tasks=["xor"], device="cpu"
            )
    finally:
        first.release()

    Supervisor(tmp_path).acquire().release()


@pytest.mark.timeout(120)
def test_a_fake_child_runs_and_a_sleeping_child_is_killed(tmp_path: Path) -> None:
    supervisor = Supervisor(tmp_path)

    started = time.monotonic()
    assert (
        supervisor.run_child([sys.executable, "-c", "print('child')"], deadline_s=10)
        == 0
    )
    assert time.monotonic() - started < 10

    started = time.monotonic()
    rc = supervisor.run_child(
        [sys.executable, "-c", "import time; time.sleep(30)"], deadline_s=0.3
    )
    assert rc != 0
    assert time.monotonic() - started < 10
