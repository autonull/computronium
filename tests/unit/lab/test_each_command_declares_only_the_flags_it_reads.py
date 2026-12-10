"""Lock R5 (TODO128): each ``comp`` command accepts only the flags it reads.

The shared 45-flag parser is deleted. Each subparser declares the common
``LabConfig`` overrides plus its own flags — the one table in
``computronium/lab/cli.py`` — and the committed capability freeze records
exactly those dests per command. A planted extra flag (``--trials`` where a
command has no search, ``--class`` where there is no fix lane, the deleted
``--key`` anywhere) is refused by argparse before any handler runs.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from computronium.lab import cli

FREEZE = Path(__file__).resolve().parents[3] / "configs/lab/capability.json"


def _parser_dests() -> dict[str, list[str]]:
    parser = cli._parser()
    subparsers = next(
        action
        for action in parser._actions
        if isinstance(action, argparse._SubParsersAction)
    )
    return {
        name: sorted(action.dest for action in sub._actions if action.dest != "help")
        for name, sub in subparsers.choices.items()
    }


def test_each_commands_accepted_flags_equal_its_declared_actions() -> None:
    freeze = json.loads(FREEZE.read_text(encoding="utf-8"))["comp_flags"]
    assert _parser_dests() == freeze


def test_trials_and_class_live_only_on_the_commands_that_read_them() -> None:
    dests = _parser_dests()
    assert "trials" in dests["search"]
    assert all(
        "trials" not in flags for name, flags in dests.items() if name != "search"
    )
    assert "fix_class" in dests["round"]
    assert all(
        "fix_class" not in flags for name, flags in dests.items() if name != "round"
    )
    assert all("key" not in flags for flags in dests.values())


@pytest.mark.parametrize(
    ("command", "extra"),
    [
        ("probe", ["--trials", "3"]),
        ("probe", ["--class", "instrument"]),
        ("status", ["--key", "x"]),
        ("star", ["--knob", "update.step_size:1e-4:1e-1"]),
        ("doctor", ["--json"]),
        ("server", ["--mcp"]),
        ("update", ["--serve"]),
    ],
)
def test_a_planted_extra_flag_fails(command: str, extra: list[str]) -> None:
    with pytest.raises(SystemExit):
        cli._parser().parse_args([command, *extra])


def test_help_lists_only_what_the_command_reads() -> None:
    parser = cli._parser()
    args = parser.parse_args(["search", "--trials", "24"])
    assert args.command == "search"
    assert args.trials == 24
    args = parser.parse_args(["round", "--lane", "fix", "--class", "instrument"])
    assert args.fix_class == "instrument"
