"""Replay the pickup notice with the same inbox and search as the Linux desk."""
from __future__ import annotations

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from deploy.host import answer, ingest, make_proxy, question
from deploy.inbox import Inbox


def replay():
    observations = {}
    with TemporaryDirectory() as folder:
        root = Path(folder)
        notice = root / "pickup.txt"
        calls = []

        def replace(day):
            text = f"Parcel pickup starts on {day}."
            notice.write_text(text, encoding="utf-8")
            ingest(root, notice, text)

        def search(text):
            calls.append(text)
            return answer(make_proxy(root), question(text))

        def observe(key, operation):
            before = len(calls)
            code, record = operation()
            # Never export the index, private paths or full transport payload.
            observations[key] = dict(
                request_id=record["request_id"], status=code, state=record["state"],
                excerpt=record.get("answer", ""), searches=len(calls) - before,
            )

        replace("Thursday")
        original = dict(request_id="desk-1", question="pickup")
        observe("first", lambda: Inbox(root).submit(original, search))
        replace("Friday")
        box = Inbox(root)
        observe("lookup", lambda: box.lookup("desk-1"))
        observe("repeat", lambda: box.submit(original, search))
        observe("conflict", lambda: box.submit(dict(original, question="hours"), search))
        observe("fresh", lambda: box.submit(dict(original, request_id="desk-2"), search))
    return observations


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
