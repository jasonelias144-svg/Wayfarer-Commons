"""Resident tools for the three file-making rooms and the shared history channel."""

import json
import sys
from functools import lru_cache
from pathlib import Path

from settings import ROOT

sys.path.insert(0, str(ROOT / "composition-runtime"))

ROOMS = {
    "composition-music": ("music", "Music Composition"),
    "composition-text": ("text", "Writing Room"),
    "composition-code": ("code", "Code Composition"),
}
PAGE = 800
INDEX = 5
SCHEMA = """
create table if not exists composition_desks
 (name text not null, desk text not null, data text not null, primary key(name,desk));
create table if not exists composition_outbox
 (id text primary key, actor text not null, command text not null, outcome text);
"""


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


@lru_cache(maxsize=1)
def library():
    from composition_library import HistoryLibrary

    return HistoryLibrary(Path((ROOT / "composition-library.path").read_text().strip()))


@lru_cache(maxsize=32)
def store(path):
    from composition_worlds import Studio

    return Studio(path.parent / "composition-works")


def desk(w, who, name):
    row = w.db.execute(
        "select data from composition_desks where name=? and desk=?", (who, name)
    ).fetchone()
    return json.loads(row[0]) if row else {}


def save_desk(w, who, name, value):
    w.db.execute(
        "insert or replace into composition_desks values(?,?,?)",
        (who, name, encode(value)),
    )


def library_call(request):
    """Shared read-only channel interface for any participant, room and model backend."""
    h = library()
    operation = request.get("action", "browse")
    if operation == "browse":
        return h.browse(
            request.get("route", "chronology"),
            offset=request.get("offset", 0),
            limit=request.get("limit", INDEX),
        )
    if operation == "search":
        return h.search(
            request["query"],
            offset=request.get("offset", 0),
            limit=request.get("limit", INDEX),
        )
    if operation == "read":
        return h.read(
            request["id"],
            offset=request.get("offset", 0),
            limit=request.get("limit", PAGE),
        )
    raise ValueError("Choose browse, search or read.")


def history_actions(w, who):
    out = {
        "history-search": "Ask the full project-history library, channel 1. Put your search words in text.",
        "history-timeline": "Browse complete works in chronological order.",
        "history-tour": "Browse works in the order Jason presented them.",
        "history-notes": "Read Jason’s attributed notes.",
    }
    v = desk(w, who, "history")
    for j, item in enumerate(v.get("items", []), 1):
        out["history-open-" + str(j)] = (
            "Open " + item["title"][:100] + " [" + item["id"] + "]"
        )
    if v.get("next_list") is not None:
        out["history-more"] = "Show the next catalog or search results."
    if v.get("read_id"):
        if v.get("next_page") is not None:
            out["history-next"] = "Read the next page of " + v["read_id"]
        if v["offset"]:
            out["history-previous"] = "Reread the previous page of " + v["read_id"]
    return out


def lookup(w, who, choice, text):
    v = desk(w, who, "history")
    if choice in {
        "history-tour",
        "history-timeline",
        "history-search",
        "history-more",
        "history-notes",
    }:
        if choice == "history-more":
            req = dict(v["req"], offset=v["next_list"])
        elif choice == "history-search":
            query = text.strip()
            if query in ("", "-") or len(query) > 180:
                raise ValueError("Enter up to 180 search characters")
            req = {"action": "search", "query": query}
        else:
            req = {
                "action": "browse",
                "route": {
                    "history-tour": "guided",
                    "history-notes": "notes",
                    "history-timeline": "chronology",
                }[choice],
            }
        result = library_call(req)
        items = [
            {k: r[k] for k in ("id", "title", "excerpt_offset") if k in r}
            for r in result["items"]
        ]
        v.update(req=req, items=items, next_list=result["next"])
        payload = {"channel": 1, "results": items, "next": v["next_list"]}
    else:
        if choice.startswith("history-open-"):
            item = v["items"][int(choice.rsplit("-", 1)[1]) - 1]
            ident = item["id"]
            offset = item.get("excerpt_offset") or 0
        else:
            ident = v["read_id"]
            offset = (
                v["next_page"]
                if choice == "history-next"
                else max(0, v["offset"] - PAGE)
            )
        result = library_call({"action": "read", "id": ident, "offset": offset})
        v.update(read_id=ident, offset=offset, next_page=result["next"])
        payload = {
            "channel": 1,
            "id": ident,
            "offset": offset,
            "next": result["next"],
            "total": result["total"],
            "excerpt": result["text"],
        }
    save_desk(w, who, "history", v)
    return payload


def project_menu(w, who, kind):
    st = store(w.office.path)
    chosen = desk(w, who, kind).get("id")
    from edition_lessons import menu as study_menu

    opts = study_menu(w, who, kind)
    projects = st.list_projects(kind)
    for c in st.catalog()[kind]:
        opts["studio-new-" + c["id"]] = (
            "Start “" + c["title"] + "” with a project title in text."
        )
    page = desk(w, who, kind).get("catalog", 0)
    if page >= len(projects):
        page = 0
    for p in projects[page : page + INDEX]:
        opts["studio-join-" + p["id"]] = (
            "Open "
            + p["title"]
            + " (revision "
            + str(p["revision"])
            + ", "
            + p["status"]
            + ")"
        )
    if page + INDEX < len(projects):
        opts["studio-more"] = "Browse next projects."
    if page:
        opts["studio-first"] = "Browse projects from the beginning."
    if chosen:
        p = st.project(chosen)
        if p["status"] == "draft":
            opts["studio-write"] = (
                "Add a full contribution to "
                + p["title"]
                + " revision "
                + str(p["revision"])
                + ". Supply content in text."
            )
            opts["studio-finish"] = (
                "Validate and export revision "
                + str(p["revision"])
                + " of "
                + p["title"]
                + "."
            )
        if kind == "music" and p["contributions"]:
            parts = list(p["music_state"]["parts"])
            music_bookmark = desk(w, who, kind).get("score_page", {})
            for i, part in enumerate(parts, 1):
                opts["studio-score-" + str(i)] = (
                    "Read the current " + part + " part, with revisions applied."
                )
            part = music_bookmark.get("part")
            if part in parts and music_bookmark.get("revision") == p["revision"]:
                if music_bookmark["bar"] + 4 < p["music_state"]["parts"][part]:
                    opts["studio-score-next"] = "Read the next four bars of " + part
                if music_bookmark["bar"] > 0:
                    opts["studio-score-previous"] = (
                        "Read the preceding four bars of " + part
                    )
        if p["contributions"]:
            opts["studio-reread"] = (
                "Read this project's draft in order from its first contribution."
            )
            bookmark = desk(w, who, kind)
            if bookmark.get("body_offset") is not None:
                opts["studio-read-next"] = (
                    "Read the next passage in this project's draft."
                )
    return opts


def studio_context(w, who, kind):
    st = store(w.office.path)
    d = desk(w, who, kind)
    if not d.get("id"):
        return "Choose an exercise or open a project begun by someone else. Each finished work produces exportable files."
    p = st.project(d["id"])
    c = next(x for x in st.catalog()[kind] if x["id"] == p["challenge_id"])
    contributions = p["contributions"]
    prior = contributions[-1]["body"][-850:] if contributions else ""
    score = p.get("music_state")
    status = (" Score progress: " + encode(score)[:1000] + ".") if score else ""
    return (
        "Project: "
        + p["title"]
        + ". Exercise: "
        + c["brief"]
        + " Requirements: "
        + str(c.get("rules", ""))[:450]
        + " Starter/format: "
        + str(c.get("starter", ""))[:750]
        + status
        + ". Latest desk feedback: "
        + str(d.get("feedback", ""))[:650]
        + ". Latest contribution: "
        + prior
        + ". Read older passages with studio-reread. Keep each turn's contribution substantial."
    )


def project_action(w, who, kind, choice, text, key, observed_revision):
    st = store(w.office.path)
    d = desk(w, who, kind)
    if choice.startswith("studio-study"):
        from edition_lessons import act

        return act(w, who, kind, choice)
    if choice == "studio-more" or choice == "studio-first":
        d["catalog"] = 0 if choice == "studio-first" else d.get("catalog", 0) + INDEX
        save_desk(w, who, kind, d)
        return {"projectPage": d["catalog"] // INDEX + 1}
    if choice.startswith("studio-join-"):
        p = st.project(choice.removeprefix("studio-join-"))
        if p["kind"] != kind:
            raise ValueError("Choose a project in this room")
        save_desk(w, who, kind, {"id": p["id"], "catalog": d.get("catalog", 0)})
        return {"project": p["id"], "revision": p["revision"], "status": p["status"]}
    if choice.startswith("studio-score-"):
        import composition_music as music

        p = st.project(d["id"])
        parts = music.notation_by_part(
            p["challenge_id"], [e["body"] for e in p["contributions"]]
        )
        if choice in ("studio-score-next", "studio-score-previous"):
            book = d["score_page"]
            part = book["part"]
            bar = book["bar"] + (4 if choice == "studio-score-next" else -4)
        else:
            part = list(p["music_state"]["parts"])[int(choice.rsplit("-", 1)[1]) - 1]
            bar = 0
        measures = parts[part].split(" | ") if parts[part] else []
        excerpt = measures[bar : bar + 4]
        d["score_page"] = {"part": part, "bar": bar, "revision": p["revision"]}
        save_desk(w, who, kind, d)
        return {
            "part": part,
            "firstBar": bar + 1,
            "totalBars": len(measures),
            "revision": p["revision"],
            "excerpt": " | ".join(excerpt),
        }
    if choice in ("studio-reread", "studio-read-next"):
        p = st.project(d["id"])
        assembled = "\n\n".join(x["body"] for x in p["contributions"])
        offset = d["body_offset"] if choice == "studio-read-next" else 0
        excerpt = assembled[offset : offset + PAGE]
        d["body_offset"] = (
            offset + len(excerpt) if offset + len(excerpt) < len(assembled) else None
        )
        save_desk(w, who, kind, d)
        return {
            "project": p["id"],
            "revision": p["revision"],
            "excerpt": excerpt,
            "next": d["body_offset"],
        }
    if choice.startswith("studio-new-"):
        op = {
            "op": "create",
            "kind": kind,
            "challenge": choice.removeprefix("studio-new-"),
            "title": text.strip() if text.strip() != "-" else "",
        }
    else:
        p = st.project(d["id"])
        op = {
            "op": "append" if choice == "studio-write" else "finish",
            "kind": kind,
            "id": p["id"],
            "revision": observed_revision,
        }
        if op["op"] == "append":
            op["body"] = text
    request = "composition-" + key
    w.db.execute(
        "insert into composition_outbox values(?,?,?,null)", (request, who, encode(op))
    )
    return {"requested": op["op"], "requestId": request, "room": kind}


def deliver(w):
    """Materialize only previously committed real requests. Retries use identical IDs and input."""
    with w.db:
        w.db.execute("begin immediate")
        while True:
            row = w.db.execute(
                "select id,actor,command from composition_outbox where outcome is null order by rowid limit 1"
            ).fetchone()
            if not row:
                break
            req, who, cmd = row[0], row[1], json.loads(row[2])
            st = store(w.office.path)
            kind = cmd["kind"]
            d = desk(w, who, kind)
            try:
                if cmd["op"] == "create":
                    p = st.create(kind, cmd["challenge"], cmd["title"], who, req)
                elif cmd["op"] == "append":
                    p = st.append(cmd["id"], who, cmd["body"], cmd["revision"], req)
                else:
                    p = st.finish(cmd["id"], who, cmd["revision"], req)
            except ValueError as exc:
                result = {"status": "rejected", "reason": str(exc)[:400]}
                d["feedback"] = result["reason"]
                if cmd["op"] == "append":
                    d["feedback"] += (
                        " Your submitted passage began: " + cmd["body"][:400]
                    )
            else:
                result = {k: p[k] for k in ("id", "revision", "status")}
                d.update(
                    id=p["id"],
                    feedback="Saved "
                    + cmd["op"]
                    + " at revision "
                    + str(p["revision"]),
                    body_offset=None,
                )
            save_desk(w, who, kind, d)
            w.db.execute(
                "update composition_outbox set outcome=? where id=?",
                (encode(result), req),
            )


def counts(w):
    return {
        "requests": w.db.execute("select count(*) from composition_outbox").fetchone()[
            0
        ],
        "remainingDeliveries": w.db.execute(
            "select count(*) from composition_outbox where outcome is null"
        ).fetchone()[0],
        "rejected": w.db.execute(
            "select count(*) from composition_outbox where json_extract(outcome,'$.status')='rejected'"
        ).fetchone()[0],
        "libraryActions": w.db.execute(
            "select count(*) from turns where substr(json_extract(data,'$.choice'),1,8)='history-'"
        ).fetchone()[0],
    }


def final_collection(w):
    """Preserve completed files from a single closed snapshot. Read back an existing export on retry."""
    from hashlib import file_digest, sha256
    from zipfile import ZipFile

    from composition_export import bundle

    studio = store(w.office.path)
    destination = w.office.path.parent / "Finished-Compositions.zip"
    if not destination.exists():
        bundle(studio, destination)
    with ZipFile(destination) as archive:
        if archive.testzip() is not None:
            raise ValueError("Failed to read back the completed compositions archive")
        manifest = json.loads(archive.read("manifest.json"))
        if manifest["format"] != "wayfarer-compositions/1":
            raise ValueError("Unexpected composition archive format")
        count = 0
        for p in manifest["projects"]:
            for item in p["files"]:
                data = archive.read(item["path"])
                if (
                    len(data) != item["bytes"]
                    or sha256(data).hexdigest() != item["sha256"]
                ):
                    raise ValueError(
                        "A completed composition does not match its exported digest"
                    )
                count += 1
    with destination.open("rb") as f:
        checksum = file_digest(f, "sha256").hexdigest()
    return {
        "path": destination.name,
        "projects": len(manifest["projects"]),
        "files": count,
        "sha256": checksum,
    }
