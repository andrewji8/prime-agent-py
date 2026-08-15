"""CLI entry point for Prime Agent Python.

Provides commands:
- prime-agent : Start interactive session
- prime-agent agents : List sessions
- prime-agent attach : Attach to a session
- prime-agent shutdown : Stop all sessions
- prime-agent status : Show daemon status
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from prime_agent.daemon import SessionManager, SessionRecord
from prime_agent.prompts import get_default_system_prompt

app = typer.Typer(
    name="prime-agent",
    help="Prime Agent: A self-improving RLM agent for coding and research.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def main(
    prompt: Optional[str] = typer.Argument(
        None, help="Initial prompt to send to the agent"
    ),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Model to use"),
    session: Optional[str] = typer.Option(None, "--session", "-s", help="Session ID to resume"),
    continue_session: bool = typer.Option(False, "--continue", "-c", help="Continue most recent session"),
    no_session: bool = typer.Option(False, "--no-session", help="Ephemeral mode (don't save)"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
) -> None:
    """Start Prime Agent in interactive mode."""
    session_mgr = SessionManager()
    record = session_mgr.create_session(
        name="default",
        model=model,
        metadata={"mode": "interactive", "verbose": verbose},
    )

    console.print(Panel.fit(
        Text("Prime Agent Python", style="bold cyan"),
        subtitle="Self-Improving RLM Agent",
    ))
    console.print(f"Session: [bold]{record.session_id}[/bold]")
    console.print(f"Model: [bold]{model or 'openrouter/nvidia/nemotron-3-ultra-550b-a55b:free (default)'}[/bold]")
    console.print("Type /help for commands, /quit to exit.\n")

    if prompt:
        asyncio.run(_run_prompt(record.session_id, prompt, model=model))
        return

    asyncio.run(_interactive_loop(record.session_id, model=model))


async def _run_prompt(session_id: str, prompt: str, model: str | None = None) -> None:
    from prime_agent.rlm import RLMRuntime
    from prime_agent.agent import AgentSession, AgentSessionConfig

    runtime = RLMRuntime(agent_id=session_id)
    config = AgentSessionConfig(
        agent_id=session_id,
        model=model,
    )
    session = AgentSession(runtime=runtime, config=config)
    result = await session.run(prompt)
    console.print(f"\n[bold green]Result:[/bold green]\n{result}")


async def _interactive_loop(session_id: str, model: str | None = None) -> None:
    from prime_agent.rlm import RLMRuntime
    from prime_agent.agent import AgentSession, AgentSessionConfig

    runtime = RLMRuntime(agent_id=session_id)
    config = AgentSessionConfig(
        agent_id=session_id,
        model=model,
    )
    session = AgentSession(runtime=runtime, config=config)

    while session.is_running:
        try:
            user_input = typer.prompt("", prompt_suffix="> ")
        except (KeyboardInterrupt, EOFError):
            break

        if user_input.strip().lower() in ("/quit", "exit", "quit"):
            session.stop()
            break

        if user_input.strip().startswith("/"):
            await _handle_command(user_input.strip(), session)
            continue

        await session.enqueue_prompt(user_input)
        result = await session.run(user_input)
        if result:
            console.print(f"[green]{result}[/green]")


async def _handle_command(command: str, session: Any) -> None:
    cmd = command.lower().lstrip("/").split()[0]
    if cmd == "help":
        console.print("""
Commands:
  /help     - Show this help
  /goal     - Set or show active goal
  /refine   - Run refinement analysis on trajectory
  /agents   - List spawned sub-agents
  /clear    - Clear context
  /quit     - Exit Prime Agent
""")
    elif cmd == "quit":
        session.stop()
    elif cmd == "goal":
        console.print(f"Current goal: {session._current_goal or '(none)'}")
    elif cmd == "refine":
        console.print("[yellow]Running refinement analysis...[/yellow]")
        refinements = session.harness.get_recent_refinements()
        console.print(f"Found {len(refinements)} recent refinement events.")
    elif cmd == "agents":
        children = await session.runtime.list_subagents()
        if children:
            for child in children:
                console.print(f"  {child.name} ({child.rlm_child_id}) - {child.status}")
        else:
            console.print("  No spawned sub-agents.")
    elif cmd == "clear":
        console.print("[yellow]Context cleared.[/yellow]")
    else:
        console.print(f"[red]Unknown command: /{cmd}[/red]")


@app.command()
def agents(
    all_sessions: bool = typer.Option(False, "--all", "-a", help="Show all sessions including stopped"),
) -> None:
    """List running, idle, and saved sessions."""
    session_mgr = SessionManager()
    sessions = session_mgr.list_sessions()
    if not all_sessions:
        sessions = [s for s in sessions if s.is_active]

    if not sessions:
        console.print("[yellow]No sessions found.[/yellow]")
        return

    console.print("[bold]Sessions:[/bold]")
    for s in sessions:
        status_color = "green" if s.state == "running" else "yellow"
        console.print(
            f"  [{status_color}]{s.state}[/{status_color}] "
            f"{s.session_id} - {s.name} "
            f"(model: {s.model or 'default'})"
        )


@app.command()
def status() -> None:
    """Show daemon and session status."""
    from prime_agent.daemon import DaemonSupervisor

    supervisor = DaemonSupervisor()
    sessions = supervisor.list_sessions()
    active = [s for s in sessions if s.is_active]

    console.print(f"[bold]Prime Agent Status[/bold]")
    console.print(f"Active sessions: [green]{len(active)}[/green]")
    console.print(f"Total tracked: {len(sessions)}")
    console.print(f"State dir: {supervisor.state_dir}")


@app.command()
def shutdown(
    force: bool = typer.Option(False, "--force", "-f", help="Force shutdown"),
) -> None:
    """Stop all agents, workers, and background services."""
    console.print("[yellow]Shutting down Prime Agent...[/yellow]")
    asyncio.run(_do_shutdown(force))
    console.print("[green]Shutdown complete.[/green]")


async def _do_shutdown(force: bool) -> None:
    from prime_agent.daemon import DaemonSupervisor

    supervisor = DaemonSupervisor()
    await supervisor.shutdown(force=force)


if __name__ == "__main__":
    app()
