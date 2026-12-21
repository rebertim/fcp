# FCP-Spezifikation

Version 1, Entwurf. Ändert sich das Protokoll beim Implementieren, wird dieses Dokument im selben Commit angepasst.

## 1. Zweck

FCP kopiert Dateien zwischen zwei Hosts. Der Server gibt genau einen Ordner frei. Der Client meldet sich an, zeigt die Dateien an und kopiert sie in beide Richtungen.

Nicht Teil von Version 1: Unterordner, Umbenennen, Löschen, Dateirechte.

## 2. Transport

- TCP, Standardport 5050.
- Darüber TLS ab dem ersten Byte. Ohne TLS läuft FCP nur, wenn beide Seiten mit `--insecure` starten.
- Eine Verbindung pro Client. Sie bleibt für mehrere Anfragen offen.
- Der Client sendet Anfragen, der Server antwortet. Es läuft immer nur eine Anfrage pro Verbindung.

## 3. Frame

TCP liefert einen Bytestrom ohne Nachrichtengrenzen. Deshalb steckt jede Nachricht in einem Frame mit Längenangabe.

```text
 Byte 0     1     2         3        4 ... 7          8 ...
+-----+-----+---------+--------+------------------+-----------+
| 'F' | 'C' | Version |  Typ   |  Payload-Länge   |  Payload  |
+-----+-----+---------+--------+------------------+-----------+
   2 Bytes    1 Byte    1 Byte   4 Bytes, unsigned   n Bytes
```

- Der Header ist 8 Bytes lang, Zahlen in Network Byte Order (Big Endian). In Python: `struct`-Format `!2sBBI`.
- Version ist `1`.
- Die Payload ist höchstens 1 MiB (1 048 576 Bytes) gross. Der Empfänger prüft das, bevor er die Payload liest.
- Falsches Magic, falsche Version, unbekannter Typ oder zu grosse Länge: Fehler `PROTOCOL`, danach Verbindung schliessen.

## 4. Nachrichten

Die Payload ist ein JSON-Objekt in UTF-8, ausser bei `DATA`: dort sind es rohe Dateibytes.

| Code | Typ | Richtung | Payload |
|---|---|---|---|
| `0x01` | `LOGIN` | Client → Server | `{"user": "tim", "password": "..."}` |
| `0x02` | `LIST` | Client → Server | `{}` |
| `0x03` | `GET` | Client → Server | `{"name": "a.txt"}` |
| `0x04` | `PUT` | Client → Server | `{"name": "a.txt", "size": 1234, "overwrite": false}` |
| `0x05` | `QUIT` | Client → Server | `{}` |
| `0x10` | `OK` | Server → Client | je nach Anfrage, siehe unten |
| `0x11` | `ERROR` | Server → Client | `{"code": "NOT_FOUND", "message": "..."}` |
| `0x20` | `DATA` | beide | 1 bis 65 536 rohe Bytes |
| `0x21` | `END` | beide | `{"sha256": "<64 Hex-Zeichen>"}` |

### LOGIN

Der Server antwortet mit `OK {}` oder `ERROR AUTH_FAILED`. Die Meldung verrät nicht, ob Name oder Passwort falsch war. Die Verbindung bleibt offen, und der Client darf es beliebig oft erneut versuchen.

### LIST

Antwort: `OK {"files": [{"name": "a.txt", "size": 1234, "mtime": 1765871000.0}]}`

`mtime` ist ein Unix-Zeitstempel. Passt die Liste nicht in einen Frame, antwortet der Server mit `TOO_LARGE`.

### GET (Download)

```text
Client                              Server
  | GET {"name": "a.txt"}             |
  |---------------------------------->|
  |               OK {"size": 150000} |
  |<----------------------------------|
  |                   DATA (65536 B)  |
  |<----------------------------------|
  |                   DATA (65536 B)  |
  |<----------------------------------|
  |                   DATA (18928 B)  |
  |<----------------------------------|
  |               END {"sha256": ...} |
  |<----------------------------------|
```

Der Client schreibt in eine temporäre Datei. Erst wenn Grösse und Hash stimmen, benennt er sie auf den Zielnamen um. Sonst löscht er sie und meldet den Fehler.

Kann der Server mitten in der Übertragung nicht weiterlesen, sendet er `ERROR` anstelle des nächsten `DATA`. Die Verbindung bleibt brauchbar.

### PUT (Upload)

```text
Client                              Server
  | PUT {"name", "size", "overwrite"} |
  |---------------------------------->|
  |                             OK {} |   bereit, oder ERROR
  |<----------------------------------|
  | DATA ...                          |
  |---------------------------------->|
  | END {"sha256": ...}               |
  |---------------------------------->|
  |                             OK {} |   gespeichert, oder ERROR
  |<----------------------------------|
```

- Der Client sendet Daten erst nach dem ersten `OK`. So wird nichts übertragen, was der Server ohnehin ablehnt.
- Auch der Server schreibt zuerst in eine temporäre Datei. Andere Clients sehen nie eine halbe Datei.
- Bei falschem Hash verwirft der Server die Datei und antwortet mit `HASH_MISMATCH`.
- Kommen mehr Bytes als angekündigt, ist das ein `PROTOCOL`-Fehler.
- Bei einem Schreibfehler sendet der Server `IO_ERROR` und schliesst die Verbindung, weil noch `DATA`-Frames unterwegs sein können.

Eine leere Datei besteht in beiden Richtungen nur aus `END`, ohne `DATA`.

### QUIT

Keine Antwort. Beide Seiten schliessen die Verbindung.

## 5. Zustände einer Verbindung (Server)

| Zustand | Erlaubt | Nächster Zustand |
|---|---|---|
| `CONNECTED` | `LOGIN`, `QUIT` | `READY` nach erfolgreichem Login |
| `READY` | `LIST`, `GET`, `PUT`, `QUIT` | `RECEIVING` nach akzeptiertem `PUT`, sonst `READY` |
| `RECEIVING` | `DATA`, `END` | `READY` nach `END` |
| `CLOSED` | nichts | Endzustand |

- `LIST`, `GET` oder `PUT` vor dem Login: `ERROR NOT_LOGGED_IN`, Zustand bleibt.
- Jede andere unerwartete Nachricht: `ERROR PROTOCOL`, dann `CLOSED`.
- Verbindungsabbruch, `QUIT` oder 5 Minuten ohne Daten: `CLOSED`. Eine temporäre Datei wird gelöscht.

## 6. Fehlercodes

| Code | Bedeutung | Verbindung |
|---|---|---|
| `AUTH_FAILED` | Name oder Passwort falsch | offen |
| `NOT_LOGGED_IN` | Anfrage vor dem Login | offen |
| `BAD_NAME` | Dateiname nicht erlaubt | offen |
| `NOT_FOUND` | Datei existiert nicht | offen |
| `EXISTS` | Datei existiert, `overwrite` ist `false` | offen |
| `TOO_LARGE` | Dateiliste passt nicht in einen Frame | offen |
| `HASH_MISMATCH` | Prüfsumme stimmt nicht | offen |
| `IO_ERROR` | Lesen oder Schreiben fehlgeschlagen | bei `PUT` zu, sonst offen |
| `PROTOCOL` | Regelverstoss | zu |

## 7. Dateinamen

Ein Name ist erlaubt, wenn er

- nicht leer ist und höchstens 255 Bytes in UTF-8 hat,
- kein `/`, kein `\` und kein Nullbyte enthält,
- nicht mit `.` beginnt (schliesst `.`, `..`, versteckte und temporäre Dateien aus).

Zusätzlich prüft der Server, dass der aufgelöste Pfad im freigegebenen Ordner liegt. Das fängt symbolische Links ab, die hinausführen. Der Client prüft Namen vom Server nach denselben Regeln, bevor er schreibt.

## 8. Sicherheit

| Gefahr | Massnahme |
|---|---|
| Mitlesen im Netz | TLS |
| Falscher Server | Client prüft das Serverzertifikat gegen `--ca` |
| Fehler beim Schreiben oder Lesen der Datei | SHA-256 über die ganze Datei |
| Gestohlene `users.json` | nur Salt und scrypt-Hash, kein Klartext |
| Zugriff ausserhalb des Ordners | Regeln aus Kapitel 7 |
| Riesige Längenangabe im Header | Limit von 1 MiB, geprüft vor dem Lesen |
| Blockierte Threads | Timeout von 5 Minuten |

Der Hash allein schützt nicht vor Angreifern: Wer die Daten unverschlüsselt ändern kann, kann auch den Hash ändern. Dagegen hilft nur TLS.

Bekannte Grenzen: keine Rechte pro Benutzer, kein Limit für Speicherplatz oder Anzahl Verbindungen.
