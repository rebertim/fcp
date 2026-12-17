"""Benutzerverwaltung: Passwörter nur als Salt und scrypt-Hash in users.json."""

from dataclasses import dataclass, field
from pathlib import Path
import os
import hashlib
import json
import hmac


@dataclass
class User:
    name: str
    password_hash: bytes = field(repr=False)
    salt: bytes = field(repr=False)

    def to_dict(self) -> dict[str, str]:
        """Für JSON: Bytes werden zu Hex-Text."""
        return {
            "name": self.name,
            "password_hash": self.password_hash.hex(),
            "salt": self.salt.hex(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> "User":
        """Gegenstück zu to_dict."""
        return cls(
            name=data["name"],
            password_hash=bytes.fromhex(data["password_hash"]),
            salt=bytes.fromhex(data["salt"]),
        )


def load_users(users_file: Path) -> list[User]:
    """Alle Benutzer aus der Datei. Leere Liste, wenn es sie noch nicht gibt."""
    if not users_file.exists():
        return []
    data = json.loads(users_file.read_text(encoding="utf-8"))
    return [User.from_dict(entry) for entry in data]


def add_user(users_file: Path, name: str, password: str) -> None:
    """Legt einen Benutzer an. Wirft ValueError, wenn es ihn schon gibt."""
    users = load_users(users_file)
    if any(user.name == name for user in users):
        raise ValueError(f"Benutzer '{name}' existiert bereits")

    salt = os.urandom(16)
    password_hash = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    users.append(User(name=name, password_hash=password_hash, salt=salt))

    data = [user.to_dict() for user in users]
    users_file.write_text(json.dumps(data, indent=2), encoding="utf-8")


def check_login(users_file: Path, name: str, password: str) -> bool:
    """True, wenn Name und Passwort stimmen."""
    users = load_users(users_file)
    for user in users:
        if user.name == name:
            new_hash = hashlib.scrypt(
                password.encode(), salt=user.salt, n=2**14, r=8, p=1
            )
            return hmac.compare_digest(new_hash, user.password_hash)
    return False
