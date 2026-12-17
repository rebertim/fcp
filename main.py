"""Einstiegspunkt: python main.py {server,client,adduser}"""

import argparse
from pathlib import Path

from fcp.auth import add_user
from fcp.protocol import DEFAULT_PORT
from fcp.server import Server
import getpass
from fcp.client import Client
from fcp.protocol import RemoteError

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py", description="FCP - File Copy Protocol"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    server = commands.add_parser("server", help="Server starten")
    server.add_argument(
        "--host", default="127.0.0.1", help="0.0.0.0 = im Netzwerk erreichbar"
    )
    server.add_argument("--port", type=int, default=DEFAULT_PORT)
    server.add_argument(
        "--dir", type=Path, default=Path("shared"), help="freigegebener Ordner"
    )
    server.add_argument("--users", type=Path, default=Path("users.json"))
    server.add_argument("--cert", type=Path, default=Path("certs/server.crt"))
    server.add_argument("--key", type=Path, default=Path("certs/server.key"))
    server.add_argument(
        "--insecure", action="store_true", help="ohne TLS, nur für Tests"
    )

    client = commands.add_parser("client", help="TUI-Client starten")
    client.add_argument("--user", required=True, help="Benutzername")
    client.add_argument("--host", default="127.0.0.1")
    client.add_argument("--port", type=int, default=DEFAULT_PORT)
    client.add_argument(
        "--dir", type=Path, default=Path("downloads"), help="lokaler Ordner"
    )
    client.add_argument("--ca", type=Path, default=Path("certs/server.crt"))
    client.add_argument(
        "--insecure", action="store_true", help="ohne TLS, nur für Tests"
    )

    adduser = commands.add_parser("adduser", help="Benutzer anlegen")
    adduser.add_argument("name")
    adduser.add_argument("--users", type=Path, default=Path("users.json"))

    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "server":
        Server(args.host, args.port, args.dir, args.users).serve_forever()
        return
    if args.command == "adduser":
        # Passwörter mit getpass.getpass() abfragen, nie als Argument.
        password = getpass.getpass("Passwort: ")
        add_user(args.users, args.name, password)
        print(f"Benutzer '{args.name}' angelegt")
        return
    if args.command == "client":
        password = getpass.getpass("Passwort: ")
        client = Client(args.host, args.port)
        client.connect()
        try:
            client.login(args.user, password)
        except RemoteError as error:
            client.close()
            raise SystemExit(f"Login fehlgeschlagen: {error}")
        for file in client.list_files():
            print(f"{file.name}  {file.size} Bytes")
        client.close()
        return
    raise SystemExit(
        f"'{args.command}' ist noch nicht implementiert, siehe docs/PLAN.md"
    )


if __name__ == "__main__":
    main()
