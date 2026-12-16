"""Benutzerverwaltung: Passwörter nur als Salt und scrypt-Hash in users.json."""

from pathlib import Path


def add_user(users_file: Path, name: str, password: str) -> None:
    """Legt einen Benutzer an. Wirft ValueError, wenn es ihn schon gibt."""
    raise NotImplementedError


def check_login(users_file: Path, name: str, password: str) -> bool:
    """True, wenn Name und Passwort stimmen."""
    raise NotImplementedError
