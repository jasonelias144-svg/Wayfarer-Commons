"""Local owner-authorized executive adapter. stdin/stdout JSON lines; no network listener."""

from settings import *
import json, sys, time, uuid
from world import World
from models import Suit


def handle(w, suit, q):
    method = q["method"]
    if method == "describe":
        return {
            "protocol": "commons-executive/1",
            "offices": ["v144 executive", "Commons ADMIN"],
            "methods": ["describe", "menu", "occupy", "act", "participation", "status", "library"],
            "boundary": "private owner workstation",
        }
    if method == "library":
        from edition_studios import library_call
        return library_call(q)
    if method == "menu":
        return w.view()
    if method == "status":
        from run import status

        return status(w.office.path)
    if method == "occupy":
        w.change(q["operator"], q["epoch"])
        return {"operator": w.get("operator"), "epoch": w.get("epoch")}
    if method == "act":
        if q["operator"] not in ("human", "Codex"):
            raise ValueError(
                "external plugin only operates an explicitly seated external controller"
            )
        req = str(uuid.UUID(q["requestId"]))
        return w.operate(
            suit,
            q["operator"],
            q["epoch"],
            q["choice"],
            "external-" + req,
            q["revision"],
        )
    if method == "participation":
        who, choice = q["name"], q["choice"]
        if choice not in ("withdrawn", "invited", "assigned"):
            raise ValueError("invalid participation")
        with w.db:
            w.db.execute("begin immediate")
            if w.get("closed") or time.time() >= w.end:
                raise ValueError("edition closed")
            rec = w.db.execute(
                "select spec from residents where name=?", (who,)
            ).fetchone()
            if not rec:
                raise ValueError("unknown resident")
            native = json.loads(rec[0])["engine"] in (
                "nm",
                "trinet",
                "involute",
                "neurogenic",
            )
            if choice != "withdrawn" and choice != (
                "assigned" if native else "invited"
            ):
                raise ValueError("invalid enrollment for model interface")
            w.db.execute(
                "update residents set participation=? where name=?", (choice, who)
            )
            if (
                who == "Hermes"
                and choice == "withdrawn"
                and w.get("operator") == "Hermes"
            ):
                w.set("operator", "local")
                w.set("epoch", w.get("epoch") + 1)
            w.record(
                "participation-" + str(uuid.uuid4()),
                "owner",
                "participation",
                {"name": who, "choice": choice},
            )
        return {"name": who, "choice": choice}
    raise ValueError("unavailable method")


def main():
    w = World(ROOT / "edition.sqlite")
    suit = Suit()
    for line in sys.stdin:
        try:
            print(json.dumps({"result": handle(w, suit, json.loads(line))}), flush=True)
        except (KeyError, ValueError, TypeError) as e:
            print(json.dumps({"error": str(e)}), flush=True)


if __name__ == "__main__":
    main()
