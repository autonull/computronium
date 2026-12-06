"""Computronium CLI dispatcher (``comp``).

Single public command surface over the Kernel and Library adapters. Every top-level
command maps to one module ``main``; the console-script table in
``pyproject.toml`` points at this entry point so the public API boundary stays
one place.

Usage::

        comp <command> [args]

    where ``command`` is a parity/repro/validate/benchmark adapter or one of
    the kernel surface's own subcommands (``run``, ``report``, ``export``,
    ``conformance``, ``status``), promoted to the top level so a run is one
    command rather than two.
"""

from __future__ import annotations

import argparse
import difflib
import sys
import warnings
from importlib import metadata
from typing import TYPE_CHECKING

# Surface hints from SystemConfig validation are advisory: they describe a
# legal-but-suboptimal combination and are repeated on every construction. Only
# those three messages are muted; every other warning stays visible.
_INFORMATIONAL_WARNING_PATTERNS = (
    r"^PC-ALM beta mismatch:",
    r"^Diffusion dynamics \(Langevin\) with substrate",
    r"^update_type=.* per-element-displacement",
)
for _pattern in _INFORMATIONAL_WARNING_PATTERNS:
    warnings.filterwarnings("ignore", message=_pattern, category=UserWarning)

# torch-geometric script-compiles its reader at import time, which Python 3.14
# flags once per process. The call is the library's, not ours, and every
# `comp` command would otherwise start with it.
warnings.filterwarnings(
    "ignore",
    message=r"^`torch\.jit\.script` is not supported in Python 3\.14\+",
    category=FutureWarning,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

_SURFACE = "computronium.experiment.surface.cli"


def _version() -> str:
    """The installed distribution version, or ``"unknown"`` from a source tree."""
    try:
        return metadata.version("computronium")
    except metadata.PackageNotFoundError:
        return "unknown"


def _version_parser() -> argparse.ArgumentParser:
    """The version command's own parser, so `comp version --help` answers."""
    return argparse.ArgumentParser(
        prog="comp version",
        description="Show the installed Computronium distribution's version.",
    )


def _print_version(argv: Sequence[str] | None = None) -> int:
    """Print the console script's version, one line, for scripts and bindings."""
    _version_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    print(f"computronium {_version()}")
    return 0


# command -> (module, attribute, argv prefix). Resolved lazily to keep the
# import graph shallow: the dispatcher itself must not drag in the zoo/execution
# layer. The surface's own subcommands are promoted with their name as the
# prefix, so ``comp run`` and ``comp run run`` reach the same parser and there
# is no second command tree to keep in step.
_SUBCOMMANDS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "demo": (_SURFACE, "main", ("demo",)),
    "test": (_SURFACE, "main", ("test",)),
    "run": (_SURFACE, "main", ("run",)),
    "report": (_SURFACE, "main", ("report",)),
    "export": (_SURFACE, "main", ("export",)),
    "import": (_SURFACE, "main", ("import",)),
    "conformance": (_SURFACE, "main", ("conformance",)),
    "status": (_SURFACE, "main", ("status",)),
    "gallery": (_SURFACE, "main", ("gallery",)),
    "hypothesis-campaign": (_SURFACE, "main", ("hypothesis-campaign",)),
    "stability-plasticity": (_SURFACE, "main", ("stability-plasticity",)),
    "frozen-theta-psi": (_SURFACE, "main", ("frozen-theta-psi",)),
    "parity": ("computronium.cli.parity", "main", ()),
    "repro": (_SURFACE, "main", ("repro",)),
    "validate": ("computronium.cli.validate", "main", ()),
    "joint-validate": ("computronium.cli.joint_validate", "main", ()),
    "benchmark": ("computronium.cli.benchmark", "main", ()),
    "stats": (_SURFACE, "main", ("stats",)),
    "pareto": (_SURFACE, "main", ("pareto",)),
    "diff": (_SURFACE, "main", ("diff",)),
    "campaign": (_SURFACE, "main", ("campaign",)),
    "loop": (_SURFACE, "main", ("loop",)),
    "baseline": (_SURFACE, "main", ("baseline",)),
    "coverage": (_SURFACE, "main", ("coverage",)),
    "ladder": (_SURFACE, "main", ("ladder",)),
    "gate": (_SURFACE, "main", ("gate",)),
    "defect": (_SURFACE, "main", ("defect",)),
    "plan": ("computronium.cli.commands.plan", "main", ()),
    "audit": ("computronium.cli.commands.audit", "main", ()),
    "schema": (_SURFACE, "main", ("schema",)),
    "power-analysis": (_SURFACE, "main", ("power-analysis",)),
    "stability-analysis": (_SURFACE, "main", ("stability-analysis",)),
    "dashboard": (_SURFACE, "main", ("dashboard",)),
    "dataset": (_SURFACE, "main", ("dataset",)),
    "environment": (_SURFACE, "main", ("environment",)),
    "quality": (_SURFACE, "main", ("quality",)),
    "catalog": ("computronium.experiment.documentation.catalog", "main", ()),
    "method-card": ("computronium.experiment.documentation.method_cards", "main", ()),
    "faq": ("computronium.experiment.documentation.faq", "main", ()),
    "capabilities": ("computronium.cli.commands.capabilities", "app", ()),
    "verify": ("computronium.cli.commands.verify", "app", ()),
    "plugin": ("computronium.plugins", "main", ()),
    "benchmark-contrib": ("computronium.benchmarks.contributions.cli", "main", ()),
    "version": ("computronium.cli.__main__", "_print_version", ()),
}

# Commands that tell the story. Everything else is reachable, but only under
# ``comp --help-all``; this is a presentation grouping, not a deletion.
_CORE_COMMANDS: frozenset[str] = frozenset({
    "run",
    "report",
    "status",
    "demo",
    "coverage",
    "gallery",
})

_SUMMARIES: dict[str, str] = {
    "demo": "Run the seven-beat demonstration: space, run, ledger, report, coverage",
    "test": "List the declared test surface: 75 laws, 6 seams, the rule tables",
    "run": "Execute a run profile (dry-run with --dry-run)",
    "report": "Generate report from store",
    "export": "Export store data for round-trip",
    "import": "Import store data from export (round-trip)",
    "conformance": "Check capability conformance",
    "status": "Show run/store status",
    "gallery": "Render gallery figures from demo records",
    "hypothesis-campaign": "Run hypothesis templates over campaign records",
    "stability-plasticity": "Generate and run stability-plasticity frontier campaign",
    "frozen-theta-psi": "Run frozen-θ ψ benchmarks at scale (multi-substrate, multi-plasticity)",
    "parity": "Check library-vs-kernel parity for an axis",
    "repro": "Replay a recorded run and diff it",
    "validate": "Validate a config or record against the schema",
    "joint-validate": "Validate a composed multi-axis system",
    "benchmark": "Run kernel benchmarks and emit a verdict",
    "stats": "Compute summary statistics for run metrics (machine-readable)",
    "pareto": "Export Pareto frontier for plotting (machine-readable)",
    "diff": "Statistical run comparison with effect sizes",
    "campaign": "Run declarative multi-run YAML campaigns",
    "loop": "Continuous engine-driven experiment loop (explore/exploit cycles)",
    "baseline": "Online baseline discovery and registry",
    "coverage": "Task/domain coverage: what has and has not been measured",
    "ladder": "Take one claim box through rungs 0-2 (composition, cell, knob)",
    "gate": "Gates the repo evaluates as predicates: breadth exit (exit 1 on failure)",
    "defect": "Defect queue: list, cluster, backfill, re-screen, and revoke constraints",
    "plan": "The plan's scoreboard: every row a session must read, one command",
    "audit": "The loop's FALSIFY step: replay, fault injection, and the census",
    "schema": "Dump JSON schemas for RunSpec/Coordinate/Objectives",
    "power-analysis": "Compute statistical power for experiment design (machine-readable)",
    "stability-analysis": "Run dynamical stability analysis "
    "(Lyapunov spectra, basin stability, settling trajectories)",
    "dashboard": "Launch live monitoring web dashboard for campaigns (Phase E5)",
    "dataset": "Dataset registry: versioned datasets with hash-verified splits (Phase E6)",
    "environment": "Environment snapshots: capture uv lockfiles, container images (Phase E7)",
    "quality": "Automated quality gates for reports and data (Phase F1)",
    "catalog": "Experiment catalog: query runs/records with axis filters (Phase F2)",
    "method-card": "Method cards: auto-generated docs for ontology primitives (Phase F2)",
    "faq": "FAQ/Troubleshooting: curated from CI/CD failures (Phase F2)",
    "capabilities": "List and verify registered capabilities (Gate 1/2)",
    "verify": "Verify a primitive's map row in a slice family (TODO95 P5)",
    "plugin": "Plugin management: custom objectives, substrates, dynamics (Phase F3)",
    "benchmark-contrib": "Benchmark contributions: standard tasks, reference results, leaderboards (Phase F3)",
    "version": "Show the installed Computronium version",
}


def _build_parser(*, full: bool = False) -> argparse.ArgumentParser:
    """Build the top-level help tree.

    Args:
        full: Show every command, not just the six core ones.

    Returns:
        Parser whose subparsers mirror :data:`_SUBCOMMANDS`; each subcommand
        forwards its remainder to the owning module's parser.
    """
    parser = argparse.ArgumentParser(
        prog="comp",
        description="Computronium — experiment surface over the Kernel and Library.",
        epilog=(
            "Run 'comp <command> --help' for that command's own options; "
            "'comp --help-all' lists every command."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"computronium {_version()}",
    )
    sub = parser.add_subparsers(dest="command", metavar="<command>")
    for name in _SUBCOMMANDS:
        sub.add_parser(name, help=_SUMMARIES[name], add_help=False)
    if not full:
        for choice in list(sub._choices_actions):
            if choice.dest not in _CORE_COMMANDS:
                sub._choices_actions.remove(choice)
    return parser


def _load(command: str) -> Callable[[], int]:
    module_name, attr, _ = _SUBCOMMANDS[command]
    module = __import__(module_name, fromlist=[attr])
    return getattr(module, attr)


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch to the sub-command's module ``main``.

    Args:
        argv: Argument list (defaults to ``sys.argv[1:]``). The first element
            selects the command; the remainder are forwarded unchanged so each
            adapter parses its own flags.

    Returns:
        The adapter's exit code (``0`` when it returns ``None``).
    """
    # Use threading backend for joblib to avoid loky semaphore leaks
    # This must be done before any joblib.Parallel usage (e.g., in sklearn)
    import joblib

    joblib.parallel.DEFAULT_BACKEND = "threading"

    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--help-all"]:
        _build_parser(full=True).print_help()
        return 0
    parser = _build_parser()
    if not args:
        parser.print_help(sys.stderr)
        return 1
    if args[0] in {"-h", "--help"}:
        parser.print_help()
        return 0

    command, rest = args[0], args[1:]
    if command not in _SUBCOMMANDS:
        close = difflib.get_close_matches(command, _SUBCOMMANDS, n=1, cutoff=0.6)
        hint = (
            f"did you mean {close[0]!r}?"
            if close
            else "run 'comp --help-all' for every command"
        )
        print(f"comp: unknown command {command!r}; {hint}", file=sys.stderr)
        parser.print_usage(sys.stderr)
        return 2

    # Each adapter's argparse reads sys.argv[1:] when called with no explicit
    # argv, so rewrite it to look like the command was invoked directly — with
    # the promoted surface subcommand's own name in front of the remainder.
    prefix = _SUBCOMMANDS[command][2]
    sys.argv = [f"comp {command}", *prefix, *rest]
    try:
        return int(_load(command)() or 0)
    except SystemExit as exc:
        return int(exc.code or 0)
    finally:
        # Shutdown joblib's reusable loky executor to avoid semaphore leaks
        try:
            from joblib.externals.loky import get_reusable_executor

            executor = get_reusable_executor()
            executor.shutdown(wait=True)
        except Exception:  # ruff: ignore[try-except-pass]
            pass


if __name__ == "__main__":
    sys.exit(main())
