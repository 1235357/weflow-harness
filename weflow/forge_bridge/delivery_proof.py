"""Verify the Forge opt-in terminal delivery manifest, not approval."""

from __future__ import annotations

import hashlib
import json
import re

_ATTEMPT = re.compile(r"[a-f0-9]{32}")
_DIGEST = re.compile(r"[a-f0-9]{64}")
_FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")
_IDENTITY = ("task_id", "attempt_id", "attempt_number", "state", "created_at",
             "started_at", "completed_at", "retry_count")
_FIELDS = {*_IDENTITY, "schema", "repo", "artifacts", "manifest_id"}


def _matches(pattern: re.Pattern, text: object) -> bool:
    return isinstance(text, str) and pattern.fullmatch(text) is not None


def forge_attempt_order(status: object, task_id: str) -> tuple[int, str] | None:
    if not isinstance(status, dict) or status.get("task_id") != task_id:
        return None
    number, attempt_id = status.get("attempt_number"), status.get("attempt_id")
    if type(number) is int and 0 < number < 2**63 and _matches(_ATTEMPT, attempt_id):
        return number, attempt_id
    return None


def verify_forge_delivery_seal(candidate: object, status: object, task_id: str) -> dict | None:
    """Use only an exact canonical manifest matching independent status readback."""
    if (not isinstance(candidate, dict) or set(candidate) != _FIELDS
            or candidate["task_id"] != task_id or not isinstance(task_id, str) or not task_id
            or type(candidate["schema"]) is not int or candidate["schema"] != 1
            or candidate["state"] not in ("COMPLETED", "REVIEW_REQUIRED")
            or not forge_attempt_order(candidate, task_id) or not forge_attempt_order(status, task_id)
            or not _matches(_DIGEST, candidate["manifest_id"])
            or type(candidate["retry_count"]) is not int or candidate["retry_count"] < 0
            or type(status.get("retry_count")) is not int
            or not _matches(_REPO, candidate["repo"])
            or candidate["repo"].rsplit("/", 1)[1] in (".", "..")):
        return None
    if any(candidate[key] != status.get(key) for key in _IDENTITY):
        return None
    for key in ("created_at", "started_at", "completed_at"):
        if not isinstance(candidate[key], str) or not 0 < len(candidate[key]) <= 64:
            return None
    if status.get("repo") and status["repo"] != candidate["repo"]:
        return None

    entries = candidate["artifacts"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= 4:
        return None
    names = []
    for entry in entries:
        if (not isinstance(entry, dict) or set(entry) != {"name", "size", "sha256"}
                or not _matches(_FILE, entry["name"])
                or type(entry["size"]) is not int or not 1 <= entry["size"] <= 256 * 1024
                or not _matches(_DIGEST, entry["sha256"])):
            return None
        names.append(entry["name"])
    if names != sorted(names) or len({name.lower() for name in names}) != len(names):
        return None
    body = {key: value for key, value in candidate.items() if key != "manifest_id"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if hashlib.sha256(canonical).hexdigest() != candidate["manifest_id"]:
        return None
    return {**json.loads(canonical), "manifest_id": candidate["manifest_id"]}


def review_evidence(record: dict) -> dict:
    """Only describe evidence in the local review; no approval or live freshness claim."""
    result = {"acceptance": "unverified", "evidence": "unconfirmed",
              "message": "缺少可复核的执行回执，请重新核对本次产物。"}
    state = record.get("delivery_seal_state")
    if state == "CONFLICT":
        return dict(result, evidence="conflict", message="同次执行的产物凭据冲突，请核对清单，暂勿验收。")
    if state == "SUPERSEDED":
        return dict(result, evidence="superseded", message="旧凭据已失效，请查询最新执行记录。")
    collection = record.get("collection")
    if state != "OBSERVED" or not record.get("review_revision") or not isinstance(collection, dict):
        return result
    seal = verify_forge_delivery_seal(collection.get("forge_delivery_seal"),
                                      collection.get("delivery_status_readback"), record.get("forge_task_id"))
    if not seal or collection.get("forge_attempt_id") != seal["attempt_id"]:
        return result
    count = len(seal["artifacts"])
    return dict(result, evidence="manifest_matched", artifact_count=count,
                message=f"本地审核记录中的 {count} 项产物清单与执行回执一致。仍需核对产物内容和验收标准。")
