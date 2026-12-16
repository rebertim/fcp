# FCP - File Copy Protocol

Kopiert Dateien über TCP von einem Host zum anderen. Der Server gibt einen Ordner frei, der Client bedient ihn über ein Text User Interface.

> **Stand:** Grundgerüst. `server`, `client` und `adduser` sind noch nicht implementiert. Die Befehle unter «Benutzung» zeigen das Ziel.

## Installation

Braucht Python 3.11 oder neuer. Unter Debian zusätzlich `sudo apt install python3-venv`.

```bash
git clone https://github.com/rebertim/fcp.git
cd fcp
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Benutzung

**1. Zertifikat erstellen** (einmalig, auf dem Server). Für den Zugriff von einem anderen Rechner die IP des Servers ergänzen, zum Beispiel `,IP:192.168.1.10`.

```bash
mkdir -p certs
openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
  -keyout certs/server.key -out certs/server.crt \
  -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
```

**2. Benutzer anlegen**

```bash
python main.py adduser tim
```

**3. Server starten**

```bash
python main.py server --dir shared
```

Mit `--host 0.0.0.0` ist er auch von anderen Rechnern erreichbar.

**4. Client starten**, in einem zweiten Terminal

```bash
python main.py client --host 127.0.0.1
```

Auf einem anderen Rechner braucht der Client eine Kopie von `certs/server.crt`. Die Datei `server.key` bleibt immer auf dem Server.

Alle Optionen zeigt `python main.py server --help` oder `python main.py client --help`.

## Tests

```bash
python -m pytest
```

## Dokumentation

- [Spezifikation des Protokolls](docs/SPEC.md)
- [Projektplan](docs/PLAN.md)
