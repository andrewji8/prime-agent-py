"""Textual TUI for Prime Agent.

Provides a terminal UI similar to the original TypeScript TUI:
- Session tree view
- Agent status panel
- Message display
- Editor input
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.reactive import reactive
from textual.widgets import (
    Button,
    Footer,
    Header,
    Input,
    Label,
    ListItem,
    ListView,
    Static,
)


class SessionListPanel(Vertical):
    """Left panel showing session tree."""

    def compose(self) -> ComposeResult:
        yield Label("Sessions", classes="panel-title")
        yield ListView(id="session-list")


class AgentStatusPanel(Vertical):
    """Right panel showing agent status."""

    status_text = reactive("Idle")

    def compose(self) -> ComposeResult:
        yield Label("Agent Status", classes="panel-title")
        yield Static("State: Idle", id="agent-state")
        yield Static("Turns: 0", id="agent-turns")
        yield Static("Model: -", id="agent-model")
        yield Static("Goal: -", id="agent-goal")


class MessagePanel(Vertical):
    """Center panel showing conversation messages."""

    def compose(self) -> ComposeResult:
        yield Label("Messages", classes="panel-title")
        yield Static("", id="message-display", markup=True)

    def add_message(self, role: str, content: str) -> None:
        display = self.query_one("#message-display", Static)
        timestamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
        color = {"user": "blue", "assistant": "green", "system": "yellow"}.get(role, "white")
        display.update(
            display.renderable
            + f"\n[{color}][{role}][/{color}] [{timestamp}] {content[:200]}"
        )


class InputPanel(Horizontal):
    """Bottom input area."""

    def compose(self) -> ComposeResult:
        yield Input(placeholder="Type a message or /command...", id="main-input")
        yield Button("Send", variant="primary", id="send-btn")


class PrimeAgentTUI(App):
    """Main Textual application for Prime Agent."""

    CSS = """
    Screen {
        layout: vertical;
    }
    SessionListPanel {
        width: 30%;
        border: solid $primary;
    }
    AgentStatusPanel {
        width: 25%;
        border: solid $primary;
    }
    MessagePanel {
        height: 1fr;
        border: solid $primary;
    }
    InputPanel {
        height: 3;
        dock: bottom;
    }
    #message-display {
        height: 1fr;
        overflow-y: auto;
    }
    .panel-title {
        text-style: bold;
        background: $primary;
        color: $text;
        padding: 0 1;
    }
    """

    BINDINGS = [
        Binding("ctrl+c", "quit", "Quit"),
        Binding("ctrl+l", "clear_messages", "Clear"),
        Binding("escape", "focus_input", "Focus Input"),
    ]

    def __init__(self, session_id: str | None = None):
        super().__init__()
        self.session_id = session_id
        self._messages: list[dict[str, str]] = []

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            yield SessionListPanel()
            yield MessagePanel()
            yield AgentStatusPanel()
        yield InputPanel()
        yield Footer()

    def on_mount(self) -> None:
        input_widget = self.query_one("#main-input", Input)
        input_widget.focus()
        self._add_message("system", "Prime Agent Python ready. Type /help for commands.")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "send-btn":
            self._handle_input()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "main-input":
            self._handle_input()

    def _handle_input(self) -> None:
        input_widget = self.query_one("#main-input", Input)
        value = input_widget.value.strip()
        if not value:
            return
        input_widget.value = ""
        self._add_message("user", value)
        if value.lower() in ("/quit", "exit", "quit"):
            self.exit()
            return
        if value.startswith("/"):
            self._handle_command(value)
            return
        self._add_message("system", f"[SIMULATED] Agent would process: {value[:100]}...")

    def _add_message(self, role: str, content: str) -> None:
        self._messages.append({"role": role, "content": content})
        msg_panel = self.query_one(MessagePanel)
        msg_panel.add_message(role, content)

    def _handle_command(self, command: str) -> None:
        cmd = command.lower().lstrip("/").split()[0]
        if cmd == "help":
            self._add_message("system", "Commands: /help /quit /goal /refine /agents /clear")
        elif cmd == "goal":
            self._add_message("system", "Goal: (none set)")
        elif cmd == "refine":
            self._add_message("system", "Running refinement analysis...")
        elif cmd == "agents":
            self._add_message("system", "No spawned sub-agents.")
        elif cmd == "clear":
            msg_panel = self.query_one(MessagePanel)
            msg_panel.query_one("#message-display", Static).update("")
        else:
            self._add_message("system", f"Unknown command: /{cmd}")

    def action_clear_messages(self) -> None:
        msg_panel = self.query_one(MessagePanel)
        msg_panel.query_one("#message-display", Static).update("")

    def action_focus_input(self) -> None:
        self.query_one("#main-input", Input).focus()


def run_tui(session_id: str | None = None) -> None:
    app = PrimeAgentTUI(session_id=session_id)
    app.run()
