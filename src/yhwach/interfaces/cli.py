"""Typer CLI entrypoint for yhwach with Rich terminal output."""

import os
from pathlib import Path
import sys
from typing import Annotated

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
import typer

from yhwach import __version__
from yhwach.agent import CodingAgent
from yhwach.interfaces.mcp_server import run_mcp_server
from yhwach.router.client import OpenRouterClient
from yhwach.router.router import ModelRouter, TaskType
from yhwach.sandbox.docker_backend import is_docker_available
from yhwach.sandbox.local_backend import LocalRestrictedBackend
from yhwach.state import AgentConfig, StepEvent

app = typer.Typer(
    name="yhwach",
    help="Sandboxed self-correcting CLI coding agent, model router, and MCP server.",
    no_args_is_help=True,
)
console = Console()


def _render_step(event: StepEvent) -> None:
    tools_label = ", ".join(event.tool_calls) if event.tool_calls else "final answer"
    tier_color = "cyan" if event.task_type == TaskType.EXPLORE else "magenta"
    console.print(
        f"[bold]Turn {event.turn}[/bold] "
        f"[{tier_color}][{event.task_type.value}][/{tier_color}] "
        f"[dim]{event.model_used}[/dim] -> "
        f"[green]{tools_label}[/green] "
        f"[yellow](${event.cost_usd:.5f})[/yellow]"
    )


@app.command()
def fix(
    task: Annotated[str, typer.Argument(help="Bug description or failing test goal.")],
    repo: Annotated[
        Path, typer.Option("--repo", "-r", help="Target repository directory.")
    ] = Path("."),
    max_turns: Annotated[
        int, typer.Option("--max-turns", help="Maximum agent turns before stopping.")
    ] = 15,
    max_cost: Annotated[
        float, typer.Option("--max-cost", help="Maximum USD budget for this session.")
    ] = 0.50,
    free_only: Annotated[
        bool, typer.Option("--free-only", help="Restrict routing strictly to :free OpenRouter models.")
    ] = False,
    local: Annotated[
        bool, typer.Option("--local", help="Force LocalRestrictedBackend instead of Docker.")
    ] = False,
    timeout: Annotated[
        float, typer.Option("--timeout", help="Command timeout in seconds.")
    ] = 30.0,
) -> None:
    """Autonomously diagnose, patch, and verify a fix inside a target repository."""
    resolved_repo = repo.resolve()
    if not resolved_repo.exists() or not resolved_repo.is_dir():
        console.print(f"[red]Error:[/red] Repository path does not exist or is not a folder: {resolved_repo}")
        raise typer.Exit(code=1)

    try:
        client = OpenRouterClient()
    except ValueError as exc:
        console.print(f"[red]Configuration Error:[/red] {exc}")
        console.print("Tip: Copy [bold].env.example[/bold] to [bold].env[/bold] and set OPENROUTER_API_KEY.")
        raise typer.Exit(code=1)

    backend = LocalRestrictedBackend() if local else None
    config = AgentConfig(
        max_turns=max_turns,
        max_cost_usd=max_cost,
        free_only=free_only,
        command_timeout=timeout,
    )
    agent = CodingAgent(client=client, config=config, backend=backend)

    console.print(
        Panel(
            f"[bold]Repo:[/bold] {resolved_repo}\n[bold]Task:[/bold] {task}",
            title=f"yhwach v{__version__}",
            border_style="blue",
        )
    )

    result = agent.run(resolved_repo, task, on_step=_render_step)

    status_color = "green" if result.resolved else "red"
    status_label = "RESOLVED" if result.resolved else "STOPPED"
    console.print(
        Panel(
            f"[bold {status_color}]{status_label}[/bold {status_color}] "
            f"({result.stop_reason})\n"
            f"[bold]Turns:[/bold] {result.turns_used}  |  "
            f"[bold]Total Cost:[/bold] ${result.total_cost_usd:.5f}\n\n"
            f"{result.summary}",
            title="Run Summary",
            border_style=status_color,
        )
    )

    if not result.resolved:
        raise typer.Exit(code=1)


@app.command()
def mcp(
    repo: Annotated[
        Path, typer.Option("--repo", "-r", help="Repository directory exposed to MCP tools.")
    ] = Path("."),
    local: Annotated[
        bool, typer.Option("--local", help="Force LocalRestrictedBackend instead of Docker.")
    ] = False,
) -> None:
    """Start the FastMCP stdio server exposing yhwach's 4 sandboxed tools."""
    resolved_repo = repo.resolve()
    if not resolved_repo.exists() or not resolved_repo.is_dir():
        console.print(f"[red]Error:[/red] Repository path does not exist: {resolved_repo}")
        raise typer.Exit(code=1)

    backend = LocalRestrictedBackend() if local else None
    run_mcp_server(repo_root=resolved_repo, backend=backend)


@app.command()
def check() -> None:
    """Inspect Python, Docker sandbox status, OpenRouter config, and model routing."""
    load_dotenv()
    docker_ok = is_docker_available()
    has_key = bool(os.environ.get("OPENROUTER_API_KEY"))
    router = ModelRouter()

    table = Table(title=f"yhwach v{__version__} Diagnostics")
    table.add_column("Component", style="bold cyan")
    table.add_column("Status")

    table.add_row("Python", sys.version.split()[0])
    table.add_row(
        "Execution Sandbox",
        "[green]Docker daemon ready[/green]"
        if docker_ok
        else "[yellow]Docker offline -> LocalRestrictedBackend fallback active[/yellow]",
    )
    table.add_row(
        "OPENROUTER_API_KEY",
        "[green]Configured[/green]" if has_key else "[red]Missing (set in .env)[/red]",
    )
    table.add_row("Explore Route (turn 1 / search)", " -> ".join(router.explore_chain))
    table.add_row("Patch Route (debug / edit)", " -> ".join(router.patch_chain))

    console.print(table)
