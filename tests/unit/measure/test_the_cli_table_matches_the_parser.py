"""The CLI table is read from the parser's one home, so the two cannot drift.

``COMMAND_HELP`` is the table the README renders and the help text the
parser offers; its keys are the parser's subcommands, in declaration order.
"""

from __future__ import annotations

import argparse

from computronium.measure.cli import COMMAND_HELP, COMMANDS, _parser


def test_the_cli_table_matches_the_parser() -> None:
    parser = _parser()
    subparsers = next(
        action
        for action in parser._actions
        if isinstance(action, argparse._SubParsersAction)
    )
    assert set(COMMAND_HELP) == set(subparsers.choices)
    assert tuple(COMMAND_HELP) == COMMANDS
    assert all(COMMAND_HELP.values())
