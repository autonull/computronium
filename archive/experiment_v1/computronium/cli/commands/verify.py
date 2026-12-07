"""`comp verify` — verify a primitive's map row in a slice family (TODO95 P5).

The same scanner a stranger runs after the recipe in ``docs/sec/map.md``: it
reads the published map only, so adding a credit never needs the internals.
Exit 1 names the first problem; exit 0 holds the row.
"""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console

from computronium.experiment.sec_extension import verify_row

app = typer.Typer(add_completion=False, help="Verify a primitive's map row in a slice")
console = Console()


@app.callback(invoke_without_command=True)
def verify(
    primitive: str = typer.Option(
        ..., "--primitive", "-p", help="Primitive ID: primitive.<axis>.<name>"
    ),
    family: str = typer.Option(
        "vision", "--slice", "-s", help="Task family the slice is verified in"
    ),
    map_path: Path = typer.Option(
        Path("results/sec/map.json"), "--map", "-m", help="Map document"
    ),
    root: Path = typer.Option(
        Path.cwd(), "--root", help="Directory holding results/*/cells.jsonl"
    ),
    as_json: bool = typer.Option(False, "--json", help="Print the verdict as JSON"),
) -> None:
    """Check that a primitive holds a map row in the named slice family.

    The map is the census document plus the rows the cell logs measured: the
    census writes one directory's rows, and the logs hold every directory's
    screens (TODO119 T0b). A row a log measured outranks a census row of the
    same primitive at a lower fidelity.
    """
    if not map_path.exists():
        typer.echo(f"comp verify: no map at {map_path}", err=True)
        raise typer.Exit(1)
    from computronium.experiment.evidence.reader import read_corpus
    from computronium.experiment.sec_extension import merge_screens

    document = merge_screens(
        json.loads(map_path.read_text(encoding="utf-8")),
        read_corpus(root, stores=False).screens,
        family=family,
    )
    verdict = verify_row(document, primitive, family)

    if as_json:
        console.print_json(json.dumps(verdict.to_dict()))
    else:
        state = "held" if verdict.held else "refused"
        console.print(
            f"{verdict.primitive} in {verdict.family}: {state} ({verdict.status})"
        )
        if verdict.held:
            console.print(f"  box: {verdict.box.get('task', '—')}")
            console.print(f"  ruler: {verdict.ruler or '—'}")
            console.print(f"  control: {verdict.control}")
            console.print(f"  measurement: {verdict.measurement}")
            console.print(f"  replay hash: {verdict.replay_hash or '—'}")
        for problem in verdict.problems:
            console.print(f"  problem: {problem}", style="red")
    raise typer.Exit(0 if verdict.held else 1)


if __name__ == "__main__":
    app()
