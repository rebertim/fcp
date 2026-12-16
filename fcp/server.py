"""TCP-Server: nimmt Verbindungen an, ein Thread pro Client."""

import socket
import ssl
from pathlib import Path


class Server:
    def __init__(
        self,
        host: str,
        port: int,
        root: Path,
        users_file: Path,
        context: ssl.SSLContext | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.root = root
        self.users_file = users_file
        self.context = context

    def serve_forever(self) -> None:
        """Socket öffnen, accept()-Schleife, pro Client einen Thread starten."""
        raise NotImplementedError

    def stop(self) -> None:
        """Listening-Socket schliessen, damit serve_forever() endet."""
        raise NotImplementedError


class ClientSession:
    """Eine Verbindung auf Serverseite. Zustände: siehe docs/SPEC.md, Kapitel 5."""

    def __init__(self, sock: socket.socket, root: Path, users_file: Path) -> None:
        self.sock = sock
        self.root = root
        self.users_file = users_file
        self.user: str | None = None

    def run(self) -> None:
        """Frames lesen und an die handle_-Methoden verteilen, bis die Verbindung endet."""
        raise NotImplementedError

    def handle_login(self, request: dict) -> None:
        raise NotImplementedError

    def handle_list(self) -> None:
        raise NotImplementedError

    def handle_get(self, request: dict) -> None:
        raise NotImplementedError

    def handle_put(self, request: dict) -> None:
        raise NotImplementedError
