"""TCP-Server: nimmt Verbindungen an, ein Thread pro Client."""
import hashlib
import socket
import ssl
from pathlib import Path
from dataclasses import asdict
from fcp.protocol import (
    MessageType,
    ProtocolError,
    recv_frame,
    send_json,
    parse_json,
    CHUNK_SIZE, send_frame,
)
from fcp.storage import list_files, safe_path, StorageError
from fcp.auth import check_login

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
        with socket.socket() as server:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind((self.host, self.port))
            server.listen()
            print(f"Server läuft auf {self.host}:{self.port}")
            while True:
                conn, address = server.accept()
                with conn:
                    print("Verbunden:", address)
                    ClientSession(conn, self.root, self.users_file).run()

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
        try:
            while True:
                frame = recv_frame(self.sock)
                if frame.type == MessageType.LOGIN:
                    self.handle_login(parse_json(frame))
                elif frame.type == MessageType.QUIT:
                    return
                elif self.user is None:
                    send_json(
                        self.sock, MessageType.ERROR,
                        {"code": "NOT_LOGGED_IN", "message": "Bitte zuerst anmelden"}
                    )
                elif frame.type == MessageType.LIST:
                    self.handle_list()
                elif frame.type == MessageType.GET:
                    try:
                        self.handle_get(parse_json(frame))
                    except StorageError as error:
                        send_json(
                            self.sock,
                            MessageType.ERROR,
                            {"code": error.code, "message": str(error)}
                        )
                else:
                    raise ProtocolError("Unerwartete Nachricht")
        except ProtocolError as error:
            send_json(
                self.sock,
                MessageType.ERROR,
                {"code": "PROTOCOL", "message": str(error)}
            )
        except ConnectionError:
            print("Client hat die Verbindung getrennt")

    def handle_login(self, request: dict) -> None:
        user = str(request.get("user", ""))
        password = str(request.get("password", ""))
        if check_login(self.users_file, user, password):
            self.user = user
            send_json(self.sock, MessageType.OK, {})
        else:
            send_json(
                self.sock, MessageType.ERROR,
                {"code": "AUTH_FAILED", "message": "Name oder Passwort falsch"}
            )


    def handle_list(self) -> None:
        files = list_files(self.root)
        send_json(self.sock, MessageType.OK, {"files": [asdict(file) for file in files]})

    def handle_get(self, request: dict) -> None:
        path = safe_path(self.root, str(request.get("name", "")))
        if not path.is_file():
            raise StorageError("NOT_FOUND", "file not found")
        send_json(self.sock, MessageType.OK, {"size": path.stat().st_size})
        digest = hashlib.sha256()
        with path.open("rb") as file:
            while chunk := file.read(CHUNK_SIZE):
                digest.update(chunk)
                send_frame(self.sock, MessageType.DATA, chunk)
        send_json(self.sock, MessageType.END, {"sha256": digest.hexdigest()})

    def handle_put(self, request: dict) -> None:
        raise NotImplementedError
