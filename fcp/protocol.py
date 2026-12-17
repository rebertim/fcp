"""Frames und Nachrichtentypen. Gemeinsam für Server und Client.

Einziges Modul, das das Byte-Format kennt. Siehe docs/SPEC.md, Kapitel 3 und 4.
"""

import json
import struct
import socket
from dataclasses import dataclass
from enum import IntEnum

DEFAULT_PORT = 5050
MAGIC = b"FC"
VERSION = 1
HEADER_FORMAT = "!2sBBI"  # magic, version, type, payload length
MAX_PAYLOAD = 1024 * 1024
CHUNK_SIZE = 64 * 1024


class MessageType(IntEnum):
    # Anfragen des Clients
    LOGIN = 0x01
    LIST = 0x02
    GET = 0x03
    PUT = 0x04
    QUIT = 0x05
    # Antworten des Servers
    OK = 0x10
    ERROR = 0x11
    # Dateiübertragung, beide Richtungen
    DATA = 0x20
    END = 0x21


class ProtocolError(Exception):
    """Die Gegenseite hat ungültige Bytes oder eine unerwartete Nachricht gesendet."""


class RemoteError(Exception):
    """Die Gegenseite hat mit ERROR geantwortet."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


@dataclass(frozen=True)
class Frame:
    type: MessageType
    payload: bytes = b""


def recv_exact(sock: socket.socket, size: int) -> bytes:
    """Liest genau size Bytes. Wirft ConnectionError, wenn die Verbindung vorher endet."""
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise ConnectionError("Verbindung wurde geschlossen")
        data += chunk
    return data


def send_frame(sock: socket.socket, type: MessageType, payload: bytes = b"") -> None:
    """Sendet Header und Payload."""
    header = struct.pack(HEADER_FORMAT, MAGIC, VERSION, type, len(payload))
    sock.sendall(header + payload)


def recv_frame(sock: socket.socket) -> Frame:
    """Liest und prüft einen Frame. Wirft ProtocolError bei ungültigem Header."""
    header = recv_exact(sock, struct.calcsize(HEADER_FORMAT))
    magic, version, type_, length = struct.unpack(HEADER_FORMAT, header)
    if magic != MAGIC:
        raise ProtocolError("MAGIC does not match")
    if version != VERSION:
        raise ProtocolError("VERSION mismatch")
    try:
        message_type = MessageType(type_)
    except ValueError:
        raise ProtocolError(f"Unknown message type: {type_}")
    if length > MAX_PAYLOAD:
        raise ProtocolError("Payload too large")
    payload = recv_exact(sock, length)
    return Frame(type=message_type, payload=payload)


def send_json(sock: socket.socket, type: MessageType, data: dict) -> None:
    payload = json.dumps(data).encode("utf-8")
    send_frame(sock, type, payload)

def parse_json(frame: Frame) -> dict:
    """Liest die Payload als JSON-Objekt. Wirft ProtocolError, wenn das nicht geht."""
    try:
        data = json.loads(frame.payload)
    except ValueError:
        raise ProtocolError("Invalid JSON")
    if not isinstance(data, dict):
        raise ProtocolError("JSON must be an object")
    return data
