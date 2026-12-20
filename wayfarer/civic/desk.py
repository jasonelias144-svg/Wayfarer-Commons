"""Loopback-only transport for the Wayfarer pilot, for use on a trusted computer."""

import argparse
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets

from .pilot import ADMIN, DEFAULT, Conflict, Pilot, setup, website


HERE = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/desk.css": ("desk.css", "text/css"),
          "/desk.js": ("desk.js", "text/javascript")}


def create(folder, roster):
    """Create one pilot directory. Do not reuse another edition's database or invites."""
    setup(roster)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    seats = [*roster["residents"], *roster["visitors"], ADMIN]
    invitations = {alias: secrets.token_urlsafe(32) for alias in seats}
    pilot = Pilot.create(folder / "pilot.sqlite", roster)
    config = {"edition": pilot.edition, "roster": roster, "invitations": invitations}
    with (folder / "invitations.json").open("x", encoding="utf-8") as out:
        json.dump(config, out, indent=2)
    return invitations


class Desk(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Never log a request or invite.

    def reply(self, code, data, mime="application/json"):
        if mime == "application/json":
            data = json.dumps(data, ensure_ascii=True).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.handle_request(False)

    def do_POST(self):
        self.handle_request(True)

    def handle_request(self, write):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host or self.headers.get("Origin", "http://" + host) != "http://" + host:
            return self.reply(403, {"error": "Use the local pilot address."})
        if not write and self.path in ASSETS:
            name, mime = ASSETS[self.path]
            return self.reply(200, (HERE / name).read_bytes(), mime)
        if not write and self.path == "/public.json":
            return self.reply(200, website())
        if self.path != ("/api/act" if write else "/api/view"):
            return self.reply(404, {"error": "Unknown path."})
        auth = self.headers.get("Authorization", "")
        alias = next((a for a, token in self.server.invites.items()
                      if auth.isascii() and hmac.compare_digest(auth, "Bearer " + token)), None)
        if not alias:
            return self.reply(401, {"error": "A valid pilot invitation is required."})
        pilot = self.server.pilot
        if not write:
            return self.reply(200, pilot.view(alias))
        try:
            size = int(self.headers.get("Content-Length", 0))
            if (not 0 < size <= 16384 or self.headers.get_content_type() != "application/json"
                    or "Transfer-Encoding" in self.headers):
                raise ValueError("Use a small JSON request.")
            data = json.loads(self.rfile.read(size).decode("utf-8"))
            if type(data) is not dict or data.keys() != {"rev", "key", "command"}:
                raise ValueError("Supply rev, key and command.")
            response = pilot.act(alias, **data)
        except Conflict as e:
            return self.reply(409, {"error": str(e)})
        except (UnicodeError, json.JSONDecodeError, RecursionError):
            return self.reply(400, {"error": "Invalid JSON or text."})
        except ValueError as e:
            return self.reply(400, {"error": str(e)})
        self.reply(200, response)


class LocalServer(ThreadingHTTPServer):
    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(10)
        return conn, address


def server(folder, port=0):
    if folder.stat().st_mode & 0o077:
        raise ValueError("Keep the pilot directory owner-only.")
    config = json.loads((folder / "invitations.json").read_text(encoding="utf-8"))
    roster = config["roster"]
    tokens = config["invitations"]
    if (set(tokens) != {*roster["residents"], *roster["visitors"], ADMIN}
            or len(set(tokens.values())) != len(tokens)
            or any(not isinstance(t, str) or len(t) < 40 or not t.isascii() for t in tokens.values())):
        raise ValueError("Invalid invitation file.")
    db = folder / "pilot.sqlite"
    if not db.is_file() or not db.stat().st_size:
        raise ValueError("Missing pilot database. Restore the original.")
    pilot = Pilot(db, roster, config["edition"])
    host = LocalServer(("127.0.0.1", port), Desk)
    host.pilot, host.invites = pilot, tokens
    return host


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    new = commands.add_parser("init")
    new.add_argument("folder", type=Path)
    new.add_argument("--roster", type=Path)
    start = commands.add_parser("serve")
    start.add_argument("folder", type=Path)
    start.add_argument("--port", type=int, default=8765)
    commands.add_parser("directory")
    args = parser.parse_args()
    if args.action == "directory":
        print(json.dumps(website(), indent=2))
        return
    os.umask(0o077)
    folder = args.folder.resolve()
    if folder.is_relative_to(HERE.parents[1]):
        parser.error("Keep invitations and the pilot outside the checkout.")
    if args.action == "init":
        roster = json.loads(args.roster.read_text(encoding="utf-8")) if args.roster else DEFAULT
        create(folder, roster)
        print(f"Private invitations written to {folder / 'invitations.json'}")
        return
    with server(folder, args.port) as host:
        print(f"Local pilot at http://127.0.0.1:{host.server_port}/", flush=True)
        try:
            host.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
