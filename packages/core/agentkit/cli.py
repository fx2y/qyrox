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


@app.command()
def run(
    input: str = typer.Argument(..., help="Input JSON string or @file path"),
    host: str = typer.Option("localhost", help="API host"),
    port: int = typer.Option(8000, help="API port"),
) -> None:
    """Submit a run to the local agent runtime and tail SSE events."""
    import sys

    from agentkit._opt import _opt

    httpx = _opt("httpx:Client")  # type: ignore[assignment]

    payload = input
    if input.startswith("@"):
        import pathlib

        payload = pathlib.Path(input[1:]).read_text()

    base_url = f"http://{host}:{port}"
    with httpx(base_url=base_url, timeout=None) as client:  # type: ignore[operator]
        resp = client.post("/runs", content=payload, headers={"Content-Type": "application/json"})
        if resp.status_code >= 400:
            typer.echo(f"Error {resp.status_code}: {resp.text}", err=True)
            raise typer.Exit(1)
        run_data = resp.json()
        run_id = run_data.get("run_id", run_data.get("id", ""))
        typer.echo(f"run_id: {run_id}")
        with client.stream("GET", f"/runs/{run_id}/events") as stream:
            for line in stream.iter_lines():
                if line:
                    sys.stdout.write(line + "\n")
                    sys.stdout.flush()


@app.command()
def dev(
    host: str = typer.Option("127.0.0.1", help="API bind host"),
    api_port: int = typer.Option(8000, help="API port"),
    ui_port: int = typer.Option(3000, help="UI port"),
    no_ui: bool = typer.Option(False, "--no-ui", help="Skip UI server"),
) -> None:
    """Start API backend (uvicorn) and optionally the UI dev server."""
    import subprocess
    import sys

    procs: list[subprocess.Popen[bytes]] = []
    try:
        api_cmd = [
            sys.executable,
            "-m",
            "uvicorn",
            "api.main:app",
            "--host",
            host,
            "--port",
            str(api_port),
            "--reload",
        ]
        procs.append(subprocess.Popen(api_cmd))
        typer.echo(f"API: http://{host}:{api_port}")

        if not no_ui:
            ui_cmd = ["pnpm", "-C", "ui", "dev", "--port", str(ui_port)]
            procs.append(subprocess.Popen(ui_cmd))
            typer.echo(f"UI:  http://{host}:{ui_port}")

        for p in procs:
            p.wait()
    except KeyboardInterrupt:
        for p in procs:
            p.terminate()


if __name__ == "__main__":
    app()
