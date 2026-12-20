"""Offline resident checks with disposable loopback services and synthetic choices."""

from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import tempfile
from threading import Thread
import time
import unittest
from unittest.mock import patch

from . import residents as r


class Mock(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.calls.append((self.path, self.headers.get("Authorization"), body))
        code, result = self.server.answer(json.loads(body) if body else {})
        self.send_response(code)
        self.end_headers()
        try:
            self.wfile.write(json.dumps(result).encode())
        except BrokenPipeError:
            pass

    do_POST = do_GET


class ResidentCheck(unittest.TestCase):
    def local(self, answer):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Mock)
        server.answer, server.calls = answer, []
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        server.url = f"http://127.0.0.1:{server.server_port}"
        return server

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "seat.json"
        self.token = secrets.token_urlsafe(32)
        self.path.touch(mode=0o600)
        self.path.write_text(json.dumps({"Moss": self.token}))
        self.now = int(time.time())
        self.voyage = dict(edition="trial", mode="rehearsal", start=self.now - 5,
                           end=self.now + 3600, status="open", consent="pending",
                           zone=None, ocean="synthetic")
        self.view = dict(alias="Moss", role="resident", room=None, voyage=self.voyage,
                         rooms=[dict(id="OW_001_01_0008", title="Islands")], rev=0,
                         place=dict(menu=[], caption=""), hidden=self.token)
        self.desk = self.local(self.host)
        self.reply = dict(choice="join")
        self.model = self.local(self.brain)
        self.driver = self.open_driver()

    def open_driver(self, model="test"):
        return r.Driver(self.path, self.desk.url, self.model.url, model, period=120)

    def brain(self, data):
        content = self.reply if isinstance(self.reply, str) else json.dumps(self.reply)
        return 200, dict(choices=[dict(finish_reason="stop", message=dict(content=content))])

    def host(self, data):
        if data:
            cmd = data["command"]
            self.view["rev"] += 1
            if cmd["op"] in ("join", "withdraw"):
                self.voyage["consent"] = "joined" if cmd["op"] == "join" else "withdrawn"
            if cmd["op"] == "visit":
                self.view["room"] = cmd["room"]
                self.view["place"]["menu"] = ["Survey local wildlife", "Leave a field note"]
        return 200, self.view

    def turn(self, slot=0):
        with patch.object(time, "time", return_value=self.now + slot * 120):
            return self.driver.turn("Moss")

    def test_separate_consent_travel_play_and_withdrawal(self):
        for slot, (reply, expected) in enumerate([
                (dict(choice="rest"), "rest"), (dict(choice="join"), "join"),
                (dict(choice="visit0"), "visit"), (dict(choice="play0", text=""), "participate"),
                (dict(choice="play1", text="A quiet tide"), "participate"),
                (dict(choice="withdraw", text=""), "withdraw")]):
            self.reply = reply
            self.assertEqual(self.turn(slot), expected)
        self.assertEqual(self.turn(6), "withdrawn")
        self.assertEqual(len(self.model.calls), 6)
        for path, authorization, body in self.model.calls:
            self.assertEqual(path, "/v1/chat/completions")
            self.assertIsNone(authorization)
            self.assertNotIn(self.token.encode(), body)
        posts = []
        for path, authorization, body in self.desk.calls:
            self.assertEqual(authorization, "Bearer " + self.token)
            if path == "/api/act":
                posts.append(json.loads(body))
        self.assertEqual(len(set(p["key"] for p in posts)), 5)
        self.assertEqual(posts[2]["command"]["choice"], "Survey local wildlife")
        self.assertEqual(posts[3]["command"]["text"], "A quiet tide")

    def test_no_guess_or_hidden_commands(self):
        for slot, reply in enumerate(["", {}, {"choice": ""}, {"choice": "visit0"},
                                      {"choice": "join", "op": "take"},
                                      '{"choice":"withdraw","choice":"join"}']):
            self.reply = reply
            self.assertEqual(self.turn(slot), "model-error")
        self.assertEqual(self.view["rev"], 0)

    def test_optional_forms_only_after_join_and_only_by_offered_label(self):
        self.view["avatar"] = dict(main="sphere", current="sphere", visible=False,
                                   choices=["sphere", "sea turtle"])
        self.view["place"]["forms"] = [dict(alias="Finch", form="owl")]
        self.reply = dict(choice="shift1")
        self.assertEqual(self.turn(), "model-error")
        self.assertNotIn(b"sea turtle", self.model.calls[0][2])
        self.voyage["consent"] = "joined"
        self.assertEqual(self.turn(1), "shift")
        self.view["avatar"].update(current="sea turtle", visible=True)
        self.reply = dict(choice="favorite1")
        self.assertEqual(self.turn(2), "favorite")
        body = self.model.calls[-1][2]
        scene = json.loads(json.loads(body)["messages"][1]["content"])["scene"]
        self.assertEqual(scene["avatar"]["current"], "sea turtle")
        self.assertEqual(scene["forms_here"], {"owl": 1})
        self.assertNotIn(b"Finch", body)
        self.reply = dict(choice="hide")
        self.assertEqual(self.turn(3), "hide-form")
        commands = [json.loads(body)["command"] for path, _, body in self.desk.calls if path == "/api/act"]
        self.assertEqual(commands, [dict(op="shift", form="sea turtle"),
                                    dict(op="favorite", form="sea turtle"), dict(op="hide-form")])

    def test_no_inference_for_wrong_seat_clock_or_exposed_secret(self):
        self.view["alias"] = "Other"
        self.assertEqual(self.turn(), "view-error")
        self.view["alias"] = "Moss"
        self.view["role"] = "visitor"
        self.assertEqual(self.turn(), "view-error")
        self.view["role"] = "resident"
        for state in ("waiting", "closed"):
            self.voyage["status"] = state
            self.assertEqual(self.turn(), state)
        self.voyage.update(status="open", consent="joined", ocean=self.token)
        self.assertEqual(self.turn(), "model-error")
        self.assertFalse(self.model.calls)

    def test_no_empty_or_inapplicable_words(self):
        self.voyage["consent"] = "joined"
        self.reply = dict(choice="visit0")
        self.assertEqual(self.turn(), "visit")
        for slot, reply in enumerate([dict(choice="play1", text=" "),
                                      dict(choice="play0", text="No words here"),
                                      dict(choice="play2", text="Other")], start=1):
            self.reply = reply
            self.assertEqual(self.turn(slot), "model-error")
        self.assertEqual(self.view["rev"], 1)

    def test_restart_model_and_edition_binding(self):
        self.assertEqual(self.turn(), "join")
        self.driver = self.open_driver()
        self.assertEqual(self.turn(), "already-offered")
        self.driver = self.open_driver("other")
        self.assertEqual(self.turn(1), "binding-mismatch")
        self.driver = self.open_driver()
        self.voyage["edition"] = "another"
        self.assertEqual(self.turn(1), "binding-mismatch")
        self.assertEqual(len(self.model.calls), 1)

    def test_crash_and_lost_acknowledgement(self):
        self.desk.answer = lambda data: (503, {}) if data else self.host(data)
        self.assertEqual(self.turn(), "uncertain")
        self.driver = self.open_driver()
        self.assertEqual(self.turn(1), "held")
        with closing(self.driver.connect()) as db, db:
            db.execute("UPDATE attempts SET outcome='offered'")
        self.assertEqual(self.turn(2), "held")
        self.assertEqual(len(self.model.calls), 1)

    def test_stop_while_deciding_and_timeout(self):
        self.model.answer = lambda data: self.driver.stop.touch() or self.brain(data)
        self.assertEqual(self.turn(), "stopped")
        self.assertEqual(self.turn(1), "stopped")
        self.driver.stop.unlink()
        self.model.answer = lambda data: time.sleep(0.2) or self.brain(data)
        self.driver.timeout = 0.05
        self.assertEqual(self.turn(2), "model-timeout")
        self.assertEqual(self.view["rev"], 0)

    def test_accepted_post_timeout_holds_next_slot(self):
        original = r.request

        def lost_ack(number, path, *args, **kwargs):
            response = original(number, path, *args, **kwargs)
            if path == "/api/act":
                raise TimeoutError
            return response

        with patch.object(r, "request", lost_ack):
            self.assertEqual(self.turn(), "act-timeout")
        self.assertEqual(self.view["rev"], 1)
        self.driver = self.open_driver()
        self.assertEqual(self.turn(1), "held")
        self.assertEqual(len(self.model.calls), 1)

    def test_conflict_needs_fresh_choice(self):
        self.desk.answer = lambda data: (409, {}) if data else self.host(data)
        self.assertEqual(self.turn(), "conflict")
        self.assertEqual(self.turn(), "already-offered")
        self.assertEqual(self.view["rev"], 0)
        self.desk.answer = self.host
        self.reply = dict(choice="withdraw")
        self.assertEqual(self.turn(1), "withdraw")
        self.assertEqual(len(self.model.calls), 2)

    def test_no_post_when_slot_expires_during_inference(self):
        # Use the real HTTP servers. Only the driver sees this test clock.
        with patch.object(r, "time") as clock:
            clock.strftime = time.strftime
            clock.gmtime = time.gmtime
            clock.time.side_effect = [self.now, self.now + 120]
            self.assertEqual(self.driver.turn("Moss"), "expired")
        self.assertEqual(self.view["rev"], 0)

    def test_withdrawal_with_unwanted_words_holds_without_post(self):
        self.voyage["consent"] = "joined"
        self.view["room"] = "OW_001_01_0008"
        self.view["place"]["menu"] = ["Leave a field note"]
        self.reply = dict(choice="withdraw", text="Please stop")
        self.assertEqual(self.turn(), "withdraw-held")
        self.driver = self.open_driver()
        self.assertEqual(self.turn(1), "held")
        self.assertEqual(len(self.model.calls), 1)
        self.assertEqual(self.view["rev"], 0)
        with closing(self.driver.connect()) as db:
            self.assertEqual(db.execute("SELECT intent,outcome FROM attempts").fetchall(),
                             [("withdraw", "withdraw-held")])
        self.assertNotIn(b"Please stop", self.driver.journal.read_bytes())

    def test_withdrawal_with_unexpected_field_never_joins(self):
        self.reply = dict(choice="withdraw", action="join")
        self.assertEqual(self.turn(), "withdraw-held")
        self.assertEqual(self.turn(1), "held")
        self.assertEqual(self.view["rev"], 0)

    def test_only_loopback_and_owner_only(self):
        for bad in ("http://localhost:1", "http://127.0.0.1:80@somewhere", "https://127.0.0.1:1"):
            with self.assertRaises(ValueError):
                r.port(bad)
        self.path.chmod(0o640)
        with self.assertRaises(ValueError):
            self.open_driver()


if __name__ == "__main__":
    unittest.main()
