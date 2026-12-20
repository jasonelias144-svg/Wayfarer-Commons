"""Executed by the Hermes interpreter configured by the owner."""

import json
import os
import sys
from urllib.parse import urlparse
from uuid import uuid4


def main():
    from run_agent import AIAgent

    sys.path.insert(0, os.environ["CABIN_COUNCIL"])
    from room_entry import room_entry

    endpoint = os.environ.get("CABIN_MODEL_URL", "http://127.0.0.1:18469/v1")
    if urlparse(endpoint).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("This practice radio uses a local model endpoint.")
    packet = json.load(sys.stdin)
    q = packet["question"]
    ctx = q["context"]
    brief = room_entry(
        "You are Hermes, a returning resident and collaborator. You are hearing a transmission from the ADMIN cabin in a private practice multiverse. Answer in your own words or pass. The office records your spoken response.",
        "You have your returning council profile. Your private notes stay with you.",
    )
    if q["invite"]:
        brief += " If you choose to contribute, return exactly one line starting with LINE and a space, then up to 16 words of your own verse. This proposes the line. The cabin will show you the exact text and ask for separate confirmation. You may also reply normally."
    evidence = {
        "world": ctx["title"],
        "rule": ctx["rule"],
        "exhibit": ctx["exhibit"],
        "lines": ctx["lines"],
        "last_poem": ctx["poem"],
        **{
            key: ctx[key]
            for key in ("score", "room_library", "room_library_size")
            if key in ctx
        },
    }
    prompt = (
        "World at dispatch: "
        + json.dumps(evidence, ensure_ascii=False)
        + "\n\n"
        + q["text"]
    )
    sid = str(uuid4())
    agent = AIAgent(
        model="qwen2.5-3b-instruct",
        provider="custom",
        api_mode="chat_completions",
        base_url=endpoint,
        api_key="local-only",
        session_id=sid,
        enabled_toolsets=["memory"],
        skip_context_files=True,
        skip_background_review=True,
        max_tokens=300,
        max_iterations=4,
        quiet_mode=True,
        request_overrides={"temperature": 0.55, "seed": 918},
    )
    try:
        result = agent.run_conversation(
            prompt, system_message=brief, conversation_history=packet["history"]
        )
        if result.get("error") or not result.get("final_response"):
            raise RuntimeError("Hermes did not finish a spoken reply.")
        print(
            "CABIN_REPLY\n"
            + json.dumps({"text": result["final_response"], "session": sid})
        )
    finally:
        agent.close()


if __name__ == "__main__":
    main()
