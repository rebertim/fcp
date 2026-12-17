"""Zugriff auf den freigegebenen Ordner. Kennt keine Sockets."""
from dataclasses import dataclass
from pathlib import Path

class StorageError(Exception):
    """Dateifehler mit einem Fehlercode aus docs/SPEC.md, Kapitel 6."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class FileInfo:
    name: str
    size: int
    mtime: float


def safe_path(root: Path, name: str) -> Path:
    """Wandelt einen Dateinamen aus dem Netz in einen Pfad direkt in root um.

    Wirft StorageError("BAD_NAME"), wenn der Name aus root hinausführt.
    """
    if name == "" or name.startswith("."):
        raise StorageError("BAD_NAME", "filename cannot be empty or start with a dot")
    if "/" in name or "\\" in name or "\0" in name:
        raise StorageError("BAD_NAME", "filename contains forbidden characters")
    if len(name.encode("utf-8")) > 255:
        raise StorageError("BAD_NAME", "filename cannot be longer than 255 bytes")
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise StorageError("BAD_NAME", "filename cannot be out of bound")
    return path

def list_files(root: Path) -> list[FileInfo]:
    """Alle sichtbaren, normalen Dateien in root, nach Name sortiert."""
    files = []
    for entry in root.iterdir():
        if not entry.is_file() or entry.name.startswith("."):
            continue
        info = entry.stat()
        files.append(FileInfo(name=entry.name, size=info.st_size, mtime=info.st_mtime))
    return sorted(files, key=lambda file: file.name)

def sha256_file(path: Path) -> str:
    """SHA-256 als Hex-String. Liest in Blöcken, nie die ganze Datei auf einmal."""
    raise NotImplementedError
