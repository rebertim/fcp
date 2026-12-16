"""Client-Seite des Protokolls. Ohne print() und ohne TUI, damit es testbar bleibt."""

import ssl
from collections.abc import Callable
from pathlib import Path

from fcp.storage import FileInfo

Progress = Callable[[int, int], None]  # (übertragene Bytes, Gesamtgrösse)


class Client:
    def __init__(self, host: str, port: int, context: ssl.SSLContext | None = None) -> None:
        self.host = host
        self.port = port
        self.context = context

    def connect(self) -> None:
        raise NotImplementedError

    def close(self) -> None:
        """QUIT senden und Socket schliessen."""
        raise NotImplementedError

    def login(self, user: str, password: str) -> None:
        """Wirft RemoteError, wenn der Server das Login ablehnt."""
        raise NotImplementedError

    def list_files(self) -> list[FileInfo]:
        raise NotImplementedError

    def get(self, name: str, target_dir: Path, progress: Progress | None = None) -> Path:
        """Lädt eine Datei herunter, prüft den Hash und gibt den Zielpfad zurück."""
        raise NotImplementedError

    def put(self, source: Path, overwrite: bool = False, progress: Progress | None = None) -> None:
        """Lädt eine lokale Datei hoch."""
        raise NotImplementedError
