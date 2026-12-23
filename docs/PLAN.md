# Projektplan FCP

Abgabe: **Donnerstag, 14. Januar 2027, 23:00**. Einzelarbeit.

Das Protokoll selbst (Bytes, Nachrichten, Fehlercodes) steht in [SPEC.md](SPEC.md). Dieser Plan sagt, was in welcher Reihenfolge gebaut wird.

## 1. Ziel und Bewertung

Ein Server gibt einen Ordner frei. Ein Client mit Text User Interface zeigt die Dateien an und kopiert sie in beide Richtungen.

| Bereich | Gewicht | Was dafür entsteht |
|---|---|---|
| Code | 30 % | kleine Module mit klarer Aufgabe |
| Features | 20 % | Kapitel 2 |
| Bilder | 20 % | fünf Diagramme, Kapitel 7 |
| Spezifikation | 10 % | `docs/SPEC.md` |
| Tests | 10 % | `tests/`, Kapitel 6 |
| Dokumentation | 10 % | `README.md` |

Bilder zählen gleich viel wie Features. Sie entstehen deshalb laufend und nicht am letzten Abend.

## 2. Features

| Nr. | Feature | Stufe |
|---|---|---|
| F1 | Dateien des Servers anzeigen | Minimum |
| F2 | Dateien kopieren (Download und Upload) | Minimum |
| F3 | TUI | Minimum |
| F4 | SHA-256-Prüfung jeder Datei | Erweiterung |
| F5 | Mehrere Benutzer gleichzeitig, ein Thread pro Client | Erweiterung |
| F6 | Benutzer-Login | Erweiterung |
| F7 | Verschlüsselung mit TLS | Erweiterung |
| F8 | Fortschrittsanzeige | Extra |
| F9 | Abgebrochene Downloads fortsetzen | Optional |
| F10 | Dateien auf dem Server löschen | Optional |

F1 bis F8 sind das Ziel. F9 und F10 kommen nur dazu, wenn Phase 8 rechtzeitig fertig ist.

## 3. Architektur

```text
main.py                 Argumente lesen, Server / Client / adduser starten
  |
  +-- fcp/tui.py        Anzeige und Tasten
  |     +-- fcp/client.py     Anfragen senden, Antworten auswerten
  |
  +-- fcp/server.py     Verbindungen annehmen, Anfragen beantworten
  |     +-- fcp/auth.py       Benutzer und Passwörter
  |
  +-- fcp/tls.py        TLS-Kontexte

client.py und server.py nutzen beide:
  fcp/protocol.py       Frames, Nachrichtentypen
  fcp/storage.py        Pfade prüfen, Dateien auflisten, Hash
```

Regeln, die den Code lesbar halten:

1. Nur `protocol.py` kennt das Byte-Format. Alle anderen Module arbeiten mit `Frame` und `dict`.
2. `storage.py` und `auth.py` kennen keine Sockets. So lassen sie sich ohne Netzwerk testen.
3. `client.py` kennt keine TUI. Fortschritt meldet es über die Callback-Funktion `progress`.
4. `tui.py` fasst nie einen Socket an.

### Entscheidungen

| Entscheidung | Grund | Verworfen |
|---|---|---|
| TCP | Reihenfolge und Wiederholung sind gelöst | UDP: ACKs und Retransmits selbst bauen |
| Binärer Header, JSON für Befehle | Länge eindeutig, Befehle gut lesbar | Nur Text: Dateibytes müssten kodiert werden |
| Ein Thread pro Client | einfacher, blockierender Code | asyncio: schneller bei sehr vielen Clients, hier unnötig |
| TLS aus `ssl` | geprüft und in Python enthalten | Eigene Verschlüsselung: fehleranfällig |
| scrypt aus `hashlib` | absichtlich langsam, bremst Durchprobieren | SHA-256 für Passwörter: zu schnell |
| Textual | fertige Tabelle, Eingabefelder, Fortschrittsbalken | curses: viel Handarbeit |

## 4. Phasen und Termine

Jede Phase endet mit lauffähigem Code, grünen Tests und einem `git push`. Die Daten sind ein Vorschlag mit Reserve am Schluss.

### Phase 0: Einrichten, bis Do 17. Dezember

- [ ] In `python-protokoll.xlsx` auf MS Teams eintragen, mit Git-URL
- [ ] Umgebung nach README einrichten, `python -m pytest` ist grün
- [ ] `SPEC.md` ganz lesen und alles ändern, was du anders machen willst
- [ ] Mit Papier und Bleistift einen Download aufzeichnen

### Phase 1: Frames, bis So 20. Dezember

Datei: `fcp/protocol.py`

- [ ] `recv_exact`: Schleife um `sock.recv()`, bis alle Bytes da sind
- [ ] `send_frame`: `struct.pack`, dann `sock.sendall`
- [ ] `recv_frame`: 8 Bytes lesen, alles prüfen, dann die Payload lesen
- [ ] `send_json` und `parse_json`
- [ ] Tests T1 bis T5

Fertig, wenn ein Frame durch ein `socket.socketpair()` unverändert ankommt.

### Phase 2: LIST und GET, bis Mi 23. Dezember

Dateien: `storage.py`, `server.py`, `client.py`, `main.py`

- [ ] `safe_path` und `list_files`, Tests T6 und T7
- [ ] Server für einen Client: `bind`, `listen`, `accept`, dann `ClientSession.run`
- [ ] `handle_list` und `handle_get`
- [ ] `Client.connect`, `list_files`, `get`, `close`
- [ ] Server in `main.py` anschliessen
- [ ] Tests T11 bis T13

Login und TLS fehlen hier noch. Der Server lässt vorerst alle zu. `END` trägt schon jetzt den echten Hash.

Fertig, wenn eine Datei grösser als 1 MiB byte-genau ankommt.

### Phase 3: Erste TUI, bis So 27. Dezember

Dateien: `tui.py`, `main.py`

- [ ] `DataTable` mit Name, Grösse und Datum
- [ ] Tasten: `r` aktualisieren, `d` herunterladen, `q` beenden
- [ ] Netzwerkaufrufe in einem Worker mit `@work(thread=True)`
- [ ] Fehler als `notify()` anzeigen statt abstürzen

Fertig, wenn das **Minimum** aus der Aufgabe läuft: anzeigen und kopieren in der TUI.

### Phase 4: Upload, Hash, Fortschritt, bis Mi 30. Dezember

- [ ] `sha256_file`, Test T8
- [ ] Beim Empfangen mitrechnen: `hashlib.sha256()` und `update()` pro Block
- [ ] Temporäre Datei, danach `os.replace`
- [ ] `handle_put` und `Client.put`
- [ ] TUI: Taste `u`, `DirectoryTree` zur Auswahl, `ProgressBar`
- [ ] Tests T14 bis T16

### Phase 5: Mehrere Benutzer, bis Sa 2. Januar

- [ ] Ein `threading.Thread` pro Verbindung
- [ ] `sock.settimeout(300)`
- [ ] `try/finally`: Socket zu und temporäre Datei weg, auch bei Fehlern
- [ ] Sauberes Ende mit Ctrl+C
- [ ] Logging mit `logging`: wer, was, wann. Nie Passwörter.
- [ ] Tests T17 und T18

### Phase 6: Login, bis Di 5. Januar

- [ ] `add_user` und `check_login`, Tests T9 und T10
- [ ] `python main.py adduser <name>` mit `getpass`
- [ ] Zustände aus SPEC Kapitel 5 im Server durchsetzen
- [ ] Login-Maske in der TUI
- [ ] Test T19

### Phase 7: TLS, bis Fr 8. Januar

- [ ] `server_context` und `client_context`
- [ ] `wrap_socket` im Client-Thread und nicht in der `accept()`-Schleife
- [ ] `--insecure` auf beiden Seiten
- [ ] Test T20
- [ ] Wireshark: einmal mit `--insecure`, einmal mit TLS aufzeichnen

### Phase 8: Bilder, Doku, Generalprobe, bis Di 12. Januar

- [ ] Alle Diagramme fertig und mit dem Code verglichen
- [ ] `SPEC.md` mit dem Code verglichen
- [ ] README auf einem frischen Debian Schritt für Schritt befolgen, mit `git clone`
- [ ] Kopieren zwischen zwei echten Rechnern testen
- [ ] Alle `NotImplementedError` und `TODO` sind weg

### Reserve: Mi 13. und Do 14. Januar

Nur Fehler beheben, keine neuen Features. Letzter Push deutlich vor 23:00.

### Wenn die Zeit knapp wird

Zuerst F9 und F10 streichen, dann den Fortschrittsbalken. Nicht streichen: Diagramme, Tests und README, denn sie zählen zusammen 40 %.

## 5. Stolpersteine

| Wo | Problem | Lösung |
|---|---|---|
| `recv(n)` | liefert oft weniger als `n` Bytes | `recv_exact` |
| `recv()` gibt `b""` zurück | Gegenseite hat geschlossen | `ConnectionError` werfen, sonst Endlosschleife |
| `send()` | sendet eventuell nur einen Teil | `sendall()` |
| Port nach Neustart belegt | alte Verbindung im Zustand `TIME_WAIT` | `SO_REUSEADDR` setzen |
| Grosse Dateien | `read()` ohne Limit füllt den Speicher | Blöcke von `CHUNK_SIZE` |
| TUI friert ein | Netzwerk im UI-Thread | Worker-Thread, Anzeige mit `call_from_thread` ändern |
| Zwei Aktionen gleichzeitig | Frames vermischen sich auf einer Verbindung | während einer Übertragung weitere Aktionen sperren |
| Zwei Uploads mit gleichem Namen | beide schreiben in dieselbe Datei | eindeutiger Name mit `tempfile`, im selben Ordner |
| Login-Vergleich | `==` kann über die Laufzeit etwas verraten | `hmac.compare_digest` |
| TLS-Handshake | ein langsamer Client blockiert alle | Handshake im Client-Thread |
| Zertifikat passt nicht | IP oder Hostname fehlt im Zertifikat | Adresse in `subjectAltName` eintragen |

Nützliche Dokumentation: [socket](https://docs.python.org/3/library/socket.html), [Socket HOWTO](https://docs.python.org/3/howto/sockets.html), [struct](https://docs.python.org/3/library/struct.html), [ssl](https://docs.python.org/3/library/ssl.html), [Textual](https://textual.textualize.io/).

## 6. Tests

| Nr. | Datei | Testfall |
|---|---|---|
| T1 | `test_protocol.py` | Frame senden und empfangen ergibt dasselbe, auch mit leerer Payload |
| T2 | `test_protocol.py` | Frame kommt Byte für Byte an und wird trotzdem richtig gelesen |
| T3 | `test_protocol.py` | Falsches Magic, falsche Version, unbekannter Typ: `ProtocolError` |
| T4 | `test_protocol.py` | Länge über 1 MiB: `ProtocolError`, ohne die Payload zu lesen |
| T5 | `test_protocol.py` | Verbindung endet mitten im Frame: `ConnectionError` |
| T6 | `test_storage.py` | `../x`, `/etc/passwd`, `.versteckt`, leerer Name, Symlink nach aussen: `BAD_NAME` |
| T7 | `test_storage.py` | Liste ohne Ordner und versteckte Dateien, sortiert |
| T8 | `test_storage.py` | Hash stimmt mit bekanntem Wert überein, auch für die leere Datei |
| T9 | `test_auth.py` | Richtiges Passwort ja, falsches Passwort und unbekannter Benutzer nein |
| T10 | `test_auth.py` | Das Passwort steht nicht im Klartext in der Datei |
| T11 | `test_integration.py` | Dateien auflisten |
| T12 | `test_integration.py` | Download: leer, 1 Byte, genau 64 KiB, 5 MiB, Umlaute im Namen |
| T13 | `test_integration.py` | Datei fehlt: `NOT_FOUND`, danach funktioniert `LIST` weiter |
| T14 | `test_integration.py` | Upload und Download ergeben dieselbe Datei |
| T15 | `test_integration.py` | Datei existiert schon: `EXISTS`, mit `overwrite` geht es |
| T16 | `test_integration.py` | Falscher Hash: `HASH_MISMATCH`, keine Datei bleibt zurück |
| T17 | `test_integration.py` | Zehn Clients laden gleichzeitig |
| T18 | `test_integration.py` | Abbruch mitten im Upload: Server läuft weiter, keine Reste |
| T19 | `test_integration.py` | `LIST` ohne Login: `NOT_LOGGED_IN`. Falsches Login, danach richtiges auf derselben Verbindung: klappt |
| T20 | `test_integration.py` | TLS funktioniert, fremdes Zertifikat wird abgelehnt |

Hilfen: `socket.socketpair()` für T1 bis T5, die pytest-Fixture `tmp_path` für Dateien, Port `0` für einen freien Port.

Ab Phase 6 brauchen T11 bis T18 ein Login. Eine gemeinsame Fixture, die einen angemeldeten Client liefert, hält diese Änderung klein.

## 7. Bilder

Ablage in `docs/diagrams/`, jeweils Quelle und exportiertes PNG oder SVG. Vorschlag: PlantUML, wie die Sequenzdiagramme in der Aufgabenstellung.

| Nr. | Bild | Muss zeigen | Phase |
|---|---|---|---|
| B1 | Frame-Aufbau | Feldgrössen und ein echtes Beispiel in Hex | 1 |
| B2 | Sequenz Download | Login, `LIST`, `GET`, `DATA`, `END`, dazu ein Fehlerfall | 2 |
| B3 | Sequenz Upload | beide `OK`, Hash-Prüfung, `HASH_MISMATCH` | 4 |
| B4 | Zustände der Verbindung | SPEC Kapitel 5 | 6 |
| B5 | Architektur | Module, Threads, zwei Clients am Server | 5 |

Dazu ein Screenshot der TUI und die beiden Wireshark-Aufnahmen aus Phase 7. Die fertigen Bilder in README und SPEC einbinden.

## 8. Git

- Nach jedem Lektionsblock mindestens ein `git push`.
- Kleine Commits, eine Sache pro Commit, zum Beispiel `protocol: recv_exact mit Tests`.
- Nie committen: `certs/`, `users.json`. Beide stehen in `.gitignore`.

## 9. Vorbereitung auf das Gespräch

Demo, etwa in dieser Reihenfolge: Tests laufen lassen, Server starten, zwei Clients anmelden, gleichzeitig kopieren, falsches Passwort zeigen, Wireshark mit und ohne TLS zeigen.

Diese Fragen ohne Nachschauen beantworten können:

1. Warum TCP und nicht UDP? Was müsstest du für UDP selbst bauen?
2. Was machen `bind`, `listen`, `accept` und `connect`?
3. Warum braucht es ein Längenfeld im Header?
4. Was passiert, wenn `recv(1000)` nur 300 Bytes liefert?
5. Was bedeutet `!2sBBI`, und wozu Network Byte Order?
6. TCP hat eine Prüfsumme. Wozu noch SHA-256?
7. Schützt der Hash vor einem Angreifer?
8. Was passiert, wenn ein Client mitten im Upload verschwindet?
9. Was passiert, wenn zwei Benutzer dieselbe Datei hochladen?
10. Threads trotz GIL: warum hilft das hier?
11. Wie ist ein Passwort gespeichert, und wozu der Salt?
12. Woher weiss der Client, dass er mit dem richtigen Server spricht?
13. Was passiert bei `GET ../../etc/passwd`?
14. Was würdest du in Version 2 anders machen?
