"""Text User Interface mit Textual. Ruft nur Client auf, nie direkt Sockets."""

from pathlib import Path

from textual.app import App, ComposeResult
from textual.widgets import Footer, Header

from fcp.client import Client


class FcpApp(App):
    TITLE = "FCP"
    BINDINGS = [("q", "quit", "Beenden")]

    def __init__(self, client: Client, local_dir: Path) -> None:
        super().__init__()
        self.client = client
        self.local_dir = local_dir

    def compose(self) -> ComposeResult:
        yield Header()
        # TODO: Login, Dateitabelle, Fortschrittsbalken, siehe docs/PLAN.md
        yield Footer()
