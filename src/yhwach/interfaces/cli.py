"""Typer CLI entrypoint for yhwach with Rich terminal output."""

import os
from pathlib import Path
import sys
import threading
from typing import Annotated
import webbrowser

from rich import box
from rich.console import Console, Group
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
import typer
import uvicorn

from yhwach import __version__
from yhwach.agent import CodingAgent
from yhwach.interfaces.mcp_server import run_mcp_server
from yhwach.interfaces.web_ui import create_web_app
from yhwach.router.client import (
    OpenRouterClient,
    clear_saved_api_key,
    get_global_env_path,
    load_api_keys,
    mask_api_key,
    save_api_key,
)
from yhwach.router.router import MODEL_PRESETS, ModelRouter, TaskType, resolve_model_choice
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


def _render_chat_step(event: StepEvent) -> None:
    """Show a subtle progress line only when tools ran; final reply goes in the Markdown panel."""
    if not event.tool_calls:
        return
    tools_label = ", ".join(event.tool_calls)
    console.print(
        f"  [dim]Turn {event.turn} • {event.model_used} • {tools_label} (${event.cost_usd:.5f})[/dim]"
    )


def _run_with_spinner(
    agent: CodingAgent,
    repo_root: Path,
    task: str,
    on_step,
    history: list[dict] | None = None,
):
    """Run agent with a live dots spinner on interactive TTYs."""
    if _is_interactive_tty():
        with console.status("[cyan]Thinking...[/cyan]", spinner="dots"):
            return agent.run(repo_root, task, on_step=on_step, history=history)
    return agent.run(repo_root, task, on_step=on_step, history=history)


def _render_chat_reply(result, active_model: str) -> None:
    """Render an assistant response with formatted Rich Markdown and model/cost metadata."""
    last_model = result.steps[-1].model_used if result.steps else active_model
    turn_cost = sum(step.cost_usd for step in result.steps)
    border = "green" if result.resolved else "red"
    title_color = "bold green" if result.resolved else "bold red"

    console.print(
        Panel(
            Markdown(result.summary),
            title=f"[{title_color}]yhwach[/{title_color}] [dim]• {last_model}[/dim]",
            subtitle=f"[dim]{result.turns_used} turn(s) • ${turn_cost:.5f}[/dim]",
            border_style=border,
            box=box.ROUNDED,
            padding=(1, 2),
        )
    )


def _is_interactive_tty() -> bool:
    """Return True only when attached to a live interactive terminal."""
    return bool(sys.stdin.isatty() and sys.stdout.isatty())


def _apply_model_choice(agent: CodingAgent, choice: str) -> str:
    """Pin `choice` (alias, preset number, OpenRouter ID, or 'auto') on the agent's router."""
    model_id = resolve_model_choice(choice)
    agent.client.set_model(model_id)
    agent.client.router.pinned_model = model_id
    return model_id or "auto"


def _prompt_model_picker(agent: CodingAgent) -> str:
    """Display curated OpenRouter models and let the user pick one or type any model ID."""
    table = Table(title="Select Model (or enter any OpenRouter ID, e.g. openai/gpt-4o)")
    table.add_column("#", style="bold cyan", width=3)
    table.add_column("Alias", style="green")
    table.add_column("Model ID")
    table.add_column("Notes", style="dim")

    for idx, (alias, model_id, desc) in enumerate(MODEL_PRESETS):
        table.add_row(str(idx), alias, model_id or "(explore -> patch)", desc)

    console.print(table)
    try:
        raw = console.input("[bold cyan]Model [# / alias / ID, Enter=auto] > [/bold cyan]")
    except (EOFError, KeyboardInterrupt):
        return agent.client.router.pinned_model or "auto"
    return _apply_model_choice(agent, raw)


def _prompt_and_save_api_key(
    agent: CodingAgent | None = None,
    direct_key: str | None = None,
) -> str:
    """Save an OpenRouter API key to `~/.yhwach/.env` (prompting if `direct_key` omitted)."""
    raw = direct_key
    if not raw:
        mask_input = bool(sys.stdin.isatty() and sys.stdout.isatty())
        raw = console.input(
            "[bold cyan]Paste OpenRouter API key > [/bold cyan]",
            password=mask_input,
        )
    saved_path = save_api_key(raw)
    cleaned = raw.strip()
    if agent is not None:
        agent.client.update_api_key(cleaned)
    console.print(
        f"[green]Saved API key:[/green] {mask_api_key(cleaned)} [dim]({saved_path})[/dim]"
    )
    return cleaned


def _init_agent_session(
    repo: Path,
    max_turns: int,
    max_cost: float,
    free_only: bool,
    local: bool,
    timeout: float,
    model: str | None = None,
) -> tuple[Path, CodingAgent, str]:
    """Validate repo path, initialize OpenRouterClient, and build CodingAgent."""
    resolved_repo = repo.resolve()
    if not resolved_repo.exists() or not resolved_repo.is_dir():
        console.print(
            f"[red]Error:[/red] Repository path does not exist or is not a folder: {resolved_repo}"
        )
        raise typer.Exit(code=1)

    try:
        client = OpenRouterClient()
    except ValueError as exc:
        if _is_interactive_tty():
            console.print(
                "[yellow]No OPENROUTER_API_KEY found.[/yellow] Enter it once to save in "
                f"[dim]{get_global_env_path()}[/dim]."
            )
            try:
                _prompt_and_save_api_key()
                client = OpenRouterClient()
            except (ValueError, EOFError, KeyboardInterrupt) as save_exc:
                console.print(f"[red]Configuration Error:[/red] {save_exc}")
                raise typer.Exit(code=1)
        else:
            console.print(f"[red]Configuration Error:[/red] {exc}")
            console.print(
                "Tip: Run [bold]yhwach key[/bold] to save your OpenRouter API key once, "
                "or set OPENROUTER_API_KEY."
            )
            raise typer.Exit(code=1)

    backend = LocalRestrictedBackend() if local else None
    config = AgentConfig(
        max_turns=max_turns,
        max_cost_usd=max_cost,
        free_only=free_only,
        command_timeout=timeout,
    )
    agent = CodingAgent(client=client, config=config, backend=backend)
    active_model = _apply_model_choice(agent, model) if model is not None else "auto"
    return resolved_repo, agent, active_model


@app.command()
def fix(
    task: Annotated[str, typer.Argument(help="Bug description or failing test goal.")],
    repo: Annotated[
        Path, typer.Option("--repo", "-r", help="Target repository directory.")
    ] = Path("."),
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            "-m",
            help="OpenRouter model ID or alias (e.g. openai, deepseek, nemotron, claude, auto).",
        ),
    ] = None,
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
    resolved_repo, agent, active_model = _init_agent_session(
        repo=repo,
        max_turns=max_turns,
        max_cost=max_cost,
        free_only=free_only,
        local=local,
        timeout=timeout,
        model=model,
    )

    console.print(
        Panel(
            f"[bold]Repo:[/bold] {resolved_repo}\n"
            f"[bold]Model:[/bold] {active_model}\n"
            f"[bold]Task:[/bold] {task}",
            title=f"yhwach v{__version__}",
            border_style="blue",
        )
    )

    result = _run_with_spinner(agent, resolved_repo, task, on_step=_render_step)

    status_color = "green" if result.resolved else "red"
    status_label = "RESOLVED" if result.resolved else "STOPPED"
    header = Text.from_markup(
        f"[bold {status_color}]{status_label}[/bold {status_color}] "
        f"({result.stop_reason})\n"
        f"[bold]Turns:[/bold] {result.turns_used}  |  "
        f"[bold]Total Cost:[/bold] ${result.total_cost_usd:.5f}"
    )
    console.print(
        Panel(
            Group(header, Text(""), Markdown(result.summary)),
            title="Run Summary",
            border_style=status_color,
            box=box.ROUNDED,
            padding=(1, 2),
        )
    )

    if not result.resolved:
        raise typer.Exit(code=1)


@app.command()
def chat(
    repo: Annotated[
        Path, typer.Option("--repo", "-r", help="Target repository directory.")
    ] = Path("."),
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            "-m",
            help="OpenRouter model ID or alias (e.g. openai, deepseek, nemotron, claude, auto).",
        ),
    ] = None,
    max_turns: Annotated[
        int, typer.Option("--max-turns", help="Maximum tool turns per message.")
    ] = 15,
    max_cost: Annotated[
        float, typer.Option("--max-cost", help="Maximum USD budget for the chat session.")
    ] = 1.00,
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
    """Start an interactive multi-turn chat session with codebase tools."""
    resolved_repo, agent, active_model = _init_agent_session(
        repo=repo,
        max_turns=max_turns,
        max_cost=max_cost,
        free_only=free_only,
        local=local,
        timeout=timeout,
        model=model,
    )
    if model is None and _is_interactive_tty():
        active_model = _prompt_model_picker(agent)
    history: list[dict] = []

    console.print(
        Panel(
            f"[bold]Repo:[/bold] {resolved_repo}\n"
            f"[bold]Model:[/bold] {active_model}\n"
            "Ask questions, request fixes, create files, or run tests.\n"
            "[dim]Commands: /model (switch model), /key (change API key), /cost, /clear, exit[/dim]",
            title=f"yhwach v{__version__} Chat",
            border_style="blue",
        )
    )

    while True:
        try:
            user_input = console.input("\n[bold cyan]You > [/bold cyan]").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]Bye![/dim]")
            break

        if not user_input:
            continue

        cmd = user_input.lower()
        if cmd in {"exit", "quit", "/exit", "/quit"}:
            console.print(
                f"[dim]Session ended. Total cost: ${agent.client.cost_tracker.total_cost_usd:.5f}[/dim]"
            )
            break
        if cmd == "/cost":
            tracker = agent.client.cost_tracker
            console.print(
                f"[yellow]Session Cost:[/yellow] ${tracker.total_cost_usd:.5f} "
                f"(prompt={tracker.total_prompt_tokens}, completion={tracker.total_completion_tokens})"
            )
            continue
        if cmd == "/clear":
            history.clear()
            console.print("[dim]Conversation memory cleared.[/dim]")
            continue
        if cmd in {"/model", "/models"} or cmd.startswith("/model "):
            arg = user_input.split(None, 1)[1] if " " in user_input else ""
            active_model = _apply_model_choice(agent, arg) if arg else _prompt_model_picker(agent)
            console.print(f"[green]Active model:[/green] {active_model}")
            continue
        if cmd == "/key" or cmd.startswith("/key "):
            arg = user_input.split(None, 1)[1] if " " in user_input else None
            try:
                _prompt_and_save_api_key(agent=agent, direct_key=arg)
            except (ValueError, EOFError, KeyboardInterrupt) as exc:
                console.print(f"[red]Key update cancelled:[/red] {exc}")
            continue

        try:
            result = _run_with_spinner(
                agent, resolved_repo, user_input, on_step=_render_chat_step, history=history
            )
        except RuntimeError as exc:
            if history and history[-1].get("role") == "user":
                history.pop()
            console.print(
                Panel(
                    f"[red]{exc}[/red]\n\n[dim]Tip: run /model to switch to another model or /model auto.[/dim]",
                    title="Model / API Error",
                    border_style="red",
                    box=box.ROUNDED,
                )
            )
            continue
        _render_chat_reply(result, active_model)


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
def ui(
    repo: Annotated[
        Path, typer.Option("--repo", "-r", help="Target repository directory.")
    ] = Path("."),
    port: Annotated[
        int, typer.Option("--port", "-p", help="Local port for yhwach Code Studio.")
    ] = 8765,
    model: Annotated[
        str | None,
        typer.Option("--model", "-m", help="Initial OpenRouter model alias or ID."),
    ] = None,
    local: Annotated[
        bool, typer.Option("--local", help="Force LocalRestrictedBackend instead of Docker.")
    ] = False,
    no_browser: Annotated[
        bool, typer.Option("--no-browser", help="Start the server without opening a browser tab.")
    ] = False,
) -> None:
    """Launch the 3-pane local Web Code Studio (AI Chat, Code Editor, Sandbox Console)."""
    resolved_repo = repo.resolve()
    if not resolved_repo.exists() or not resolved_repo.is_dir():
        console.print(f"[red]Error:[/red] Repository path does not exist: {resolved_repo}")
        raise typer.Exit(code=1)

    url = f"http://127.0.0.1:{port}"
    console.print(
        Panel(
            f"[bold]Repo:[/bold] {resolved_repo}\n"
            f"[bold]Studio URL:[/bold] [cyan]{url}[/cyan]\n"
            "[dim]Press Ctrl+C to stop the server.[/dim]",
            title=f"yhwach v{__version__} Studio",
            border_style="cyan",
            box=box.ROUNDED,
        )
    )

    web_app = create_web_app(repo_root=resolved_repo, local=local, initial_model=model)
    if not no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    uvicorn.run(web_app, host="127.0.0.1", port=port, log_level="warning")


@app.command()
def key(
    value: Annotated[
        str | None,
        typer.Argument(help="OpenRouter API key to save (omit to enter interactively)."),
    ] = None,
    show: Annotated[
        bool, typer.Option("--show", help="Display masked current API key and config path.")
    ] = False,
    clear: Annotated[
        bool, typer.Option("--clear", help="Remove the saved API key from ~/.yhwach/.env.")
    ] = False,
) -> None:
    """Save, view, or change your OpenRouter API key in ~/.yhwach/.env."""
    if clear:
        removed = clear_saved_api_key()
        msg = "Removed saved OpenRouter API key." if removed else "No saved key found in ~/.yhwach/.env."
        console.print(f"[yellow]{msg}[/yellow]")
        return

    if show:
        load_api_keys()
        current = os.environ.get("OPENROUTER_API_KEY")
        if current:
            console.print(
                f"[green]Active key:[/green] {mask_api_key(current)} "
                f"[dim](config: {get_global_env_path()})[/dim]"
            )
        else:
            console.print("[red]No OPENROUTER_API_KEY configured.[/red]")
        return

    try:
        _prompt_and_save_api_key(direct_key=value)
    except (ValueError, EOFError, KeyboardInterrupt) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)


@app.command()
def check() -> None:
    """Inspect Python, Docker sandbox status, OpenRouter config, and model routing."""
    load_api_keys()
    docker_ok = is_docker_available()
    current_key = os.environ.get("OPENROUTER_API_KEY")
    has_key = bool(current_key)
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
        f"[green]Configured ({mask_api_key(current_key)})[/green]"
        if has_key and current_key
        else "[red]Missing (run `yhwach key`)[/red]",
    )
    table.add_row("Explore Route (turn 1 / search)", " -> ".join(router.explore_chain))
    table.add_row("Patch Route (debug / edit)", " -> ".join(router.patch_chain))

    console.print(table)
