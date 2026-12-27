"""An inert file fixture lets us test the distinction without managing a service."""

import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess

import pytest


@pytest.fixture
def demo(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("This replay must not start processes or use the network")

    for obj, name in ((subprocess, "Popen"), (os, "system"), (socket, "socket"), (socket, "getaddrinfo")):
        monkeypatch.setattr(obj, name, forbidden)
    path = Path(__file__).resolve().parents[1] / "examples" / "restart_check.py"
    spec = importlib.util.spec_from_file_location("restart_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_status_does_not_predict_presence_of_the_launcher(demo):
    present = {"reported_state": "running", "configured_file": "present"}
    missing = {"reported_state": "running", "configured_file": "missing"}
    assert demo.replay() == {
        "before": present, "moved": missing, "restored": present, "restart_attempted": False,
    }


def test_uses_exact_configured_name_independently_of_status(demo, tmp_path):
    config = tmp_path / "sample.json"
    (tmp_path / "sample-other.sh").write_text("# Inert fixture", encoding="utf-8")
    config.write_text(json.dumps({"launcher": "sample-paper.sh"}), encoding="utf-8")
    assert demo.inspect_sample(tmp_path, "running")["configured_file"] == "missing"
    config.write_text(json.dumps({"launcher": "sample-other.sh"}), encoding="utf-8")
    assert demo.inspect_sample(tmp_path, "stopped") == {
        "reported_state": "stopped", "configured_file": "present",
    }


@pytest.mark.parametrize("name", ["../sample-paper.sh", "/sample-paper.sh", "sample-paper.sh --run"])
def test_only_accepts_sample_filenames(demo, tmp_path, name):
    (tmp_path / "sample.json").write_text(json.dumps({"launcher": name}), encoding="utf-8")
    with pytest.raises(ValueError, match="filename"):
        demo.inspect_sample(tmp_path, "running")
