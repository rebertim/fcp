"""Text User Interface mit Textual. Ruft nur Client auf, nie direkt Sockets."""

from pathlib import Path

from textual.app import App, ComposeResult
from textual.widgets import Footer, Header, Input, Button, Label, DataTable
from textual import on

from fcp.client import Client
from fcp.protocol import ProtocolError, RemoteError
from fcp.storage import StorageError

class FcpApp(App):
    TITLE = "FCP"
    BINDINGS = [("r", "refresh", "Aktualisieren"), ("q", "quit", "Beenden"), ("d", "download", "Herunterladen"),]
    ERRORS = (RemoteError, ProtocolError, StorageError, OSError)

    def __init__(self, client: Client, local_dir: Path) -> None:
        super().__init__()
        self.client = client
        self.local_dir = local_dir

    def compose(self) -> ComposeResult:
        yield Header()
        yield Input(placeholder="Benutzer", id="user")
        yield Input(placeholder="Passwort", password=True, id="password")
        yield Button("Anmelden", id="login")
        yield Label("", id="status")
        yield DataTable(id="files", cursor_type="row")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#files", DataTable).add_columns("Name", "Grösse")

    @on(Button.Pressed, "#login")
    def login(self) -> None:
        user = self.query_one("#user", Input).value
        password = self.query_one("#password", Input).value
        self.client.login(user, password)
        self.query_one("#status", Label).update(f"Hallo {user}")
        self.action_refresh()

    def action_refresh(self) -> None:
        table = self.query_one("#files", DataTable)
        table.clear()
        files = self.client.list_files()
        for file in files:
            table.add_row(file.name, file.size, key=file.name)
        table.focus()

    def action_download(self) -> None:
        table = self.query_one("#files", DataTable)
        if table.row_count == 0:
            self.notify("Keine Datei ausgewählt", severity="warning")
            return

        name = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        try:
            path = self.client.get(name, self.local_dir)
        except ERRORS as error:
            self.notify(str(error), severity="error")
            return
        self.notify(f"Gespeichert: {path}")
