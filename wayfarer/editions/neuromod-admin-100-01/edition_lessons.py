"""Optional studio reading. Each resident keeps a bookmark per work independently of their current draft."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode

from edition_studios import INDEX, PAGE, desk, save_desk

SUBJECT = {"music": "music", "text": "writing"}
SHELF_KEYS = {
    "studio-study",
    "studio-study-more",
    "studio-study-first",
    "studio-study-close",
}


@lru_cache(maxsize=1)
def shelf():
    from composition_study import StudyShelf

    return StudyShelf()


def metadata(item):
    return {
        k: item.get(k)
        for k in (
            "id",
            "subject",
            "title",
            "author",
            "description",
            "access",
            "source_url",
            "rights",
            "edition",
            "links",
            "readable",
        )
    }


def location(w, actor, kind):
    return desk(w, actor, "study-shelf-" + kind)


def ordered(subject, here):
    preferred = here.get("recommended", [])
    return sorted(
        shelf().list(subject)["items"],
        key=lambda item: (
            preferred.index(item["id"]) if item["id"] in preferred else len(preferred)
        ),
    )


def menu(w, actor, kind):
    subject = SUBJECT.get(kind)
    if not subject:
        return {}
    name = "studio-study"
    options = {
        name: "Browse optional "
        + subject
        + " studies, examples and source texts. Your open project stays on your desk."
    }
    here = location(w, actor, kind)
    if not here.get("open"):
        return options
    catalog = ordered(subject, here)
    offset = here.get("offset", 0)
    for i, item in enumerate(catalog[offset : offset + INDEX], 1):
        options["studio-study-item-" + str(i)] = "Study " + item["title"]
    if offset + INDEX < len(catalog):
        options["studio-study-more"] = "See further studies on this shelf."
    if offset:
        options["studio-study-first"] = "Return to the first shelf."
    options["studio-study-close"] = (
        "Put the book down and return to your project; keep bookmarks."
    )
    if here.get("item"):
        active = next(r for r in catalog if r["id"] == here["item"])
        page = desk(w, actor, "study-book-" + active["id"])
        if active.get("readable") and page.get("next") is not None:
            options["studio-study-next"] = "Read the next page of " + active["title"]
        if page.get("offset", 0) > 0:
            options["studio-study-previous"] = "Read the preceding page."
            options["studio-study-restart"] = "Open the beginning."
        for i, stop in enumerate(active.get("stops", []), 1):
            options["studio-study-stop-" + str(i)] = "Jump to " + stop["label"]
        for i, asset in enumerate(active.get("assets", []), 1):
            options["studio-study-asset-" + str(i)] = (
                "Inspect " + asset["name"] + ", " + asset["media_type"]
            )
    return options


def read_page(w, actor, item, offset, name=None):
    result = shelf().read(item["id"], offset=offset, limit=PAGE, name=name)
    save_desk(
        w,
        actor,
        "study-book-" + item["id"],
        {
            "name": result["name"],
            "offset": result["offset"],
            "next": result["next_offset"],
        },
    )
    return {
        "id": item["id"],
        "title": result["title"],
        "name": result["name"],
        "offset": result["offset"],
        "excerpt": result["text"],
        "next": result["next_offset"],
        "total": result["total"],
    }


def act(w, actor, kind, choice):
    subject = SUBJECT[kind]
    here = location(w, actor, kind)
    work = desk(w, actor, kind).get("id")
    catalog = ordered(subject, here)
    key = "study-shelf-" + kind
    if choice in SHELF_KEYS:
        if choice == "studio-study-close":
            here["open"] = False
            save_desk(w, actor, key, here)
            return {
                "shelf": subject,
                "returnedToProject": work,
                "bookmark": here.get("item"),
            }
        if choice == "studio-study" and work:
            from edition_studios import store

            st = store(w.office.path)
            challenge = st.project(work)["challenge_id"]
            recommended = next(
                e.get("study", []) for e in st.catalog()[kind] if e["id"] == challenge
            )
            if recommended != here.get("recommended", []):
                here.update(recommended=recommended, offset=0)
                catalog = ordered(subject, here)
        here["open"] = True
        if choice == "studio-study-first":
            here["offset"] = 0
        elif choice == "studio-study-more":
            here["offset"] = here.get("offset", 0) + INDEX
        offset = here.get("offset", 0)
        save_desk(w, actor, key, here)
        return {
            "shelf": subject,
            "available": len(catalog),
            "offset": offset,
            "titles": [r["title"] for r in catalog[offset : offset + INDEX]],
            "suggestedForExercise": [
                r["title"] for r in catalog if r["id"] in here.get("recommended", [])
            ],
            "project": work,
        }
    if choice.startswith("studio-study-item-"):
        # The live referee already matched the exact option with the observed menu.
        item = catalog[here.get("offset", 0) + int(choice.rsplit("-", 1)[1]) - 1]
        here["item"] = item["id"]
        save_desk(w, actor, key, here)
        info = metadata(item)
        if item.get("readable"):
            bookmark = desk(w, actor, "study-book-" + item["id"])
            info.update(
                read_page(
                    w, actor, item, bookmark.get("offset", 0), bookmark.get("name")
                )
            )
        return info
    item = next(r for r in catalog if r["id"] == here["item"])
    if choice.startswith("studio-study-stop-"):
        stop = item["stops"][int(choice.rsplit("-", 1)[1]) - 1]
        page = read_page(w, actor, item, stop["offset"], stop["name"])
        return {"landmark": stop["label"], **page}
    if choice.startswith("studio-study-asset-"):
        asset = item["assets"][int(choice.rsplit("-", 1)[1]) - 1]
        data = {
            "work": item["title"],
            "asset": asset["name"],
            "mediaType": asset["media_type"],
            "bytes": asset["bytes"],
            "url": "/api/study/file?"
            + urlencode({"id": item["id"], "name": asset["name"]}),
        }
        filename, contents = shelf().file(item["id"], asset["name"])
        if filename != Path(asset["name"]).name or len(contents) != asset["bytes"]:
            raise ValueError("The study asset changed. Reopen its shelf.")
        if asset.get("readable"):
            position = desk(w, actor, "study-book-" + item["id"])
            resume = (
                position.get("offset", 0)
                if position.get("name") == asset["name"]
                else 0
            )
            data.update(read_page(w, actor, item, resume, asset["name"]))
        return data
    bookmark = desk(w, actor, "study-book-" + item["id"])
    if choice == "studio-study-next":
        return read_page(w, actor, item, bookmark["next"], bookmark.get("name"))
    if choice == "studio-study-previous":
        return read_page(
            w,
            actor,
            item,
            max(0, bookmark.get("offset", 0) - PAGE),
            bookmark.get("name"),
        )
    if choice == "studio-study-restart":
        return read_page(w, actor, item, 0, bookmark.get("name"))
    raise ValueError("Choose a listed study tool.")
