# FCP – File Copy Protocol

Kopiert Dateien über TCP von einem Rechner zum anderen. Der Server gibt einen Ordner frei, Clients melden sich an und laden über ein Text User Interface Dateien herunter und hoch. Die Verbindung ist mit TLS 1.3 verschlüsselt, jede Datei wird mit SHA-256 geprüft, und beliebig viele Benutzer können gleichzeitig arbeiten.

Dieses README erklärt Installation und Bedienung und danach, wie FCP aufgebaut ist und was im Code passiert, von der Taste in der TUI bis zum Byte auf der Leitung. Die genauen Regeln des Protokolls stehen in der [Spezifikation](docs/SPEC.md), der Ablauf des Projekts im [Projektplan](docs/PLAN.md).

**Inhalt**

1. [Installation](#1-installation)
2. [Benutzung (CLI)](#2-benutzung-cli)
3. [Tests](#3-tests)
4. [Überblick](#4-überblick)
5. [Module und Schichten](#5-module-und-schichten)
6. [Verbindungsaufbau und Threads](#6-verbindungsaufbau-und-threads)
7. [Der Frame](#7-der-frame)
8. [Eine komplette Sitzung](#8-eine-komplette-sitzung)
9. [Download (GET)](#9-download-get)
10. [Upload (PUT)](#10-upload-put)
11. [Zustände einer Verbindung](#11-zustände-einer-verbindung)
12. [Benutzer und Login](#12-benutzer-und-login)
13. [Sicherheit](#13-sicherheit)
14. [Fehlerbehandlung](#14-fehlerbehandlung)
15. [Die TUI](#15-die-tui)
16. [Stand gegenüber der Spezifikation](#16-stand-gegenüber-der-spezifikation)

---

## 1. Installation

Braucht Python 3.11 oder neuer. Unter Debian zusätzlich `sudo apt install python3-venv`.

```bash
git clone https://github.com/rebertim/fcp.git
cd fcp
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

In jedem neuen Terminal zuerst `source .venv/bin/activate`, sonst fehlen `python` und die Pakete.

---

## 2. Benutzung (CLI)

Alles läuft über `main.py` mit drei Unterbefehlen:

```text
python main.py server    Server starten
python main.py client    TUI-Client starten
python main.py adduser   Benutzer anlegen
```

`python main.py <befehl> --help` zeigt alle Optionen.

### Schnellstart auf einem Rechner

**1. Zertifikat erstellen** (einmalig):

```bash
mkdir -p certs
openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
  -keyout certs/server.key -out certs/server.crt \
  -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
```

**2. Benutzer anlegen** (das Passwort wird verdeckt abgefragt):

```bash
python main.py adduser tim
```

**3. Server starten:**

```bash
python main.py server
```

**4. Client starten**, in einem zweiten Terminal:

```bash
python main.py client
```

In der TUI mit Benutzer und Passwort anmelden. Mit `?` erscheint die Tastenübersicht, siehe [Kapitel 15](#15-die-tui).

### `server`

```bash
python main.py server [--host HOST] [--port PORT] [--dir DIR] [--users USERS] [--cert CERT] [--key KEY] [--insecure]
```

| Option | Standard | Bedeutung |
|---|---|---|
| `--host` | `127.0.0.1` | Adresse, auf der der Server lauscht. `127.0.0.1` = nur dieser Rechner, `0.0.0.0` = auch aus dem Netzwerk |
| `--port` | `5050` | TCP-Port |
| `--dir` | `shared` | freigegebener Ordner. Nur Dateien direkt darin sind sichtbar, keine Unterordner |
| `--users` | `users.json` | Benutzerdatei, angelegt mit `adduser` |
| `--cert` | `certs/server.crt` | TLS-Zertifikat |
| `--key` | `certs/server.key` | privater Schlüssel zum Zertifikat |
| `--insecure` | aus | ohne TLS, nur zum Testen. Der Client muss dann auch `--insecure` verwenden |

Der Server schreibt jede Verbindung ins Terminal (`Verbunden`, `Getrennt`, fehlgeschlagene TLS-Handshakes) und läuft, bis er mit `Ctrl+C` beendet wird.

### `client`

```bash
python main.py client [--host HOST] [--port PORT] [--dir DIR] [--ca CA] [--insecure]
```

| Option | Standard | Bedeutung |
|---|---|---|
| `--host` | `127.0.0.1` | Adresse des Servers. Muss im Zertifikat stehen (`localhost`, `127.0.0.1` oder die IP, die beim Erstellen ergänzt wurde) |
| `--port` | `5050` | Port des Servers |
| `--dir` | `downloads` | lokaler Ordner für Downloads. Wird bei Bedarf angelegt |
| `--ca` | `certs/server.crt` | Zertifikat, dem der Client vertraut |
| `--insecure` | aus | ohne TLS. Nur gegen einen Server mit `--insecure` |

### `adduser`

```bash
python main.py adduser NAME [--users USERS]
```

| Option | Standard | Bedeutung |
|---|---|---|
| `NAME` | – | Benutzername |
| `--users` | `users.json` | Datei, in die der Benutzer geschrieben wird. Muss dieselbe sein wie beim Server |

Das Passwort wird mit `getpass` abgefragt und erscheint weder auf dem Bildschirm noch in der Shell-History. Gespeichert werden nur Salt und scrypt-Hash, siehe [Kapitel 12](#12-benutzer-und-login). Einen Namen, den es schon gibt, lehnt `adduser` ab.

### Beispiele

**Mehrere Benutzer gleichzeitig:** einfach mehrere Clients in eigenen Terminals starten. Jeder bekommt auf dem Server einen eigenen Thread.

```bash
python main.py adduser anna
python main.py client
```

**Über das Netzwerk:** Beim Erstellen des Zertifikats die IP des Servers ergänzen, zum Beispiel `-addext "subjectAltName=DNS:localhost,IP:127.0.0.1,IP:192.168.1.10"`. Dann:

```bash
# auf dem Server
python main.py server --host 0.0.0.0

# auf dem Client, mit einer Kopie von certs/server.crt
python main.py client --host 192.168.1.10 --ca server.crt
```

`server.key` bleibt immer auf dem Server und wird nie kopiert.

**Anderer Ordner und Port:**

```bash
python main.py server --dir ~/Freigabe --port 6000
python main.py client --port 6000 --dir ~/Downloads/fcp
```

**Ohne TLS** (zum Beispiel um den Verkehr in Wireshark lesbar zu zeigen):

```bash
python main.py server --insecure
python main.py client --insecure
```

### Häufige Fehler

| Meldung | Ursache | Lösung |
|---|---|---|
| `command not found: python` | virtuelle Umgebung nicht aktiv | `source .venv/bin/activate` |
| `module 'hashlib' has no attribute 'scrypt'` | Python zu alt oder ohne OpenSSL | Python 3.11+ verwenden, `.venv` neu anlegen |
| `FileNotFoundError: certs/server.crt` | Zertifikat fehlt | Schritt 1 im Schnellstart |
| `Connection refused` | Server läuft nicht oder anderer Port | Server starten, `--port` prüfen |
| `CERTIFICATE_VERIFY_FAILED` / `Hostname mismatch` | falsches Zertifikat bei `--ca`, oder `--host` steht nicht im Zertifikat | richtiges `server.crt` kopieren, IP beim Erstellen ergänzen |
| Server meldet `TLS-Handshake fehlgeschlagen` | nur eine Seite mit `--insecure` | beide mit oder beide ohne `--insecure` |
| `AUTH_FAILED` in der TUI | Name oder Passwort falsch | `adduser`, gleiche `--users`-Datei wie der Server |

---

## 3. Tests

```bash
python -m pytest
```

---

## 4. Überblick

FCP (File Copy Protocol) kopiert Dateien zwischen zwei Rechnern. Ein **Server** gibt genau einen Ordner frei. Beliebig viele **Clients** melden sich an, sehen die Dateien und laden sie herunter oder hoch.

```mermaid
flowchart LR
    subgraph PC1["Rechner A"]
        C1["Client mit TUI<br/>Benutzer tim"]
    end
    subgraph PC2["Rechner B"]
        C2["Client mit TUI<br/>Benutzer anna"]
    end
    subgraph SRV["Server"]
        S["FCP-Server<br/>Port 5050"]
        D[("shared/<br/>freigegebener Ordner")]
        U[("users.json<br/>Salt + scrypt-Hash")]
        S --- D
        S --- U
    end
    C1 <-- "TCP + TLS 1.3" --> S
    C2 <-- "TCP + TLS 1.3" --> S
```

| Funktion | Umsetzung |
|---|---|
| Dateien anzeigen | `LIST` |
| Dateien kopieren | `GET` (Download), `PUT` (Upload) |
| Transport | TCP, Port 5050 |
| Oberfläche | TUI mit [Textual](https://textual.textualize.io/) |
| Erweiterung: Hash-Prüfung | SHA-256 über die ganze Datei |
| Erweiterung: Verschlüsselung | TLS 1.3 mit eigenem Zertifikat |
| Erweiterung: Mehrere Benutzer | ein Thread pro Client |
| Erweiterung: Login | Benutzername + Passwort, gespeichert als scrypt-Hash |

---

## 5. Module und Schichten

Der Code ist in Module aufgeteilt, jedes mit genau einer Aufgabe. Wichtigste Regel: **Nur `protocol.py` kennt das Byte-Format.** Server und Client rufen nur `send_json`, `send_frame` und `recv_frame` auf.

```mermaid
flowchart TB
    main["main.py<br/>Kommandozeile: server, client, adduser"]

    subgraph client_side["Client-Seite"]
        tui["tui.py<br/>FcpApp: Fenster, Tasten, Fortschritt"]
        client["client.py<br/>Client: login, list_files, get, put"]
    end

    subgraph server_side["Server-Seite"]
        server["server.py<br/>Server: accept-Schleife<br/>ClientSession: handle_login/list/get/put"]
        auth["auth.py<br/>add_user, check_login"]
        storage["storage.py<br/>safe_path, list_files"]
    end

    protocol["protocol.py<br/>Frame, MessageType, send_frame, recv_frame"]
    tls["tls.py<br/>server_context, client_context"]

    main --> tui
    main --> server
    main --> auth
    main --> tls
    tui --> client
    client --> protocol
    client --> storage
    server --> protocol
    server --> auth
    server --> storage
```

| Modul | Aufgabe | Kennt Sockets? |
|---|---|---|
| `main.py` | Argumente lesen, Kontexte bauen, Server oder Client starten | nein |
| `fcp/protocol.py` | Frames packen und lesen, Nachrichtentypen, Fehlerklassen | ja |
| `fcp/server.py` | Verbindungen annehmen, pro Client einen Thread, Anfragen beantworten | ja |
| `fcp/client.py` | Anfragen senden, Antworten prüfen, Dateien schreiben | ja |
| `fcp/storage.py` | Dateinamen prüfen, Ordner auflisten | nein |
| `fcp/auth.py` | Benutzer anlegen und prüfen | nein |
| `fcp/tls.py` | TLS-Einstellungen für beide Seiten | nein |
| `fcp/tui.py` | Oberfläche, ruft nur `Client` auf | nein |

### Schichtenmodell

Jede Schicht benutzt nur die darunterliegende. Darum konnte TLS später eingebaut werden, ohne dass sich `protocol.py`, `ClientSession` oder die TUI geändert haben: Ein `SSLSocket` hat dieselben Methoden (`sendall`, `recv`) wie ein normaler Socket.

```mermaid
flowchart TB
    A["Anwendung<br/>tui.py: Taste d, u, r"]
    B["FCP-Logik<br/>client.py / server.py: LOGIN, LIST, GET, PUT"]
    C["Frames<br/>protocol.py: Header + Payload"]
    D["Verschlüsselung<br/>ssl.SSLSocket, TLS 1.3"]
    E["Transport<br/>TCP-Socket, Port 5050"]
    F["Netzwerk<br/>IP"]
    A --> B --> C --> D --> E --> F
```

---

## 6. Verbindungsaufbau und Threads

### Server: ein Thread pro Client

Der Server hat **einen** Listening-Socket auf Port 5050. `accept()` wartet auf neue Verbindungen und gibt für jede einen **neuen** Socket zurück. Diesen bekommt ein eigener Thread. Der Haupt-Thread geht sofort zurück zu `accept()`.

```mermaid
flowchart TB
    start(["serve_forever()"]) --> bind["socket()<br/>bind(host, 5050)<br/>listen()"]
    bind --> accept["accept()<br/>wartet auf Client"]
    accept -- "conn, address" --> thread["threading.Thread(<br/>target=_handle_client)<br/>.start()"]
    thread --> accept

    thread -.-> h1
    subgraph worker["Thread pro Client: _handle_client"]
        h1["TLS-Handshake<br/>context.wrap_socket(conn, server_side=True)"]
        h1 -- "Fehler" --> fail["Meldung ausgeben,<br/>Socket schliessen"]
        h1 -- "ok" --> run["ClientSession(conn).run()<br/>liest Frames bis QUIT oder Abbruch"]
        run --> close["Socket schliessen"]
    end
```

Warum der TLS-Handshake **im Thread** passiert und nicht in der `accept()`-Schleife: `wrap_socket` wartet, bis der Client antwortet. Ein Client, der sich verbindet und dann nichts sendet, würde in der Schleife alle anderen blockieren. Im eigenen Thread blockiert er nur sich selbst.

### Ports

```mermaid
flowchart LR
    subgraph server["Server 127.0.0.1"]
        L["Listening-Socket<br/>:5050"]
        S1["Socket für Client 1<br/>:5050 ↔ :63976"]
        S2["Socket für Client 2<br/>:5050 ↔ :63977"]
    end
    C1["Client 1<br/>zufälliger Port :63976"] <--> S1
    C2["Client 2<br/>zufälliger Port :63977"] <--> S2
    L -. "accept() erzeugt" .-> S1
    L -. "accept() erzeugt" .-> S2
```

Eine TCP-Verbindung ist eindeutig durch die vier Werte *Client-IP, Client-Port, Server-IP, Server-Port*. Alle Verbindungen laufen über Server-Port 5050, unterscheiden sich aber im Port des Clients, den das Betriebssystem zufällig vergibt.

### Thread-Sicherheit

Jeder Thread hat seine eigene `ClientSession` mit eigenem Socket und eigenem Zustand (`self.user`). Gemeinsam benutzen die Threads nur den Ordner `shared/` und `users.json`, und das nur über das Dateisystem:

- Uploads schreiben in eine **temporäre Datei** mit eindeutigem Namen (`.tmpXYZ.part`). Zwei gleichzeitige Uploads kommen sich also nicht in die Quere.
- Erst die fertige, geprüfte Datei wird mit `os.replace` an ihren Platz verschoben. Das ist atomar: Andere Clients sehen entweder die alte oder die neue Datei, nie eine halbe.
- `list_files` überspringt Dateien, die mit `.` beginnen, also auch die temporären.

---

## 7. Der Frame

TCP liefert einen **Bytestrom** ohne Nachrichtengrenzen. Schickt der Client zwei Nachrichten, kann der Server sie in einem Stück oder in zehn Stücken empfangen. Darum steckt jede Nachricht in einem **Frame**, der vorne sagt, wie lang er ist.

```text
 Byte 0     1     2         3        4 ... 7          8 ...
+-----+-----+---------+--------+------------------+-----------+
| 'F' | 'C' | Version |  Typ   |  Payload-Länge   |  Payload  |
+-----+-----+---------+--------+------------------+-----------+
   2 Bytes    1 Byte    1 Byte   4 Bytes, unsigned   n Bytes
```

In Python ist das Format `struct`-String `"!2sBBI"`:

| Zeichen | Bedeutung | Feld |
|---|---|---|
| `!` | Network Byte Order (Big Endian) | – |
| `2s` | 2 Bytes | Magic `b"FC"` |
| `B` | 1 Byte ohne Vorzeichen | Version `1` |
| `B` | 1 Byte ohne Vorzeichen | Typ, z. B. `0x03` für `GET` |
| `I` | 4 Bytes ohne Vorzeichen | Länge der Payload |

### Beispiel: `GET {"name": "a.txt"}` in Hex

Genau diese 25 Bytes schickt der Client:

```text
46 43 | 01 | 03 | 00 00 00 11 | 7b 22 6e 61 6d 65 22 3a 20 22 61 2e 74 78 74 22 7d
 F  C   v1   GET   Länge = 17   {  "  n  a  m  e  "  :     "  a  .  t  x  t  "  }
└─────────── Header, 8 Bytes ──┘└──────────────── Payload, 17 Bytes ─────────────┘
```

### Senden und Empfangen

```mermaid
flowchart LR
    subgraph senden["send_frame()"]
        s1["struct.pack('!2sBBI',<br/>b'FC', 1, typ, len(payload))"] --> s2["sock.sendall(<br/>header + payload)"]
    end
    subgraph empfangen["recv_frame()"]
        r1["recv_exact(8)<br/>Header lesen"] --> r2{"Magic, Version,<br/>Typ und Länge<br/>gültig?"}
        r2 -- "nein" --> r3["ProtocolError"]
        r2 -- "ja" --> r4["recv_exact(länge)<br/>Payload lesen"]
        r4 --> r5["Frame(typ, payload)"]
    end
    s2 -- "Bytestrom" --> r1
```

- `recv_exact` ruft `recv()` so lange auf, bis genau die gewünschte Anzahl Bytes da ist. Liefert `recv()` leere Bytes, hat die Gegenseite geschlossen: `ConnectionError`.
- Die Länge wird **vor** dem Lesen der Payload geprüft (max. 1 MiB). Ein Angreifer kann also nicht mit einer Längenangabe von 4 GB den Speicher füllen.

### Nachrichtentypen

| Code | Typ | Richtung | Payload |
|---|---|---|---|
| `0x01` | `LOGIN` | Client → Server | `{"user": "tim", "password": "..."}` |
| `0x02` | `LIST` | Client → Server | `{}` |
| `0x03` | `GET` | Client → Server | `{"name": "a.txt"}` |
| `0x04` | `PUT` | Client → Server | `{"name": "a.txt", "size": 1234, "overwrite": false}` |
| `0x05` | `QUIT` | Client → Server | `{}` |
| `0x10` | `OK` | Server → Client | je nach Anfrage |
| `0x11` | `ERROR` | Server → Client | `{"code": "NOT_FOUND", "message": "..."}` |
| `0x20` | `DATA` | beide | rohe Dateibytes, max. 64 KiB |
| `0x21` | `END` | beide | `{"sha256": "..."}` |

Die Codes sind gruppiert: `0x0_` Anfragen, `0x1_` Antworten, `0x2_` Dateiübertragung. Alle Payloads sind JSON, ausser `DATA`: Dateien werden roh übertragen, ohne Umweg über Text.

---

## 8. Eine komplette Sitzung

Vom Start des Clients bis zum Beenden. Der TLS-Handshake passiert einmal am Anfang, danach ist alles verschlüsselt.

```mermaid
sequenceDiagram
    autonumber
    participant T as TUI
    participant C as Client
    participant S as Server (Thread)

    Note over C,S: TCP-Verbindung (create_connection / accept)
    C->>S: TLS ClientHello
    S->>C: TLS ServerHello + Zertifikat
    Note over C: Prüft Zertifikat gegen certs/server.crt<br/>und Hostname (localhost / 127.0.0.1)
    Note over C,S: ab hier alles verschlüsselt

    T->>C: login("tim", "pw")
    C->>S: LOGIN {"user": "tim", "password": "pw"}
    Note over S: check_login: scrypt + compare_digest
    S-->>C: OK {}

    T->>C: list_files()
    C->>S: LIST {}
    S-->>C: OK {"files": [...]}
    C-->>T: list[FileInfo]

    Note over T,S: beliebig viele GET / PUT / LIST

    T->>C: close()
    C->>S: QUIT {}
    Note over C,S: beide schliessen den Socket
```

---

## 9. Download (GET)

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server

    C->>S: GET {"name": "foto.jpg"}
    Note over S: safe_path prüft den Namen
    alt Datei gibt es nicht
        S-->>C: ERROR {"code": "NOT_FOUND"}
        Note over C: RemoteError, Verbindung bleibt offen
    else Name ungültig, z.B. ../secret
        S-->>C: ERROR {"code": "BAD_NAME"}
    else Datei gefunden
        S-->>C: OK {"size": 150000}
        loop je 64 KiB
            S-->>C: DATA (rohe Bytes)
            Note over C: in foto.jpg.part schreiben,<br/>Hash weiterrechnen, Fortschritt melden
        end
        S-->>C: END {"sha256": "9f86d0..."}
        alt Grösse und Hash stimmen
            Note over C: foto.jpg.part → foto.jpg
        else stimmt nicht
            Note over C: .part löschen, ProtocolError
        end
    end
```

**Der Hash wird über die ganze Datei gerechnet, nicht pro Chunk.** Beide Seiten füttern ein `hashlib.sha256()`-Objekt Stück für Stück mit `update(chunk)`. Am Ende ergibt `hexdigest()` denselben Wert, als hätte man die ganze Datei auf einmal gehasht, aber ohne sie je ganz im Speicher zu haben.

---

## 10. Upload (PUT)

Beim Upload antwortet der Server **zweimal** mit `OK`: einmal bevor Daten fliessen („ich nehme die Datei an“) und einmal am Ende („gespeichert und geprüft“).

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server

    C->>S: PUT {"name": "a.pdf", "size": 3000000, "overwrite": false}
    Note over S: Name prüfen, existiert die Datei?
    alt Datei existiert und overwrite = false
        S-->>C: ERROR {"code": "EXISTS"}
        Note over C: TUI fragt: Überschreiben?<br/>Bei Ja nochmal mit overwrite = true
    else angenommen
        S-->>C: OK {}
        Note over S: temporäre Datei .tmpXYZ.part anlegen
        loop je 64 KiB
            C->>S: DATA (rohe Bytes)
            Note over S: mehr Bytes als angekündigt?<br/>→ ProtocolError
        end
        C->>S: END {"sha256": "..."}
        alt Grösse und Hash stimmen
            Note over S: .part → a.pdf (os.replace)
            S-->>C: OK {}
        else stimmt nicht
            Note over S: .part löschen
            S-->>C: ERROR {"code": "HASH_MISMATCH"}
        end
    end
```

Warum das erste `OK`? Der Client schickt erst Daten, wenn der Server zugestimmt hat. Sonst würden bei `EXISTS` drei Megabyte übertragen, die der Server ohnehin wegwirft, und schlimmer: Der Server müsste sie trotzdem alle lesen, um wieder beim nächsten Frame-Anfang zu sein.

Das `finally: part.unlink(missing_ok=True)` in `handle_put` räumt die temporäre Datei in **jedem** Fall weg: bei Erfolg ist sie schon umbenannt (es passiert nichts), bei Fehler oder Verbindungsabbruch wird sie gelöscht.

---

## 11. Zustände einer Verbindung

So sieht `ClientSession.run()` die Verbindung. Vor dem Login ist nur `LOGIN` und `QUIT` erlaubt.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> CONNECTED: Verbindung + TLS
    CONNECTED --> CONNECTED: Login falsch
    CONNECTED --> READY: Login ok
    READY --> READY: LIST
    READY --> SENDING: GET
    SENDING --> READY: END
    READY --> RECEIVING: PUT
    RECEIVING --> READY: END
    CONNECTED --> CLOSED: QUIT / Fehler
    READY --> CLOSED: QUIT / Fehler
    RECEIVING --> CLOSED: Fehler
    CLOSED --> [*]
```

| Übergang | Nachricht | Antwort des Servers |
|---|---|---|
| Login falsch | `LOGIN` mit falschem Namen oder Passwort | `ERROR AUTH_FAILED` |
| (bleibt `CONNECTED`) | `LIST`, `GET` oder `PUT` vor dem Login | `ERROR NOT_LOGGED_IN` |
| Login ok | `LOGIN` richtig | `OK {}` |
| LIST | `LIST` | `OK {"files": [...]}` |
| GET → SENDING → END | `GET` | `OK {"size"}`, dann `DATA` … `END` |
| (bleibt `READY`) | `GET`/`PUT` mit Problem | `ERROR NOT_FOUND`, `EXISTS` oder `BAD_NAME` |
| PUT → RECEIVING → END | `PUT`, dann `DATA` … `END` vom Client | `OK {}` bzw. `ERROR HASH_MISMATCH` |
| QUIT | `QUIT` | keine, Socket wird geschlossen |
| Fehler | ungültiger Frame, falsche Nachricht, zu viele Bytes, Verbindungsabbruch | `ERROR PROTOCOL` (falls noch möglich), dann zu |

Im Code sind die Zustände nicht als eigene Variable gespeichert, sondern ergeben sich aus dem Ablauf:

| Zustand | Im Code |
|---|---|
| `CONNECTED` | `self.user is None` |
| `READY` | `self.user` ist gesetzt, Schleife in `run()` wartet auf den nächsten Frame |
| `SENDING` | Schleife in `handle_get` |
| `RECEIVING` | Schleife in `handle_put` |
| `CLOSED` | `run()` ist zurückgekehrt, `with conn:` schliesst den Socket |

---

## 12. Benutzer und Login

### Benutzer anlegen

```bash
python main.py adduser tim
```

Das Passwort wird mit `getpass` abgefragt (erscheint nicht auf dem Bildschirm und nicht in der Shell-History). In `users.json` landet **nie** das Passwort selbst:

```mermaid
flowchart LR
    pw["Passwort<br/>'geheim'"] --> scrypt
    salt["Salt<br/>16 zufällige Bytes<br/>os.urandom(16)"] --> scrypt
    scrypt["hashlib.scrypt<br/>n=2^14, r=8, p=1"] --> hash["Hash<br/>64 Bytes"]
    salt --> json[("users.json<br/>name, salt (hex),<br/>password_hash (hex)")]
    hash --> json
```

- **Salt:** Zwei Benutzer mit gleichem Passwort haben trotzdem verschiedene Hashes. Vorberechnete Tabellen (Rainbow Tables) nützen nichts.
- **scrypt** ist absichtlich langsam und braucht viel Speicher. Ein Angreifer mit gestohlener `users.json` kann pro Sekunde nur wenige Passwörter durchprobieren, statt Milliarden wie bei SHA-256.

### Login prüfen

```mermaid
flowchart TB
    req["LOGIN {user, password}"] --> find{"Benutzer in<br/>users.json?"}
    find -- "nein" --> fail["ERROR AUTH_FAILED"]
    find -- "ja" --> calc["scrypt(password, gespeichertes Salt)"]
    calc --> cmp{"hmac.compare_digest(<br/>neuer Hash, gespeicherter Hash)"}
    cmp -- "gleich" --> ok["self.user = name<br/>OK {}"]
    cmp -- "verschieden" --> fail
```

- Die Fehlermeldung ist bei falschem Namen und falschem Passwort **dieselbe**. Ein Angreifer erfährt nicht, welche Namen es gibt.
- `hmac.compare_digest` braucht immer gleich lang, egal an welcher Stelle sich die Hashes unterscheiden. Ein normales `==` hört beim ersten Unterschied auf, und aus der Zeitmessung könnte man Rückschlüsse ziehen (Timing-Angriff).

---

## 13. Sicherheit

### TLS

```mermaid
flowchart LR
    subgraph setup["Einmalig: openssl req -x509 ..."]
        key["server.key<br/>privater Schlüssel<br/>bleibt auf dem Server"]
        crt["server.crt<br/>Zertifikat mit öffentlichem Schlüssel<br/>CN=localhost, IP 127.0.0.1"]
    end
    key --> sctx["server_context()<br/>load_cert_chain(crt, key)"]
    crt --> sctx
    crt -. "Kopie zum Client" .-> cctx["client_context()<br/>load_verify_locations(crt)"]
    sctx --> S["Server weist sich aus"]
    cctx --> C["Client prüft:<br/>1. signiert mit vertrautem Zertifikat?<br/>2. Hostname passt?"]
```

| Seite | Methode | Bedeutung |
|---|---|---|
| Server | `load_cert_chain(cert, key)` | „Damit weise ich mich aus.“ |
| Client | `load_verify_locations(ca)` | „Nur diesem Zertifikat vertraue ich.“ |

`ssl.PROTOCOL_TLS_CLIENT` schaltet automatisch die Prüfung von Zertifikat **und** Hostname ein. Beide Seiten verlangen mindestens TLS 1.3. Mit `--insecure` auf **beiden** Seiten läuft FCP ohne TLS, nur zum Testen.

Was getestet wurde:

| Fall | Ergebnis |
|---|---|
| Normaler Client | TLS 1.3, `TLS_AES_256_GCM_SHA384` |
| Client ohne TLS gegen TLS-Server | abgelehnt, Server meldet `WRONG_VERSION_NUMBER` und läuft weiter |
| Client vertraut einem anderen Zertifikat | `self-signed certificate`, abgelehnt |
| Falscher Hostname | `Hostname mismatch`, abgelehnt |
| Mitlesen auf der Leitung | weder Benutzername noch `"password"` sichtbar |

### Übersicht

| Gefahr | Massnahme | Wo |
|---|---|---|
| Mitlesen im Netz | TLS 1.3 | `tls.py` |
| Falscher Server (Man in the Middle) | Client prüft Zertifikat und Hostname | `client_context` |
| Gestohlene `users.json` | nur Salt + scrypt-Hash | `auth.py` |
| Timing-Angriff auf Login | `hmac.compare_digest` | `check_login` |
| Datei kaputt übertragen | SHA-256 über die ganze Datei | `handle_get`, `handle_put`, `Client.get`, `Client.put` |
| Zugriff ausserhalb des Ordners (`../../etc/passwd`) | `safe_path` | `storage.py` |
| Riesige Längenangabe im Header | max. 1 MiB, geprüft vor dem Lesen | `recv_frame` |
| Halbe Dateien sichtbar | temporäre Datei + `os.replace` | `handle_put`, `Client.get` |
| Langsamer Client blockiert alle | Thread pro Client, Handshake im Thread | `server.py` |

### `safe_path`: Namen aus dem Netz prüfen

Ein Dateiname vom Netz ist **nie** vertrauenswürdig. `safe_path(root, name)` lehnt ab, was aus dem Ordner herausführen könnte:

```mermaid
flowchart TB
    n["name vom Client"] --> a{"leer oder<br/>beginnt mit '.'?"}
    a -- "ja" --> bad["StorageError BAD_NAME"]
    a -- "nein" --> b{"enthält /, Backslash<br/>oder Nullbyte?"}
    b -- "ja" --> bad
    b -- "nein" --> c{"länger als<br/>255 Bytes?"}
    c -- "ja" --> bad
    c -- "nein" --> d["(root / name).resolve()<br/>folgt auch Symlinks"]
    d --> e{"liegt in<br/>root.resolve()?"}
    e -- "nein" --> bad
    e -- "ja" --> ok["sicherer Pfad"]
```

Der letzte Schritt fängt auch einen symbolischen Link im freigegebenen Ordner ab, der nach draussen zeigt. Der Client benutzt dieselbe Funktion für Namen, die vom Server kommen: Ein böser Server kann so nicht ausserhalb des Download-Ordners schreiben.

---

## 14. Fehlerbehandlung

Es gibt drei Arten von Fehlern, und jede wird anders behandelt:

```mermaid
flowchart TB
    subgraph server["Server: ClientSession.run()"]
        se["StorageError<br/>(NOT_FOUND, EXISTS, BAD_NAME, HASH_MISMATCH)"] --> se2["ERROR {code, message}<br/>Verbindung bleibt offen"]
        pe["ProtocolError<br/>(ungültiger Frame, falsche Nachricht)"] --> pe2["ERROR PROTOCOL<br/>Verbindung wird geschlossen"]
        ce["ConnectionError<br/>(Client weg)"] --> ce2["Meldung ausgeben,<br/>Thread endet"]
    end
    subgraph client["Client"]
        err["ERROR-Frame"] --> re["RemoteError(code)"]
        re --> tui["TUI: rote Meldung<br/>(bei EXISTS: Dialog)"]
    end
    se2 -. "über das Netz" .-> err
    pe2 -. "über das Netz" .-> err
```

| Fehlerklasse | Bedeutet | Verbindung danach |
|---|---|---|
| `StorageError` | Die Anfrage war gültig, aber nicht ausführbar | offen, nächste Anfrage geht |
| `ProtocolError` | Die Gegenseite hält sich nicht ans Protokoll. Man weiss nicht mehr, wo der nächste Frame anfängt. | geschlossen |
| `ConnectionError` | Die Verbindung ist weg | – |
| `RemoteError` (Client) | Der Server hat mit `ERROR` geantwortet | offen, ausser bei `PROTOCOL` |

Warum bei `ProtocolError` schliessen? Wenn ein Frame kaputt ist, weiss der Empfänger nicht, wie viele Bytes er überspringen müsste. Jedes weitere Byte könnte mitten in einer Payload liegen. Sauberer Neuanfang heisst: neue Verbindung.

---

## 15. Die TUI

Die Oberfläche ist mit [Textual](https://textual.textualize.io/) gebaut und läuft im Terminal. Sie ruft **nur** Methoden von `Client` auf und kennt keine Sockets.

```text
┌─ Lokal ───────────────────────┐┌─ Server ──────────────────────────────┐
│ 📁 tim                        ││ Name          Grösse   Geändert       │
│ ├── 📁 Desktop                ││ bericht.pdf   97.7 KB  21.12.2026 10:20│
│ ├── 📁 Downloads              ││ foto.jpg       2.9 MB  21.12.2026 10:03│
│ └── 📄 notizen.txt            ││                                       │
└───────────────────────────────┘└──────────────────────────── 2 Dateien ┘
 ~/Downloads/foto.jpg                                       [ Hochladen ]
 ✔ Hochgeladen: foto.jpg  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━  100%
 d Herunterladen  u Hochladen  r Aktualisieren  / Pfad  ? Hilfe  q Beenden
```

### Bedienung

| Taste | Wirkung |
|---|---|
| `j` / `k` | Cursor runter / hoch |
| `g` / `G` | an den Anfang / ans Ende |
| `h` / `l` | im Baum: zum übergeordneten Ordner / Ordner öffnen bzw. Datei wählen. In der Tabelle: `h` springt zum Baum, `l` lädt herunter |
| `Tab` | zum nächsten Bereich; im Pfad-Feld: Vorschlag übernehmen |
| `d` oder Enter in der Tabelle | ausgewählte Datei herunterladen |
| `u` oder Enter im Pfad-Feld | Datei hochladen |
| `/` | ins Pfad-Feld springen |
| `Esc` | zurück zur Server-Liste |
| `r` | Liste neu laden |
| `?` | Tastenübersicht |
| `q` | beenden |

Hochladen geht auf drei Arten: Datei im lokalen Baum mit Enter wählen, Pfad eintippen (mit Autovervollständigung) oder die Datei aus dem Finder ins Terminal ziehen.

### Warum Übertragungen in einem eigenen Thread laufen

Textual hat eine **Event-Loop** im Haupt-Thread: Taste lesen, Handler aufrufen, Bildschirm zeichnen, von vorne. Solange ein Handler läuft, steht alles still. Ein Download von 500 MB würde die Oberfläche einfrieren.

```mermaid
sequenceDiagram
    participant L as Event-Loop (Haupt-Thread)
    participant W as Worker-Thread
    participant S as Server

    L->>L: Taste d → action_download()
    L->>W: _download(name) mit @work(thread=True)
    Note over L: kehrt sofort zurück,<br/>zeichnet weiter, liest Tasten
    W->>S: GET
    loop pro Chunk
        S-->>W: DATA
        W->>L: call_from_thread(progress.update)
        Note over L: Balken neu zeichnen
    end
    S-->>W: END
    W->>L: call_from_thread(_transfer_done)
    Note over L: ✔ Meldung, Liste aktualisieren
```

- `@work(thread=True)` startet die Methode in einem neuen Thread, wie `go f()` in Go.
- Widgets dürfen nur im Haupt-Thread geändert werden. Der Worker schickt Änderungen deshalb mit `call_from_thread` an die Event-Loop, ähnlich einem Channel zur UI-Goroutine.
- Der Fortschritt wird nur gemeldet, wenn sich die Prozentzahl ändert, sonst wären es bei grossen Dateien tausende Aufrufe.
- `self.busy` verhindert zwei Übertragungen gleichzeitig: Alle Anfragen laufen über **einen** Socket, und zwei gleichzeitige würden ihre Frames vermischen.

### Drag & Drop

Ein Terminal kennt keine Dateien. Zieht man eine Datei hinein, fügt das Terminal ihren **Pfad als Text** ein, als „Paste“-Ereignis. Weil das Terminal beim Wechsel in den Finder den Fokus verliert, ist in diesem Moment kein Widget fokussiert. Die App fängt den Paste deshalb zentral in `on_event` ab, bevor Textual ihn verteilt, und schreibt den Pfad ins Pfad-Feld. Escapes wie `Meine\ Datei.pdf`, Anführungszeichen und `file://`-URLs werden von `parse_dropped_path` bereinigt.

---

## 16. Stand gegenüber der Spezifikation

Was aus [SPEC.md](docs/SPEC.md) umgesetzt ist und was noch offen ist:

| SPEC | Stand |
|---|---|
| Frame-Format, alle Nachrichtentypen | ✔ |
| `LOGIN`, `LIST`, `GET`, `PUT`, `QUIT` | ✔ |
| SHA-256 über die ganze Datei, temporäre Dateien | ✔ |
| Dateinamen-Regeln (SPEC Kapitel 7) | ✔ |
| TLS, `--insecure` | ✔ |
| Mehrere Clients gleichzeitig | ✔ |
| Login beliebig oft wiederholbar, ohne Sperre | ✔ (bewusst so festgelegt) |
| `IO_ERROR` bei Lese- oder Schreibfehlern | offen |
| `TOO_LARGE`, wenn die Dateiliste nicht in einen Frame passt | offen |
| Timeout nach 5 Minuten ohne Daten | offen |

Für die offenen Punkte gilt: entweder umsetzen oder in der SPEC streichen, damit Spezifikation und Code übereinstimmen.
