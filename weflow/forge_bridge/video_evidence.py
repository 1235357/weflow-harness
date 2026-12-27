"""Check the export registration. The content still needs a player and a reviewer."""
import re
from urllib.parse import urlsplit


def is_version(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"sha256:[0-9a-f]{64}", value))


def is_preview(row: dict, project: str) -> bool:
    if not project or row.get("project_id") != project:
        return False
    if row.get("qa_status") != "approved" or row.get("final_present") is not True:
        return False
    url = row.get("video_url")
    if not isinstance(url, str) or any(c.isspace() for c in url):
        return False
    try:
        link = urlsplit(url)
        if link.scheme not in ("http", "https") or not link.hostname or link.username is not None:
            return False
    except ValueError:
        return False
    if not {"artifact_version", "approval_binding", "reviewed_export"}.intersection(row):
        # Old Forge exposes file presence but cannot attest to a specific revision.
        return True
    return (is_version(row.get("artifact_version")) and row.get("approval_binding") == "matched"
            and row.get("reviewed_export") is True)


def is_reviewed_cut(row: dict, project: str) -> bool:
    """A legacy preview may be watchable without identifying the reviewed bytes."""
    return is_preview(row, project) and is_version(row.get("artifact_version"))
