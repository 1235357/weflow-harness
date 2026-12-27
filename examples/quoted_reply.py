"""Count entries into two in-memory adapters. Nothing leaves this process."""
from inspect import signature
import json


def naive(adapter, request_id, lookup):
    try:
        return adapter(request_id, quote="Pickup time?")
    except TypeError:
        # Wrong assumption: Python rejected the keyword before the call began.
        return adapter(request_id)


def checked(adapter, request_id, lookup):
    options = {"quote": "Pickup time?"}
    try:
        signature(adapter).bind(request_id, **options)
    except TypeError:
        # Both sample signatures are known. Binding never runs the adapter.
        options = {}

    try:
        return adapter(request_id, **options)
    except TypeError:
        # The adapter may already have recorded this request.
        return "send_recorded" if lookup(request_id) == "sent" else "unconfirmed"


def run(policy, *, legacy=False, receipt="unknown", request_id="r1"):
    entries, lookups = [], []

    def old(key):
        entries.append({"id": key, "quoted": False})
        return "accepted"

    def current(key, *, quote=None):
        entries.append({"id": key, "quoted": quote is not None})
        if quote is not None:
            # A missing response body causes TypeError AFTER registration.
            return json.loads(None)
        return "accepted"

    def lookup(key):
        lookups.append(key)
        return receipt if key == request_id else "unknown"

    result = policy(old if legacy else current, request_id, lookup)
    return {
        "adapter_entries": len(entries),
        "entries": entries,
        "lookups": lookups,
        "result": result,
    }


def replay():
    return {
        "legacy_naive": run(naive, legacy=True),
        "legacy_checked": run(checked, legacy=True),
        "current_naive": run(naive),
        "current_checked_sent": run(checked, receipt="sent"),
        "current_checked_unknown": run(checked),
    }


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
