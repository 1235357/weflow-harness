"""Replay a synthetic workflow or advance one local case. Use sample text only."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from weflow.orchestration.team_workflow import ACTION_NAMES, TeamWorkflow, last_verified_cut, replay

__all__ = ["TeamWorkflow", "last_verified_cut", "replay"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="Persist local actions in this sample SQLite file")
    parser.add_argument("action", nargs="?", choices=[*ACTION_NAMES, "get", "list"])
    parser.add_argument("fields", nargs="?", type=json.loads, default={}, help="JSON object")
    args = parser.parse_args()
    if bool(args.db) != bool(args.action) or not isinstance(args.fields, dict):
        parser.error("Supply --db and an action together, with optional JSON fields")
    try:
        if not args.action:
            result = replay()
        else:
            workflow = TeamWorkflow(args.db)
            if args.action == "get":
                result = workflow.get(**args.fields)
            elif args.action == "list":
                result = workflow.list_cases(**args.fields)
            else:
                result = workflow.apply(args.action, **args.fields)
    except (ValueError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
