"""Short, isolated checkpoint preflight. No decision is entered into the live world."""

from settings import *
import json, time
from voices import server, decide, engines


def main():
    result = {}
    for engine in [*engines.specs, "openclaw"]:
        t = time.monotonic()
        try:
            with server(engine) as (url, alias):
                opts = ["bell", "rest"]
                reply = decide(
                    engine,
                    url,
                    alias,
                    "Disposable sound-desk rehearsal. Choose bell to ring once, or rest. Return choice and text (a dash is enough). Allowed keys: bell, rest.",
                    opts,
                    17,
                )
                result[engine] = dict(
                    choice=reply["choice"],
                    model=alias,
                    elapsed=round(time.monotonic() - t, 2),
                )
            print(engine, "ok", flush=True)
        except Exception as exc:
            result[engine] = dict(
                failure=type(exc).__name__, elapsed=round(time.monotonic() - t, 2)
            )
            print(engine, "failed", type(exc).__name__, flush=True)
        (ROOT / "backend-rehearsal.part").write_text(json.dumps(result, indent=2))
        (ROOT / "backend-rehearsal.part").replace(ROOT / "backend-rehearsal.json")


if __name__ == "__main__":
    main()
