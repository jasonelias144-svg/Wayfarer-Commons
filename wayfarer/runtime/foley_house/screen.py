"""Render both soundtracks from a sealed visitor ledger and make an offline screening."""

import argparse
import base64
from html import escape
import io
import json
from pathlib import Path
import subprocess
import tempfile

from . import film, sound
from world_visits import foley
from world_visits.replay import replay


def data_url(mime, data):
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def timecode(seconds):
    return f"00:00:{seconds:06.3f}"


def cue_sheet(actions, role):
    rows = []
    captions = ["WEBVTT", ""]
    for (movement, seconds, menu), event in zip(foley.CUES, actions, strict=True):
        choice = event["action"]
        description = menu.get(choice, "Room tone only.")
        rows.append(
            f"<li><span>{seconds:g}s · {escape(movement)}</span>"
            f"<b>{escape(choice)}</b><small>{escape(event['actor'])}</small></li>"
        )
        captions.extend(
            [f"{timecode(seconds)} --> {timecode(seconds + 2.2)}", description, ""]
        )
    credits = ", ".join(dict.fromkeys(event["actor"] for event in actions))
    return (
        f"<h3>{escape(credits)}</h3><p>{escape(foley.BRIEFS[role])}</p><ol>{''.join(rows)}</ol>",
        data_url("text/vtt", "\n".join(captions).encode()),
    )


def write_screening(out, events, cuts):
    poster = io.BytesIO()
    film.frame(0).save(poster, format="JPEG", quality=88)
    template = Path(__file__).with_name("screening.html").read_text()
    template = template.replace("{{POSTER}}", data_url("image/jpeg", poster.getvalue()))
    for index, role in enumerate(foley.BRIEFS, 1):
        actions = [e for e in events if e["kind"] == "act" and e["role"] == role][
            -len(foley.CUES) :
        ]
        if [e["action"] for e in actions] != cuts[role]:
            raise ValueError("cue credits disagree with the sealed cut")
        sheet, captions = cue_sheet(actions, role)
        template = template.replace(f"{{{{SHEET{index}}}}}", sheet)
        template = template.replace(f"{{{{VTT{index}}}}}", captions)
        path = out / f"Cut-{index}.mp4"
        template = template.replace(
            f"{{{{VIDEO{index}}}}}", data_url("video/mp4", path.read_bytes())
        )
    (out / "The-Spare-Key.html").write_text(template)


def screen(ledger, out):
    record = json.loads(ledger.read_text())
    if record["world"] != foley.ROOM:
        raise ValueError("expected a Foley House visit")
    verified = replay(record["events"], record["world"])
    if verified != record["verified"] or not verified["sealed"]:
        raise ValueError("screening needs a replayable sealed pair")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        silent = Path(scratch) / "picture.mp4"
        film.render(silent)
        for index, role in enumerate(foley.BRIEFS, 1):
            audio = Path(scratch) / "track.wav"
            sound.write_wav(audio, verified["cuts"][role])
            subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    str(silent),
                    "-i",
                    str(audio),
                    "-map",
                    "0:v:0",
                    "-map",
                    "1:a:0",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "160k",
                    "-movflags",
                    "+faststart",
                    "-shortest",
                    str(out / f"Cut-{index}.mp4"),
                ],
                check=True,
            )
    write_screening(out, record["events"], verified["cuts"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("ledger", type=Path)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    screen(args.ledger, args.destination)
