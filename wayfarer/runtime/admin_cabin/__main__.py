"""Local owner commands and an authenticated, model-independent HTTP interface."""

import argparse
import json
import os
import secrets
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from . import archive, council, noticeboard, radio, templates
from .office import RESIDENT, SYSTEM, Office, clean, fingerprint

DESK = "Cabin desk"


def identity(name):
    name = clean(name, 64)
    if any(name.casefold() == v.casefold() for v in (SYSTEM, RESIDENT, DESK)):
        raise ValueError("This identity belongs to a cabin adapter.")
    return name


def desk_key(office):
    path = Path(str(office.path) + ".desk-key")
    key = secrets.token_urlsafe(32)
    # Link a complete private file atomically so simultaneous launches see one key.
    from tempfile import NamedTemporaryFile

    with NamedTemporaryFile(mode="w", dir=path.parent) as tmp:
        tmp.write(key)
        tmp.flush()
        try:
            os.link(tmp.name, path)
        except FileExistsError:
            pass
    return path.read_text()


def serve(office, port):
    csrf = desk_key(office)

    class Handler(BaseHTTPRequestHandler):
        def send(self, code, data, typ="application/json; charset=utf-8"):
            raw = (
                data
                if isinstance(data, bytes)
                else json.dumps(data, ensure_ascii=False).encode()
            )
            self.send_response(code)
            for k, v in (
                ("Content-Type", typ),
                ("Content-Length", str(len(raw))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
                ("X-Frame-Options", "DENY"),
                ("Referrer-Policy", "no-referrer"),
            ):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def local(self):
            return self.headers.get("Host") in (
                f"localhost:{port}",
                f"127.0.0.1:{port}",
            )

        def actor(self):
            auth = self.headers.get("Authorization")
            if auth:
                if not auth.startswith("Bearer "):
                    return None
                with closing(office.db()) as db:
                    row = db.execute(
                        "SELECT actor, 'pilot' FROM access WHERE digest=?1 UNION ALL SELECT actor, 'resident' FROM resident_access WHERE digest=?1",
                        (fingerprint(auth[7:]),),
                    ).fetchone()
                    return tuple(row) if row else None
            if self.headers.get("X-Cabin-Desk") == csrf:
                return DESK, "pilot"
            return None

        def do_GET(self):
            if not self.local():
                return self.send(403, {"error": "Local cabin only."})
            path = urlsplit(self.path).path
            if path == "/":
                html = Path(__file__).with_name("console.html").read_text()
                return self.send(200, html.encode(), "text/html; charset=utf-8")
            if path not in ("/state", "/brief", "/archive", "/evidence"):
                return self.send(404, {"error": "Unknown route."})
            actor = self.actor()
            if not actor:
                return self.send(403, {"error": "A cabin credential is required."})
            name, role = actor
            state = office.read()
            if path != "/state":
                if role != "pilot":
                    return self.send(
                        403,
                        {"error": "The office archive requires a pilot credential."},
                    )
                params = parse_qs(urlsplit(self.path).query)
                if path == "/brief":
                    return self.send(200, archive.briefing(state))
                if path == "/archive":
                    world = params.get("world", [None])[0]
                    if world and world not in state["worlds"]:
                        return self.send(404, {"error": "Unknown world."})
                    return self.send(
                        200, archive.find(state, world, params.get("text", [""])[0])
                    )
                try:
                    return self.send(
                        200, archive.resolve(state, params.get("ref", [""])[0])
                    )
                except ValueError as exc:
                    return self.send(404, {"error": str(exc)})
            state["council"] = council.public(state.get("council"))
            if role == "resident":
                return self.send(
                    200,
                    {
                        "actor": name,
                        "council": state["council"],
                        "guest_inbox": [
                            m for m in state["radio"] if m["status"] == "awaiting ADMIN"
                        ]
                        if state["holder"] == name
                        else [],
                        "rev": state["rev"],
                        "worlds": {k: w["title"] for k, w in state["worlds"].items()},
                        "trials": {
                            k: {
                                "title": w["title"],
                                "exhibit": w["exhibit"],
                                "rule": w["rule"],
                                "paused": w["paused"],
                                "menu": w["menu"],
                                "last": w["last"],
                                "steps": w["steps"],
                                **({"score": w["score"]} if "score" in w else {}),
                                **(
                                    {"lines": w["lines"], "poem": w["poem"]}
                                    if w["kind"] == "poetry"
                                    else {}
                                ),
                            }
                            for k, w in state["worlds"].items()
                            if templates.playable(w)
                        },
                        "routes": state["routes"],
                        "presence": state["presence"],
                        "conversation": state["conversation"],
                        "noticeboard": noticeboard.resident_view(state, name),
                        "library_deliveries": state["deliveries"],
                        "room_library": {
                            wid: archive.arrivals(state, wid) for wid in state["worlds"]
                        },
                        "reports": [r for r in state["reports"] if r["actor"] == name],
                        "calls": [
                            m for m in state["radio"] if m.get("recipient") == name
                        ],
                        "signals": [
                            m
                            for m in state["radio"]
                            if m["speaker"] == name and m.get("recipient") == "ADMIN"
                        ],
                    },
                )
            self.send(
                200, {**state, "actor": name, "radioConfigured": radio.available()}
            )

        def do_POST(self):
            if self.path != "/commands":
                return self.send(404, {"error": "Unknown route."})
            actor = self.actor()
            origin = self.headers.get("Origin")
            if (
                not self.local()
                or not actor
                or (origin and origin != "http://" + self.headers["Host"])
            ):
                return self.send(
                    403, {"error": "A local authorized operator is required."}
                )
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 16000:
                    raise ValueError("Invalid command size.")
                body = json.loads(self.rfile.read(size))
                if (
                    not isinstance(body, dict)
                    or not isinstance(body.get("command"), dict)
                    or type(body.get("revision")) is not int
                ):
                    raise ValueError("Supply the command, revision and request ID.")
                key = clean(body.get("id"), 120)
                name, role = actor
                if role == "resident" and body["command"].get("op") not in (
                    *council.COUNCIL_OPS,
                    *council.RESIDENT_OPS,
                ):
                    return self.send(
                        403,
                        {
                            "error": "This key is for resident communication and trial participation."
                        },
                    )
                if body["command"].get("op") == "shelve":
                    return self.send(
                        403,
                        {"error": "Use the local shelve command to import an edition."},
                    )
                if body["command"].get("op") == "call":
                    with closing(office.db()) as db:
                        known = db.execute(
                            "SELECT 1 FROM resident_access WHERE actor=?",
                            (clean(body["command"].get("to"), 64),),
                        ).fetchone()
                    if not known:
                        raise ValueError("Choose a registered resident.")
                result = office.command(name, body["command"], body["revision"], key)
            except (ValueError, TypeError, KeyError) as exc:
                return self.send(409, {"error": str(exc)})
            self.send(200, result)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    if radio.available():
        Thread(target=radio.listen, args=(office,), daemon=True).start()
    server.serve_forever()


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", default=os.environ.get("CABIN_DB", "cabin.sqlite"))
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("look")
    sub.add_parser("brief", help="Open the standing ADMIN desk")
    sub.add_parser("catalog", help="Show versioned world templates")
    search = sub.add_parser(
        "archive", help="Find lessons held by a room or matching text"
    )
    search.add_argument("--world")
    search.add_argument("--text", default="")
    cite = sub.add_parser("evidence", help="Read an exact office or historical event")
    cite.add_argument("ref")
    import_cmd = sub.add_parser(
        "shelve", help="Import a private verified ledger edition"
    )
    import_cmd.add_argument("pilot", type=identity)
    import_cmd.add_argument("edition")
    import_cmd.add_argument("title")
    import_cmd.add_argument("source", type=Path)
    import_cmd.add_argument("head", help="Expected edition checkpoint")
    cmd = sub.add_parser("act", help="Trusted local owner acts as a named pilot")
    cmd.add_argument("pilot", type=identity)
    cmd.add_argument("command", type=json.loads)
    cmd.add_argument("--revision", type=int)
    cmd.add_argument("--id")
    cred = sub.add_parser("issue", help="Issue or rotate an API credential for a pilot")
    cred.add_argument("pilot", type=identity)
    cred.add_argument(
        "--resident", action="store_true", help="Issue a resident radio credential"
    )
    desk = sub.add_parser("desk", help="Show the local owner's private desk URL")
    desk.add_argument("--port", type=int, default=18640)
    web = sub.add_parser("serve")
    web.add_argument("--port", type=int, default=18640)
    sub.add_parser("deliver", help="Deliver one queued question")
    args = p.parse_args()
    office = Office(args.db)
    if args.action == "serve":
        return serve(office, args.port)
    if args.action == "desk":
        print(f"http://127.0.0.1:{args.port}/#desk={desk_key(office)}")
        return
    if args.action == "look":
        result = office.read()
    elif args.action == "brief":
        result = archive.briefing(office.read())
    elif args.action == "catalog":
        result = templates.CATALOG
    elif args.action == "evidence":
        result = archive.resolve(office.read(), args.ref)
    elif args.action == "archive":
        state = office.read()
        if args.world and args.world not in state["worlds"]:
            raise ValueError("Choose a world from the chart.")
        result = archive.find(state, args.world, args.text)
    elif args.action == "shelve":
        result = office.command(
            args.pilot,
            {
                "op": "shelve",
                "edition": args.edition,
                "title": args.title,
                "rows": archive.source_rows(args.source),
                "head": args.head,
            },
            key=f"shelve-{args.edition}-{args.head}",
        )
    elif args.action == "issue":
        key = secrets.token_urlsafe(32)
        with closing(office.db()) as db, db:
            db.execute("DELETE FROM access WHERE actor=?", (args.pilot,))
            db.execute("DELETE FROM resident_access WHERE actor=?", (args.pilot,))
            destination = "resident_access" if args.resident else "access"
            db.execute(
                f"INSERT INTO {destination} VALUES(?,?)",
                (fingerprint(key), args.pilot),
            )
        print(key)
        return
    elif args.action == "deliver":
        result = {"delivered": radio.deliver(office)}
    else:
        result = office.command(args.pilot, args.command, args.revision, args.id)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, RuntimeError) as exc:
        raise SystemExit(str(exc))
