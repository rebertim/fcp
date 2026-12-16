"""TLS-Kontexte für Server und Client."""

import ssl
from pathlib import Path


def server_context(cert: Path, key: Path) -> ssl.SSLContext:
    """Kontext mit Zertifikat und privatem Schlüssel des Servers."""
    raise NotImplementedError


def client_context(ca: Path) -> ssl.SSLContext:
    """Kontext, der nur dem Zertifikat in ca vertraut."""
    raise NotImplementedError
