"""Client-Seite des Protokolls. Ohne print() und ohne TUI, damit es testbar bleibt."""
import hashlib
import ssl
from collections.abc import Callable
from pathlib import Path
import socket
from fcp.protocol import Frame, MessageType, ProtocolError, RemoteError, parse_json, recv_frame, send_json

from fcp.storage import FileInfo, safe_path

Progress = Callable[[int, int], None]  # (übertragene Bytes, Gesamtgrösse)


class Client:
    def __init__(self, host: str, port: int, context: ssl.SSLContext | None = None) -> None:
        self.host = host
        self.port = port
        self.context = context

    def connect(self) -> None:
        self.sock = socket.create_connection((self.host, self.port))

    def _receive(self) -> Frame:
        """Liest eine Antwort. Wirft RemoteError, wenn der Server ERROR sendet."""
        frame = recv_frame(self.sock)
        if frame.type == MessageType.ERROR:
            error = parse_json(frame)
            raise RemoteError(error["code"], error["message"])
        return frame

    def close(self) -> None:
        """QUIT senden und Socket schliessen."""
        send_json(self.sock, MessageType.QUIT, {})
        self.sock.close()

    def login(self, user: str, password: str) -> None:
        """Wirft RemoteError, wenn der Server das Login ablehnt."""
        send_json(self.sock, MessageType.LOGIN, {"user": user, "password": password})
        frame = self._receive()
        if frame.type != MessageType.OK:
            raise ProtocolError("Unerwartete Antwort")

    def list_files(self) -> list[FileInfo]:
        send_json(self.sock, MessageType.LIST, {})
        frame = self._receive()
        if frame.type != MessageType.OK:
            raise ProtocolError("Unerwartete Antwort")
        data = parse_json(frame)
        return [FileInfo(**file) for file in data["files"]]

    def get(self, name: str, target_dir: Path, progress: Progress | None = None) -> Path:
        """Lädt eine Datei herunter, prüft den Hash und gibt den Zielpfad zurück."""
        target_dir.mkdir(exist_ok=True, parents=True)
        target = safe_path(target_dir, name)
        part = target.with_name(target.name + ".part")
        send_json(self.sock, MessageType.GET, {"name": name})
        frame = self._receive()
        if frame.type != MessageType.OK:
            raise ProtocolError("Something went wrong")
        size = parse_json(frame)["size"]
        digest = hashlib.sha256()
        recieved = 0
        with part.open("wb") as file:
            while (frame := self._receive()).type == MessageType.DATA:
                file.write(frame.payload)
                digest.update(frame.payload)
                recieved += len(frame.payload)
                if progress:
                    progress(recieved, size)
        if frame.type != MessageType.END:
            part.unlink()
            raise ProtocolError("unexpected response")
        if recieved != size or digest.hexdigest() != parse_json(frame).get("sha256"):
            part.unlink()
            raise ProtocolError("file is damaged")
        part.replace(target)
        return target


    def put(self, source: Path, overwrite: bool = False, progress: Progress | None = None) -> None:
        """Lädt eine lokale Datei hoch."""
        raise NotImplementedError
