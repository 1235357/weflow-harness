"""Exercise a real local directory without contacting any service."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

import pytest

from weflow.forge_bridge.inspect_delivery import inspect_delivery
from weflow.orchestration.team_service import seal_sample


SCRIPT = Path(__file__).resolve().parents[1] / "weflow" / "forge_bridge" / "inspect_delivery.py"


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        raise AssertionError("Inspection requires no network")

    monkeypatch.setattr(socket, "getaddrinfo", offline)
    monkeypatch.setattr(socket.socket, "connect", offline)
    manifest, status = seal_sample()
    files = tmp_path / "artifacts"
    files.mkdir()
    (files / "cut.txt").write_bytes(b"Demo cut v2")
    for name, data in (("manifest", manifest), ("status", status)):
        (tmp_path / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    return dict(task_id="edit", manifest=tmp_path / "manifest.json", status=tmp_path / "status.json",
                artifacts=files)


def reseal(inputs, entries):
    # Fabricate a self-consistent fixture to reach the filename checks.
    manifest, _ = seal_sample()
    del manifest["manifest_id"]
    manifest["artifacts"] = entries
    data = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    manifest["manifest_id"] = hashlib.sha256(data).hexdigest()
    inputs["manifest"].write_text(json.dumps(manifest), encoding="utf-8")


def run_cli(inputs, cwd):
    cmd = [sys.executable, "-I", "-B", "-S", str(SCRIPT)]
    for name, value in inputs.items():
        cmd.extend(["--" + name.replace("_", "-"), str(value)])
    result = subprocess.run(cmd, capture_output=True, cwd=cwd, timeout=20)
    assert result.stderr == b""
    return result.returncode, json.loads(result.stdout)


def test_cli_reads_only_and_distinguishes_same_length_bytes(inputs, tmp_path):
    def snapshot():
        return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()}

    before = snapshot()
    ok = {"verified": True, "reason": "matched", "files": [
        {"name": "cut.txt", "bytes": 11, "size_match": True, "hash_match": True}]}
    assert run_cli(inputs, tmp_path) == (0, ok)
    assert snapshot() == before
    (inputs["artifacts"] / "cut.txt").write_bytes(b"Demo cut v3")
    code, result = run_cli(inputs, tmp_path)
    assert code == 1 and result["verified"] is False and result["reason"] == "file_mismatch"
    assert result["files"] == [dict(ok["files"][0], hash_match=False)]
    assert "Demo" not in str(result) and str(tmp_path) not in str(result)


def test_artifacts_are_checked_individually(inputs):
    first = seal_sample()[0]["artifacts"][0]
    second = dict(first, name="other.txt")
    reseal(inputs, [first, second])
    (inputs["artifacts"] / "other.txt").write_bytes(b"short")
    result = inspect_delivery(**inputs)
    assert not result["verified"]
    assert result["files"][0]["hash_match"]
    assert result["files"][1] == {"name": "other.txt", "bytes": 5, "size_match": False, "hash_match": False}


def test_wrong_task_attempt_or_altered_manifest_stops_before_artifact_read(inputs):
    inputs["artifacts"] = inputs["artifacts"] / "does-not-exist"
    assert inspect_delivery(**dict(inputs, task_id="wrong"))["reason"] == "invalid_seal"
    manifest, status = seal_sample()
    inputs["status"].write_text(json.dumps(dict(status, attempt_number=1)))
    assert inspect_delivery(**inputs)["reason"] == "invalid_seal"
    inputs["status"].write_text(json.dumps(status))
    manifest["artifacts"][0]["size"] += 1
    inputs["manifest"].write_text(json.dumps(manifest))
    assert inspect_delivery(**inputs)["reason"] == "invalid_seal"


def test_status_needs_a_separate_observation(inputs):
    assert not inspect_delivery(**dict(inputs, status=inputs["manifest"]))["verified"]
    inputs["status"].write_bytes(inputs["manifest"].read_bytes())
    assert inspect_delivery(**inputs)["reason"] == "status_is_manifest"


@pytest.mark.parametrize("raw", [b'{"state":"x","state":"y"}', b'{"count":NaN}', b"\xff", b"[[]"])
def test_broken_or_ambiguous_json(inputs, raw):
    inputs["status"].write_bytes(raw)
    assert inspect_delivery(**inputs)["reason"] == "invalid_json"


@pytest.mark.parametrize("name", ["../outside.txt", r"..\outside.txt", "/root.txt", "C:secret", "./cut.txt"])
def test_sealed_traversal_names_are_rejected(inputs, name):
    reseal(inputs, [dict(seal_sample()[0]["artifacts"][0], name=name)])
    assert inspect_delivery(**inputs)["reason"] == "invalid_seal"


def test_missing_extra_and_wrong_case_names(inputs):
    files = inputs["artifacts"]
    sample = files / "cut.txt"
    extra = files / "unexpected-private-name"
    extra.write_bytes(b"private")
    assert inspect_delivery(**inputs) == {"verified": False, "reason": "names_mismatch", "files": []}
    extra.unlink()
    sample.unlink()
    assert inspect_delivery(**inputs)["reason"] == "names_mismatch"
    (files / "CUT.TXT").write_bytes(b"Demo cut v2")
    assert inspect_delivery(**inputs)["reason"] == "names_mismatch"


@pytest.mark.parametrize("path", ["https://invalid.example/files", r"\\invalid\share\files", "../files"])
def test_nonlocal_and_parent_paths_are_rejected(inputs, path):
    assert inspect_delivery(**dict(inputs, artifacts=path))["reason"] == "unsafe_path"


@pytest.mark.parametrize("kind", ["manifest", "status", "artifacts", "file", "ancestor"])
def test_symlinks_are_never_followed(inputs, tmp_path, kind):
    if kind == "file":
        target = inputs["artifacts"] / "cut.txt"
        link = target
        target = target.rename(tmp_path / "outside.txt")
    elif kind == "ancestor":
        target, link = tmp_path / "outer", tmp_path / "linked"
        target.mkdir()
        (target / "artifacts").mkdir()
        (target / "artifacts" / "cut.txt").write_bytes(b"Demo cut v2")
        inputs["artifacts"] = link / "artifacts"
    else:
        target, link = inputs[kind], tmp_path / "linked"
        inputs[kind] = link
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Cannot create test links on this host: {exc}")
    assert not inspect_delivery(**inputs)["verified"]


def test_hardlinks_and_size_limits(inputs, tmp_path):
    file = inputs["artifacts"] / "cut.txt"
    link = tmp_path / "outside.txt"
    os.link(file, link)
    assert inspect_delivery(**inputs)["reason"] == "unsafe_file"
    link.unlink()
    file.write_bytes(b"a" * (256 * 1024 + 1))
    assert inspect_delivery(**inputs)["reason"] == "file_too_large"
    inputs["status"].write_bytes(b" " * (64 * 1024 + 1))
    assert inspect_delivery(**inputs)["reason"] == "file_too_large"
