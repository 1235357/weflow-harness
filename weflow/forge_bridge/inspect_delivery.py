"""Check a local artifact directory against a manifest and independent status."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

if __package__:
    from .delivery_proof import verify_forge_delivery_seal
else:  # Permit an isolated source-checkout invocation with python -I -B -S.
    sys.path.insert(0, str(Path(__file__).absolute().parent))
    from delivery_proof import verify_forge_delivery_seal


class _Invalid(ValueError):
    """Only fixed reason codes cross the CLI boundary."""


def _path(raw):
    text = os.fspath(raw)
    if not isinstance(text, str) or not text or text.startswith(("//", "\\\\")) or "://" in text:
        raise _Invalid("unsafe_path")
    path = Path(text)
    if ".." in path.parts or (path.drive and not path.is_absolute()):
        raise _Invalid("unsafe_path")
    path = path.absolute()
    if os.name == "nt":
        import ctypes
        if not re.fullmatch("[a-zA-Z]:", path.drive):
            raise _Invalid("unsafe_path")
        if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 5, 6):
            raise _Invalid("unsafe_path")
        for part in path.parts[1:]:
            if (":" in part or part.endswith((" ", ".")) or
                    re.fullmatch(r"CON|NUL|AUX|PRN|CONIN\$|CONOUT\$|(?:LPT|COM)[0-9¹²³]",
                                 part.split(".", 1)[0].rstrip(), re.I)):
                raise _Invalid("unsafe_path")
    return path


def _windows_handle(path, directory):
    """Pin each component without delete sharing. Inspect the opened reparse point."""
    import _winapi
    import ctypes

    open_reparse_point = 0x00200000
    backup_semantics = 0x02000000
    flags = open_reparse_point | (backup_semantics if directory else 0)
    access = 0x80 if directory else _winapi.GENERIC_READ
    handle = _winapi.CreateFile(str(path), access, 3 if directory else 1, 0, _winapi.OPEN_EXISTING, flags, 0)
    try:
        # FileAttributeTagInfo contains the attributes and the reparse tag.
        attrs = (ctypes.c_uint32 * 2)()
        ok = ctypes.windll.kernel32.GetFileInformationByHandleEx(
            ctypes.c_void_p(handle), 9, ctypes.byref(attrs), ctypes.sizeof(attrs))
        if (not ok or attrs[0] & stat.FILE_ATTRIBUTE_REPARSE_POINT or
                bool(attrs[0] & stat.FILE_ATTRIBUTE_DIRECTORY) != directory):
            raise _Invalid("unsafe_path")
        return handle
    except BaseException:
        _winapi.CloseHandle(handle)
        raise


def _directory(path, stack):
    # On POSIX all lookups stay relative to a pinned directory descriptor.
    # On Windows hold a non-replaceable handle for every path component.
    if os.name == "nt":
        import _winapi
        current = Path(path.anchor)
        for part in path.parts[1:]:
            current /= part
            stack.callback(_winapi.CloseHandle, _windows_handle(current, True))
        return current
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, flags)
    stack.callback(os.close, fd)
    for part in path.parts[1:]:
        fd = os.open(part, flags, dir_fd=fd)
        stack.callback(os.close, fd)
    return fd


def _open_file(directory, name):
    if os.name == "nt":
        import _winapi
        import msvcrt
        handle = _windows_handle(_path(directory / name), False)
        try:
            return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
        except BaseException:
            _winapi.CloseHandle(handle)
            raise
    initial = os.stat(name, dir_fd=directory, follow_symlinks=False)
    if not stat.S_ISREG(initial.st_mode):
        raise _Invalid("unsafe_file")
    return os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)


def _read(directory, name, limit, identities):
    with os.fdopen(_open_file(directory, name), "rb") as source:
        info = os.fstat(source.fileno())
        identity = (info.st_dev, info.st_ino)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or identity in identities:
            raise _Invalid("unsafe_file")
        if info.st_size > limit:
            raise _Invalid("file_too_large")
        identities.add(identity)
        data = source.read(limit + 1)
        after = os.fstat(source.fileno())
        if (len(data) != info.st_size or after.st_size != info.st_size
                or after.st_mtime_ns != info.st_mtime_ns or after.st_nlink != 1):
            raise _Invalid("file_changed")
        return data


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise _Invalid("invalid_json")
    return obj


def _invalid_number(_):
    raise _Invalid("invalid_json")


def _document(raw, identities):
    path = _path(raw)
    with ExitStack() as stack:
        directory = _directory(path.parent, stack)
        data = _read(directory, path.name, 64 * 1024, identities)
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_invalid_number)
    except (ValueError, RecursionError) as exc:
        raise _Invalid("invalid_json") from exc


def _check_names(directory, names):
    remaining = set(names)
    with ExitStack() as stack:
        if os.name != "nt":
            # Give each scan its own directory offset on the pinned directory.
            directory = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            stack.callback(os.close, directory)
        entries = stack.enter_context(os.scandir(directory))
        for item in entries:
            if item.name not in remaining:
                raise _Invalid("names_mismatch")
            remaining.remove(item.name)
    if remaining:
        raise _Invalid("names_mismatch")


def inspect_delivery(task_id, manifest, status, artifacts):
    """Return byte-level observations. Identity, freshness and acceptance remain external."""
    try:
        identities = set()
        candidate = _document(manifest, identities)
        observed = _document(status, identities)
        if isinstance(observed, dict) and {"artifacts", "manifest_id"} <= observed.keys():
            raise _Invalid("status_is_manifest")
        seal = verify_forge_delivery_seal(candidate, observed, task_id)
        if not seal:
            raise _Invalid("invalid_seal")
        names = [entry["name"] for entry in seal["artifacts"]]
        files = []
        with ExitStack() as stack:
            directory = _directory(_path(artifacts), stack)
            _check_names(directory, names)
            for entry in seal["artifacts"]:
                data = _read(directory, entry["name"], 256 * 1024, identities)
                files.append({"name": entry["name"], "bytes": len(data),
                              "size_match": len(data) == entry["size"],
                              "hash_match": hashlib.sha256(data).hexdigest() == entry["sha256"]})
            _check_names(directory, names)
        matched = all(item["size_match"] and item["hash_match"] for item in files)
        return {"verified": matched, "reason": "matched" if matched else "file_mismatch", "files": files}
    except _Invalid as exc:
        return {"verified": False, "reason": str(exc), "files": []}
    except (OSError, TypeError, ValueError, OverflowError):
        return {"verified": False, "reason": "read_error", "files": []}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--status", required=True)
    parser.add_argument("--artifacts", required=True)
    result = inspect_delivery(**vars(parser.parse_args()))
    print(json.dumps(result, separators=(",", ":")))
    return 0 if result["verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
