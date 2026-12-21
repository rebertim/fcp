"""TCP-Server: nimmt Verbindungen an, ein Thread pro Client."""
import hashlib
import socket
import threading
import ssl
import tempfile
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
                threading.Thread(
                    target=self._handle_client, args=(conn, address), daemon=True
                ).start()

    def _handle_client(self, conn: socket.socket, address: tuple) -> None:
        """Bedient einen Client in seinem eigenen Thread."""
        print("Verbunden:", address)
        if self.context is not None:
            try:
                conn = self.context.wrap_socket(conn, server_side=True)
            except (ssl.SSLError, OSError) as error:
                print("TLS-Handshake fehlgeschlagen:", address, error)
                conn.close()
                return
        with conn:
            ClientSession(conn, self.root, self.users_file).run()
        print("Getrennt:", address)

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
                elif frame.type == MessageType.GET or frame.type == MessageType.PUT:
                    try:
                        if frame.type == MessageType.GET:
                            self.handle_get(parse_json(frame))
                        if frame.type == MessageType.PUT:
                            self.handle_put(parse_json(frame))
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
        path = safe_path(self.root, str(request.get("name", "")))
        if path.is_dir() or (path.exists() and not request.get("overwrite", False)):
            raise StorageError("EXISTS", "file already exists")
        size = request.get("size")
        if not isinstance(size, int) or size < 0:
            raise ProtocolError("invalid size")
        with tempfile.NamedTemporaryFile(dir=self.root, prefix=".", suffix=".part", delete=False) as file:
            part = Path(file.name)
        try:
            send_json(self.sock, MessageType.OK, {})
            digest = hashlib.sha256()
            received = 0
            with part.open("wb") as file:
                while (frame := recv_frame(self.sock)).type == MessageType.DATA:
                    received += len(frame.payload)
                    if received > size:
                        raise ProtocolError("more data than announced")
                    file.write(frame.payload)
                    digest.update(frame.payload)
            if frame.type != MessageType.END:
                raise ProtocolError("expected END")
            if received != size or digest.hexdigest() != parse_json(frame).get("sha256"):
                raise StorageError("HASH_MISMATCH", "file is damaged")
            part.replace(path)
            send_json(self.sock, MessageType.OK, {})
        finally:
            part.unlink(missing_ok=True)