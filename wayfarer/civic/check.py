"""End-to-end checks against a fresh native cabin. Run as a module from the root."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from . import desk
from .pilot import ADMIN, BELLS, Conflict, DEFAULT, HOME, LOBBY, Pilot, website

OLD = "OW_001_01_0000_Ur-World_Wayfarer-Commons_Commons-Lobby"


class Journey(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "field"
        self.invites = desk.create(self.folder, DEFAULT)
        self.path = self.folder / "pilot.sqlite"
        self.edition = json.loads((self.folder / "invitations.json").read_text())["edition"]
        self.p = Pilot(self.path, DEFAULT, self.edition)

    def act(self, alias, op, **args):
        return self.p.act(alias, self.p.rev, f"key-{self.p.rev}", {"op": op, **args})

    def test_forms_are_optional_private_and_local(self):
        self.act("Reed", "visit", room=LOBBY)
        guest = self.act("Finch", "visit", room=LOBBY)
        self.assertFalse(guest["place"]["forms"])
        self.assertNotIn("avatars", self.p.state)
        self.assertEqual(guest, Pilot(self.path, DEFAULT, self.edition).view("Finch"))
        self.assertFalse(guest["avatar"]["visible"])
        self.assertEqual(guest["avatar"]["current"], "sphere")
        saved = self.act("Finch", "favorite", form="sea turtle")["avatar"]
        self.assertEqual((saved["main"], saved["current"]), ("sea turtle", "sphere"))
        self.assertFalse(self.p.view("Reed")["place"]["forms"])
        self.act("Finch", "shift", form="sphere")
        seen = self.p.view("Reed")["place"]["forms"]
        self.assertEqual(seen, [dict(alias="Finch", form="sphere")])
        seen[0]["form"] = "owl"
        saved["choices"].clear()
        self.assertEqual(self.p.view("Finch")["avatar"]["current"], "sphere")
        self.assertEqual(len(self.p.view("Finch")["avatar"]["choices"]), 12)
        self.assertFalse(self.p.view(ADMIN)["place"]["forms"])
        self.assertFalse(self.act("Moss", "visit", room=HOME + "_0001")["place"]["forms"])
        hidden = self.p.act("Finch", 0, "hide", {"op": "hide-form"})["avatar"]
        self.assertFalse(hidden["visible"])
        self.assertEqual(hidden["main"], "sea turtle")
        self.assertFalse(self.p.view("Reed")["place"]["forms"])
        self.act("Finch", "shift", form=hidden["main"])
        self.act("Finch", "exit")
        self.assertFalse(self.p.view("Reed")["place"]["forms"])
        self.assertEqual(self.p.view("Finch")["avatar"]["current"], "sea turtle")
        self.assertNotIn("Finch", json.dumps(website()))
        self.assertEqual(self.p.state, Pilot(self.path, DEFAULT, self.edition).state)

    def test_every_seat_can_shift_without_changing_authority_or_world(self):
        self.act(ADMIN, "take")
        self.act("Reed", "visit", room=LOBBY)
        self.act("Reed", "propose", target=LOBBY, title="Quay Lantern")
        self.act("Finch", "visit", room=HOME + "_0001")
        self.act("Finch", "participate", choice="Write a line", text="The tide watches")
        for alias in (ADMIN, "Reed", "Finch"):
            self.act(alias, "favorite", form="fox")
            before = {k: v for k, v in self.p.state.items() if k != "avatars"}
            for form in self.p.view(alias)["avatar"]["choices"]:
                view = self.act(alias, "shift", form=form)
                avatar = view["avatar"]
                self.assertEqual((avatar["current"], avatar["main"]), (form, "fox"))
                self.assertEqual(avatar["visible"], alias != ADMIN)
                self.assertEqual(view["alias"], alias)
                self.assertEqual(before, {k: v for k, v in self.p.state.items() if k != "avatars"})
        self.assertTrue(self.p.view(ADMIN)["chair"])
        self.assertTrue(self.p.view("Reed")["proposals"][0]["can_vote"])
        self.assertFalse(self.p.view("Finch")["place"]["menu"])
        with self.assertRaises(ValueError):
            self.act("Finch", "participate", choice="Write a line", text="An encore")
        with self.assertRaises(ValueError):
            self.act("Finch", "vote", proposal=3, vote="yes")

    def test_no_forged_form_choice_or_stale_disclosure(self):
        self.act("Reed", "shift", form="egret")
        for cmd in (dict(op="shift"), dict(op="favorite", form=None),
                    dict(op="shift", form="ADMIN"), dict(op="shift", form=["owl"]),
                    dict(op="shift", form="owl", alias="Reed"),
                    dict(op="favorite", form="fox", visible=True), dict(op="hide-form", form="fox")):
            with self.assertRaises(ValueError):
                self.p.act("Finch", self.p.rev, "bad", cmd)
        with self.assertRaises(Conflict):
            self.p.act("Reed", 0, "stale", dict(op="shift", form="egret"))
        self.assertEqual(self.p.rev, 1)
        self.assertEqual(self.p.view("Reed")["avatar"]["current"], "egret")

    def test_alias_speech_relay_and_free_exit(self):
        with self.assertRaises(ValueError):
            self.act("Finch", "say", text="from outside")
        self.act("Finch", "visit", room=OLD)
        self.act("Finch", "say", text="A question for the quay")
        view = self.act("Reed", "visit", room=LOBBY)
        self.assertEqual(view["place"]["chat"], [{"alias": "Finch", "text": "A question for the quay"}])
        self.assertNotIn("visitor", json.dumps(view))
        view = self.act("Finch", "visit", room=HOME + "_0001")
        self.assertFalse(view["place"]["chat"])
        self.assertEqual(view["place"]["menu"], ["Write a line"])
        self.act("Finch", "participate", choice="Write a line", text="The old name floats on water")
        with self.assertRaises(ValueError):
            self.act("Finch", "participate", choice="Write a line", text="An echo")
        self.act("Reed", "visit", room=HOME + "_0001")
        v = self.act("Reed", "participate", choice="Write a line", text="A second lantern drifts ashore")
        self.assertEqual(len(v["place"]["lines"]), 2)
        self.assertIsNone(self.p.act("Finch", 0, "depart", {"op": "exit"})["room"])
        self.assertEqual(Pilot(self.path, DEFAULT, self.edition).view("Reed"), self.p.view("Reed"))

    def test_each_native_room_advances_and_replays(self):
        for entry in website()["rooms"][1:]:
            v = self.act("Finch", "visit", room=entry["id"])
            line = "A boat glides under the moon" if entry["id"].endswith("_0001") else ""
            first = v["place"]["menu"][0]
            self.act("Finch", "participate", choice=first, text=line)
        other = Pilot(self.path, DEFAULT, self.edition)
        self.assertEqual(self.p.state, other.state)
        self.assertTrue(all(w["steps"] == 1 for k, w in other.state["cabin"]["worlds"].items()
                            if k != "hub"))

    def test_rename_and_website_boundary(self):
        public = website()
        self.assertEqual(public["rooms"][0]["address"], OLD)
        for a in ("Reed", "Moss"):
            self.act(a, "visit", room=LOBBY)
        self.act("Reed", "propose", target=LOBBY, title="Quay Lantern")
        signed = self.act("Reed", "vote", proposal=3, vote="yes")
        self.assertEqual(signed["rooms"][0]["address"], OLD)
        self.assertNotIn("votes", signed["proposals"][0])
        self.assertFalse(self.p.view(ADMIN)["proposals"])
        self.act("Moss", "vote", proposal=3, vote="yes")
        arrived = self.act("Finch", "visit", room=OLD)
        self.assertEqual(arrived["room"], LOBBY)
        self.assertEqual(arrived["rooms"][0]["title"], "Quay Lantern")
        self.assertTrue(arrived["place"]["caption"].startswith("Commons Lobby on your map?"))
        self.assertTrue(self.p.view("Reed")["place"]["caption"].startswith("Quay Lantern ·"))
        self.assertNotIn("Quay Lantern", json.dumps(website()))
        self.assertEqual(public, website())
        self.assertEqual(arrived, Pilot(self.path, DEFAULT, self.edition).view("Finch"))

    def test_no_extra_vote_or_admin_from_guest(self):
        self.act("Finch", "visit", room=LOBBY)
        for command in ({"op": "take"}, {"op": "found"}, {"op": "visit", "room": OLD, "alias": ADMIN},
                        {"op": "propose", "target": LOBBY, "title": "Meadow"},
                        {"op": "cycle", "scope": HOME, "title": "Uninvited"}):
            with self.assertRaises(ValueError):
                self.p.act("Finch", 1, "refused", command)
        self.assertEqual(self.p.rev, 1)
        with self.assertRaises(ValueError):
            self.act(ADMIN, "found")
        self.act(ADMIN, "take")
        with self.assertRaises(ValueError):
            self.act(ADMIN, "vote", proposal=1, vote="yes")
        self.act(ADMIN, "found")
        self.assertFalse(self.act(ADMIN, "stand")["chair"])
        self.act("Finch", "visit", room=BELLS)
        rec = self.act("Finch", "participate", choice="Ring E", text="")
        self.assertIn("Finch", rec["place"]["caption"])
        self.assertEqual(len(website()["rooms"]), 7)
        self.assertEqual(len(rec["rooms"]), 8)

    def test_local_and_common_work(self):
        roster = {"residents": {**DEFAULT["residents"], "Vale": "OW_001_02"}, "visitors": []}
        self.p = Pilot.create(self.folder / "second.sqlite", roster)
        for alias in roster["residents"]:
            self.act(alias, "visit", room=LOBBY)
        self.act("Reed", "cycle", scope=HOME, title="Sign painting")
        self.act("Reed", "block", cycle=4, title="Door signs")
        self.act("Reed", "brick", block=5, title="Lantern", evidence="Name, number, direction")
        self.assertFalse(self.p.view("Vale")["cycles"])
        for alias in ("Reed", "Vale"):
            with self.assertRaises(ValueError):
                self.act(alias, "review", brick=6, verdict="accept", reason="Checked")
        self.act("Moss", "review", brick=6, verdict="revise", reason="Keep both names.")
        self.act("Reed", "brick", block=5, title="Two names", evidence="Older name below new one")
        self.act("Moss", "review", brick=8, verdict="accept", reason="Both can be read.")
        self.act("Reed", "close", cycle=4)
        self.act("Vale", "cycle", scope="OW_001", title="Share our signs")
        self.assertEqual(len(self.p.view("Reed")["cycles"]), 2)
        self.assertEqual(len(self.p.view("Vale")["cycles"]), 1)
        self.assertEqual(Pilot(self.p.path, roster, self.p.edition).view("Moss"), self.p.view("Moss"))

    def test_concurrency_and_integrity(self):
        cmd = {"op": "visit", "room": LOBBY}
        def enter(a):
            try:
                self.p.act(a, 0, a, cmd)
                return a
            except Conflict:
                return None
        with ThreadPoolExecutor(2) as pool:
            winners = list(filter(None, pool.map(enter, ("Reed", "Moss"))))
        self.assertEqual(len(winners), 1)
        a = winners[0]
        self.assertEqual(self.p.act(a, 0, a, cmd)["rev"], 1)
        with self.assertRaises(Conflict):
            self.p.act(a, 1, a, {"op": "exit"})
        with self.assertRaises(ValueError):
            Pilot(self.path, {"residents": {}, "visitors": []}, self.edition)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE receipts SET alias='Finch'")
        with self.assertRaisesRegex(ValueError, "verification failed"):
            Pilot(self.path, DEFAULT, self.edition)

    def test_invitations_do_not_cross_editions(self):
        other = self.folder.parent / "other"
        desk.create(other, DEFAULT)
        self.path.write_bytes((other / "pilot.sqlite").read_bytes())
        with self.assertRaisesRegex(ValueError, "edition"):
            desk.server(self.folder)
        unrelated = self.folder / "unrelated.sqlite"
        with closing(sqlite3.connect(unrelated)) as db:
            db.execute("CREATE TABLE original (id INTEGER)")
        untouched = unrelated.read_bytes()
        self.path.write_bytes(untouched)
        with self.assertRaises(ValueError):
            desk.server(self.folder)
        self.assertEqual(untouched, self.path.read_bytes())

    def test_ledger_checks_writer_and_truncation(self):
        stale = Pilot(self.path, DEFAULT, self.edition)
        self.act("Reed", "visit", room=LOBBY)
        with self.assertRaises(Conflict):
            stale.act("Moss", 0, "stale", {"op": "visit", "room": LOBBY})
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM receipts")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            Pilot(self.path, DEFAULT, self.edition)

    def test_loopback_permissions(self):
        host = desk.server(self.folder)
        thread = Thread(target=host.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(host.server_close)
        self.addCleanup(host.shutdown)

        def send(path="/api/view", token=None, body=None, **headers):
            if token:
                headers["Authorization"] = "Bearer " + token
            with closing(HTTPConnection("127.0.0.1", host.server_port, timeout=4)) as c:
                c.request("POST" if body else "GET", path, json.dumps(body) if body else None,
                          {**headers, "Content-Type": "application/json"})
                r = c.getresponse()
                return r.status, r.read()
        token = self.invites["Finch"]
        self.assertEqual(send("/public.json")[0], 200)
        self.assertEqual(send()[0], 401)
        self.assertEqual(send(Host="outside.invalid")[0], 403)
        self.assertEqual(send(token=token, Origin="https://outside.invalid")[0], 403)
        self.assertEqual(send("/invitations.json")[0], 404)
        self.assertEqual(send("/api/view?key=" + token)[0], 404)
        for path in desk.ASSETS:
            self.assertEqual(send(path)[0], 200)
        args = {"rev": 0, "key": "one", "command": {"op": "visit", "room": OLD}}
        self.assertEqual(send("/api/act", token, {**args, "alias": ADMIN})[0], 400)
        status, data = send("/api/act", token, args)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)["alias"], "Finch")
        self.assertEqual(send("/api/act", token, {**args, "key": "two"})[0], 409)
        self.assertNotIn(token.encode(), self.path.read_bytes())
        self.assertNotIn(token.encode(), data)


if __name__ == "__main__":
    unittest.main()
