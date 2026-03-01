"""agentkit.cli — minimal Typer CLI skeleton.

Entry point: agentkit = "agentkit.cli:app"
Commands are additive; plugins can extend via sub-app registration.
"""
from __future__ import annotations

import typer

app = typer.Typer(no_args_is_help=True, help="agentkit CLI")


@app.command()
def plugins(
    group: str = typer.Argument(
        "agentkit.tool_providers",
        help="Entry-point group to list",
    ),
) -> None:
    """List installed plugins for a given entry-point group."""
    from agentkit.plugins import load

    loaded = load(group)
    if not loaded:
        typer.echo(f"No plugins found for group '{group}'.")
        return
    for name, obj in loaded.items():
        typer.echo(f"  {name}: {obj!r}")


@app.command()
def version() -> None:
    """Print agentkit version."""
    import agentkit

    typer.echo(agentkit.__version__)


if __name__ == "__main__":
    app()
