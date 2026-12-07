"""Lock: a declaration is the run — nothing it says is silently dropped.

Measured 2026-12-07: a campaign file's ``"tasks"`` was dropped by the model
(no such field, no error) and the campaign ran its default list instead. The
same class of defect names the subject twice: ``task`` and ``tasks`` must
agree, and an omitted ``task`` follows ``tasks[0]`` rather than the default.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from computronium.lab.config import LabConfig


def test_an_unknown_key_is_refused() -> None:
    with pytest.raises(ValidationError):
        LabConfig.model_validate({"task": "xor", "taskz": "typo"})


def test_tasks_accepts_a_comma_list_and_a_list() -> None:
    assert LabConfig(tasks="a,b").tasks == ["a", "b"]
    assert LabConfig(tasks=["a", "b"]).tasks == ["a", "b"]


def test_an_omitted_task_follows_the_first_subject() -> None:
    assert LabConfig(tasks=["digits", "xor"]).task == "digits"


def test_a_disagreeing_task_is_refused() -> None:
    with pytest.raises(ValidationError, match="not in tasks"):
        LabConfig(task="xor", tasks=["digits"])


def test_an_agreeing_task_is_kept() -> None:
    assert LabConfig(task="xor", tasks=["xor", "digits"]).task == "xor"


def test_a_single_task_run_names_no_list() -> None:
    config = LabConfig(task="digits")
    assert config.tasks == []
    assert config.task == "digits"
