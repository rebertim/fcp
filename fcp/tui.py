"""Text User Interface mit Textual. Ruft nur Client auf, nie direkt Sockets."""

import os
import shlex
from collections.abc import Iterable
from urllib.parse import unquote, urlparse
from datetime import datetime
from pathlib import Path

from rich.text import Text
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Center, Horizontal, Vertical
from textual.screen import ModalScreen
from textual.suggester import Suggester
from textual.widgets import (
    Button,
    DataTable,
    DirectoryTree,
    Footer,
    Header,
    Input,
    Label,
    ProgressBar,
)

from fcp.client import Client
from fcp.protocol import ProtocolError, RemoteError
from fcp.storage import FileInfo, StorageError

ERRORS = (RemoteError, ProtocolError, StorageError, OSError)


def human_size(size: float) -> str:
    """1536 -> '1.5 KB'"""
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return ""


def parse_dropped_path(raw: str) -> Path | None:
    """Macht aus Drag-&-Drop-Text einen Pfad.

    Terminals fügen beim Drop z. B. ein: /a/Meine\\ Datei.pdf, '/a/Meine Datei.pdf' oder file:///a/Meine%20Datei.pdf
    """
    raw = raw.strip()
    if not raw:
        return None
    if Path(raw).expanduser().exists():  # schon ein normaler Pfad, auch mit Leerzeichen
        return Path(raw).expanduser()
    if raw.startswith("file://"):
        return Path(unquote(urlparse(raw).path))
    try:
        parts = shlex.split(raw)
    except ValueError:
        parts = [raw]
    return Path(parts[0]).expanduser() if parts else None


class PathSuggester(Suggester):
    """Schlägt beim Tippen den nächsten passenden Datei- oder Ordnernamen vor (wie Tab in der Shell)."""

    def __init__(self) -> None:
        super().__init__(use_cache=False, case_sensitive=True)

    async def get_suggestion(self, value: str) -> str | None:
        # os.path.split statt Path: Path("a/.") würde den Punkt wegwerfen
        folder_text, prefix = os.path.split(os.path.expanduser(value))
        folder = Path(folder_text or ".")
        try:
            names = sorted(entry.name for entry in folder.iterdir())
        except OSError:
            return None
        for name in names:
            if name.startswith(".") and not prefix.startswith("."):
                continue  # versteckte Dateien nur, wenn man selbst mit "." anfängt
            if name.startswith(prefix) and name != prefix:
                suffix = "/" if (folder / name).is_dir() else ""
                return value + name[len(prefix):] + suffix
        return None


class PathInput(Input):
    """Pfad-Feld: Tab übernimmt den Vorschlag, sonst wie gewohnt zum nächsten Feld."""

    BINDINGS = [Binding("tab", "complete", "Vervollständigen", show=False)]

    def action_complete(self) -> None:
        if self._suggestion and self.cursor_at_end:
            self.action_cursor_right()  # übernimmt den Vorschlag
        else:
            self.screen.focus_next()


class LocalTree(DirectoryTree):
    """Lokaler Dateibaum ohne versteckte Dateien, mit Vim-Tasten."""

    BINDINGS = [
        Binding("j", "cursor_down", show=False),
        Binding("k", "cursor_up", show=False),
        Binding("g", "scroll_home", show=False),
        Binding("G", "scroll_end", show=False),
        Binding("h", "cursor_parent", show=False),
        Binding("l", "select_cursor", show=False),
        Binding("ctrl+d", "page_down", show=False),
        Binding("ctrl+u", "page_up", show=False),
    ]

    def filter_paths(self, paths: Iterable[Path]) -> Iterable[Path]:
        return [path for path in paths if not path.name.startswith(".")]


class FilesTable(DataTable):
    """Server-Dateien mit Vim-Tasten. h springt zum lokalen Baum."""

    BINDINGS = [
        Binding("j", "cursor_down", show=False),
        Binding("k", "cursor_up", show=False),
        Binding("g", "scroll_top", show=False),
        Binding("G", "scroll_bottom", show=False),
        Binding("h", "app.focus_local", show=False),
        Binding("l", "select_cursor", show=False),
        Binding("ctrl+d", "page_down", show=False),
        Binding("ctrl+u", "page_up", show=False),
    ]


class ConfirmScreen(ModalScreen[bool]):
    """Ja/Nein-Dialog. dismiss(True/False) gibt die Antwort an den Callback."""

    BINDINGS = [
        Binding("y,j", "answer(True)", "Ja"),
        Binding("n,escape", "answer(False)", "Nein"),
    ]

    def action_answer(self, yes: bool) -> None:
        self.dismiss(yes)

    def __init__(self, question: str) -> None:
        super().__init__()
        self.question = question

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label(self.question, id="question")
            with Horizontal(id="dialog-buttons"):
                yield Button("Ja", variant="warning", id="yes")
                yield Button("Nein", variant="primary", id="no")

    @on(Button.Pressed)
    def answer(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")


class FcpApp(App):
    TITLE = "FCP"
    SUB_TITLE = "File Copy Protocol"

    CSS = """
    #login-wrap { align: center middle; height: 1fr; }
    #login-box {
        width: 52; height: auto; padding: 1 2;
        border: round $accent; background: $panel;
    }
    #login-title { width: 100%; text-align: center; text-style: bold; margin-bottom: 1; }
    #login-box Input { margin-bottom: 1; }
    #login-box Button { width: 100%; }
    #login-error { width: 100%; text-align: center; color: $error; margin-top: 1; }

    #main { height: 1fr; }
    #panes { height: 1fr; }
    .pane { width: 1fr; border: round $primary-darken-1; }
    .pane:focus-within { border: round $accent; }
    #files { height: 1fr; }

    #upload-bar { height: auto; padding: 0 1; }
    #path { width: 1fr; }
    #transfer { height: 1; padding: 0 2; margin-bottom: 1; }
    #transfer-label { width: 40; color: $text-muted; }
    #progress { width: 1fr; }
    #progress Bar { width: 1fr; }

    ConfirmScreen { align: center middle; }
    #dialog {
        width: 60; height: auto; padding: 1 2;
        border: thick $warning; background: $panel;
    }
    #question { width: 100%; text-align: center; margin-bottom: 1; }
    #dialog-buttons { height: auto; align: center middle; }
    #dialog-buttons Button { margin: 0 1; }
    """

    BINDINGS = [
        Binding("d", "download", "Herunterladen"),
        Binding("u", "upload", "Hochladen"),
        Binding("r", "refresh", "Aktualisieren"),
        Binding("/", "focus_path", "Pfad"),
        Binding("escape", "focus_files", show=False),
        Binding("question_mark", "help", "Hilfe"),
        Binding("q", "quit", "Beenden"),
    ]

    def __init__(self, client: Client, local_dir: Path) -> None:
        super().__init__()
        self.client = client
        self.local_dir = local_dir
        self.logged_in = False
        self.busy = False  # nur eine Übertragung gleichzeitig, der Socket ist geteilt
        self._last_percent = -1

    # ---------- Aufbau ----------

    def compose(self) -> ComposeResult:
        yield Header()
        with Center(id="login-wrap"):
            with Vertical(id="login-box"):
                yield Label(f"Anmelden bei {self.client.host}:{self.client.port}", id="login-title")
                yield Input(placeholder="Benutzer", id="user")
                yield Input(placeholder="Passwort", password=True, id="password")
                yield Button("Anmelden", variant="primary", id="login")
                yield Label("", id="login-error")
        with Vertical(id="main"):
            with Horizontal(id="panes"):
                with Vertical(classes="pane", id="local-pane") as pane:
                    pane.border_title = "Lokal"
                    yield LocalTree(Path.home(), id="local")
                with Vertical(classes="pane", id="server-pane") as pane:
                    pane.border_title = "Server"
                    yield FilesTable(id="files", cursor_type="row", zebra_stripes=True)
            with Horizontal(id="upload-bar"):
                yield PathInput(
                    placeholder="Pfad zur Datei – Tab vervollständigt, oder Datei ins Fenster ziehen",
                    suggester=PathSuggester(),
                    id="path",
                )
                yield Button("Hochladen", variant="success", id="upload")
            with Horizontal(id="transfer"):
                yield Label("Bereit", id="transfer-label")
                yield ProgressBar(id="progress", show_eta=False)
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#files", DataTable)
        table.add_column("Name", key="name")
        table.add_column("Grösse", key="size")
        table.add_column("Geändert", key="mtime")
        self.query_one("#main").display = False
        self.query_one("#user", Input).focus()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Vor dem Login die Datei-Aktionen ausblenden."""
        if action in ("download", "upload", "refresh", "focus_path", "focus_files", "help") and not self.logged_in:
            return False
        return True

    # ---------- Login ----------

    @on(Input.Submitted, "#user")
    def user_submitted(self) -> None:
        self.query_one("#password", Input).focus()

    @on(Input.Submitted, "#password")
    @on(Button.Pressed, "#login")
    def login(self) -> None:
        user = self.query_one("#user", Input).value.strip()
        password = self.query_one("#password", Input).value
        error_label = self.query_one("#login-error", Label)
        if not user or not password:
            error_label.update("Benutzer und Passwort eingeben")
            return
        try:
            self.client.login(user, password)
            files = self.client.list_files()
        except ERRORS as error:
            error_label.update(str(error))
            self.query_one("#password", Input).value = ""
            self.query_one("#password", Input).focus()
            return
        self.logged_in = True
        self.sub_title = f"{user} @ {self.client.host}:{self.client.port}"
        self.query_one("#login-wrap").display = False
        self.query_one("#main").display = True
        self.refresh_bindings()
        self._fill_table(files)
        self.query_one("#files", DataTable).focus()
        self.notify(f"Willkommen, {user}!")

    # ---------- Dateiliste ----------

    def _fill_table(self, files: list[FileInfo]) -> None:
        table = self.query_one("#files", DataTable)
        table.clear()
        for file in files:
            table.add_row(
                file.name,
                Text(human_size(file.size), justify="right"),
                datetime.fromtimestamp(file.mtime).strftime("%d.%m.%Y %H:%M"),
                key=file.name,
            )
        self.query_one("#server-pane").border_subtitle = f"{len(files)} Dateien"

    def action_refresh(self) -> None:
        if self.busy:
            self.notify("Warte, bis die Übertragung fertig ist", severity="warning")
            return
        try:
            files = self.client.list_files()
        except ERRORS as error:
            self.notify(str(error), severity="error", title="Liste")
            return
        self._fill_table(files)
        self.notify(f"{len(files)} Dateien auf dem Server", title="Aktualisiert", timeout=2)

    # ---------- Navigation ----------

    def action_focus_local(self) -> None:
        self.query_one("#local", LocalTree).focus()

    def action_focus_files(self) -> None:
        self.query_one("#files", FilesTable).focus()

    def action_focus_path(self) -> None:
        self.query_one("#path", Input).focus()

    def action_help(self) -> None:
        self.notify(
            "j/k  hoch/runter     g/G  Anfang/Ende\n"
            "h/l  links/öffnen    Tab  Bereich wechseln\n"
            "d    herunterladen   u    hochladen\n"
            "/    Pfad-Feld       Esc  zurück zur Liste\n"
            "r    aktualisieren   q    beenden",
            title="Tasten",
            timeout=8,
        )

    # ---------- Drag & Drop ----------

    async def on_event(self, event: events.Event) -> None:
        """Drag & Drop abfangen, bevor Textual den Paste an ein Widget verteilt.

        Beim Drop schickt das Terminal den Pfad als Paste. Wechselt man dafür in den Finder,
        verliert das Terminal den Fokus und Textual setzt den Fokus auf *nichts* –
        der Paste käme dann bei keinem Widget an. Darum hier zentral in der App.
        Steht der Fokus in einem Eingabefeld, fügt das Input den Text wie gewohnt selbst ein.
        """
        if isinstance(event, events.Paste) and not isinstance(self.focused, Input):
            self.handle_drop(event.text)
            return
        await super().on_event(event)

    def handle_drop(self, text: str) -> None:
        """Gedroppten Pfad ins Pfad-Feld übernehmen."""
        if not self.logged_in or isinstance(self.screen, ModalScreen):
            return
        path = parse_dropped_path(text)
        if path is None or not path.is_file():
            self.notify("Nur Dateien können hochgeladen werden", severity="warning")
            return
        field = self.query_one("#path", Input)
        field.value = str(path)
        field.focus()
        self.notify(f"{path.name} – Enter zum Hochladen", title="Datei übernommen", timeout=3)

    # ---------- Download ----------

    @on(DataTable.RowSelected, "#files")
    def row_selected(self) -> None:
        self.action_download()

    def action_download(self) -> None:
        table = self.query_one("#files", DataTable)
        if table.row_count == 0:
            self.notify("Keine Datei ausgewählt", severity="warning")
            return
        name = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        if self._start_transfer(f"⬇ {name}"):
            self._download(name)

    @work(thread=True)
    def _download(self, name: str) -> None:
        """Läuft in einem eigenen Thread, damit die TUI nicht einfriert."""
        try:
            path = self.client.get(name, self.local_dir, progress=self._progress)
        except ERRORS as error:
            self.call_from_thread(self._transfer_failed, "Download", error)
        else:
            self.call_from_thread(self._transfer_done, f"Gespeichert: {path}", None)

    # ---------- Upload ----------

    @on(DirectoryTree.FileSelected, "#local")
    def local_file_selected(self, event: DirectoryTree.FileSelected) -> None:
        """Enter auf einer lokalen Datei: Pfad ins Feld übernehmen."""
        self.query_one("#path", Input).value = str(event.path)
        self.query_one("#upload", Button).focus()

    @on(Input.Submitted, "#path")
    @on(Button.Pressed, "#upload")
    def action_upload(self) -> None:
        raw = self.query_one("#path", Input).value.strip()
        if not raw:
            self.notify("Zuerst eine Datei wählen oder einen Pfad eingeben", severity="warning")
            self.query_one("#path", Input).focus()
            return
        source = parse_dropped_path(raw)
        if source is None or not source.is_file():
            self.notify(f"Keine Datei: {source}", severity="error")
            return
        self._start_upload(source, overwrite=False)

    def _start_upload(self, source: Path, overwrite: bool) -> None:
        if self._start_transfer(f"⬆ {source.name}"):
            self._upload(source, overwrite)

    @work(thread=True)
    def _upload(self, source: Path, overwrite: bool) -> None:
        try:
            self.client.put(source, overwrite=overwrite, progress=self._progress)
            files = self.client.list_files()
        except RemoteError as error:
            if error.code == "EXISTS" and not overwrite:
                self.call_from_thread(self._transfer_reset)
                self.call_from_thread(self._ask_overwrite, source)
            else:
                self.call_from_thread(self._transfer_failed, "Upload", error)
        except ERRORS as error:
            self.call_from_thread(self._transfer_failed, "Upload", error)
        else:
            self.call_from_thread(self._transfer_done, f"Hochgeladen: {source.name}", files)

    def _ask_overwrite(self, source: Path) -> None:
        def answered(yes: bool | None) -> None:
            if yes:
                self._start_upload(source, overwrite=True)

        self.push_screen(ConfirmScreen(f"'{source.name}' existiert schon auf dem Server.\nÜberschreiben?"), answered)

    # ---------- Fortschritt (gemeinsam für Up- und Download) ----------

    def _start_transfer(self, text: str) -> bool:
        if self.busy:
            self.notify("Es läuft schon eine Übertragung", severity="warning")
            return False
        self.busy = True
        self._last_percent = -1
        self.query_one("#transfer-label", Label).update(text)
        self.query_one("#progress", ProgressBar).update(total=None, progress=0)
        return True

    def _progress(self, done: int, total: int) -> None:
        """Wird vom Client im Worker-Thread aufgerufen, nur bei neuem Prozent an die TUI weitergeben."""
        percent = done * 100 // total if total else 100
        if percent != self._last_percent:
            self._last_percent = percent
            self.call_from_thread(self.query_one("#progress", ProgressBar).update, total=total, progress=done)

    def _transfer_done(self, message: str, files: list[FileInfo] | None) -> None:
        self.busy = False
        self.query_one("#progress", ProgressBar).update(total=1, progress=1)
        self.query_one("#transfer-label", Label).update(f"✔ {message}")
        if files is not None:
            self._fill_table(files)
        self.notify(message)

    def _transfer_failed(self, what: str, error: Exception) -> None:
        self.busy = False
        self.query_one("#transfer-label", Label).update(f"✘ {what} fehlgeschlagen")
        self.query_one("#progress", ProgressBar).update(total=1, progress=0)
        self.notify(str(error), severity="error", title=what)

    def _transfer_reset(self) -> None:
        self.busy = False
        self.query_one("#transfer-label", Label).update("Bereit")
        self.query_one("#progress", ProgressBar).update(total=1, progress=0)
