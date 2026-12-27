"""Remote integrations need an operator-supplied destination. Never call a real service."""

import io
import ipaddress
import json
import re
import ssl
from pathlib import Path
from unittest.mock import patch

import pytest

from weflow.aigc_bridge import Node15WorkerClient
from weflow.cli import main
from weflow.edge_heartbeat import main as heartbeat_main
from weflow.edge_heartbeat import run_thin_edge_heartbeat
from weflow.edge_offload import ThinEdgeOffloadRouter
from weflow.forge_bridge import AgentContinueFederationBridge
from weflow.multimodal import DualQwenVisionClient


@pytest.fixture(autouse=True)
def no_http():
    with patch("urllib.request.urlopen", side_effect=AssertionError("Unexpected HTTP request")) as request:
        yield
        request.assert_not_called()


def test_portable_runtime_has_no_private_host_literals():
    root = Path(__file__).resolve().parents[1] / "weflow"
    private = [ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
    octets = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
    for path in root.rglob("*.py"):
        if "rsi" in path.parts:
            continue
        for line, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in octets.finditer(text):
                try:
                    host = ipaddress.ip_address(match[0])
                except ValueError:
                    continue
                assert not any(host in net for net in private), f"Private address in {path.name} line {line}"


@pytest.mark.parametrize(("argv", "option"), [
    (["federation-heartbeat", "--watch"], "--forge-url"),
    (["edge-offload"], "--forge-url"),
    (["edge-offload", "--action", "node15-telemetry"], "--worker-url"),
    (["edge-offload", "--action", "github-repo", "--forge-url", "https://forge.example.test"], "--repo"),
    (["edge-offload", "--action", "compile-brief", "--forge-url", "https://forge.example.test"], "--project"),
])
def test_missing_destination_is_a_cli_usage_error(argv, option, capsys):
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2
    assert option in capsys.readouterr().err


def test_heartbeat_requires_registration_url_before_any_probe_or_loop():
    with pytest.raises(SystemExit) as exc:
        heartbeat_main(["--once"])
    assert exc.value.code == 2
    with pytest.raises(ValueError, match="forge_url"):
        run_thin_edge_heartbeat(max_ticks=1, low_power=False, trim_ws=False)
    bridge = AgentContinueFederationBridge()
    for operation in (bridge.probe_and_register, bridge.send_heartbeat, lambda: bridge.run_heartbeat_loop(max_ticks=1)):
        with pytest.raises(ValueError, match="forge_register_url"):
            operation()


def test_edge_status_is_local_until_configured(capsys):
    for options in ([], ["--forge-url", "https://forge.example.test", "--no-remote"]):
        assert main(["edge-status", *options]) == 0
        assert set(json.loads(capsys.readouterr().out)) == {"version", "telemetry"}
    with patch("urllib.request.urlopen", return_value=io.BytesIO(b'{"ok":true}')) as request:
        assert main(["edge-status", "--forge-url", "https://forge.example.test/base"]) == 0
        assert request.call_args.args[0].full_url == "https://forge.example.test/base/api/v1/compute/offload-plan"
        assert json.loads(capsys.readouterr().out)["offload_plan"]["ok"] is True


def test_no_media_worker_is_selected_implicitly():
    with pytest.raises(ValueError, match="node15_base_url"):
        ThinEdgeOffloadRouter().probe_node15_telemetry()
    with pytest.raises(ValueError, match="base_url"):
        Node15WorkerClient().health()


@pytest.mark.parametrize("flag", ["--worker-url", "--node15-url"])
def test_worker_cli_accepts_both_spellings_without_forge(flag):
    with patch("urllib.request.urlopen", return_value=io.BytesIO(b"{}")) as request:
        assert main(["edge-offload", "--action", "node15-telemetry", flag, "https://worker.example.test/"]) == 0
        assert request.call_args.args[0].full_url == "https://worker.example.test/v1/telemetry"


def test_worker_telemetry_does_not_receive_forge_credentials():
    router = ThinEdgeOffloadRouter(node15_base_url="https://worker.example.test", token="fixture")
    with patch("urllib.request.urlopen", return_value=io.BytesIO(b"{}")) as request:
        router.probe_node15_telemetry()
        assert {key.lower() for key in request.call_args.args[0].headers} == {"accept"}


@pytest.mark.parametrize("value", [None, "", "broken", "{}", "[]", "[{}]", '[{"name":"vision","model":"m","url":"file:///tmp/x"}]'])
def test_vision_client_has_no_fallback_destination(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("WEFLOW_VISION_ENDPOINTS_JSON", raising=False)
    else:
        monkeypatch.setenv("WEFLOW_VISION_ENDPOINTS_JSON", value)
    assert DualQwenVisionClient().analyze_media(image_bytes=b"fixture") == {
        "ok": False, "error": "vision_endpoints_not_configured",
    }


def test_explicit_empty_vision_list_disables_environment(monkeypatch):
    endpoint = {"name": "vision", "url": "https://vision.example.test/v1/chat/completions", "model": "m"}
    monkeypatch.setenv("WEFLOW_VISION_ENDPOINTS_JSON", json.dumps([endpoint]))
    client = DualQwenVisionClient()
    assert client.endpoints == [endpoint]
    assert client._ssl_ctx.verify_mode == ssl.CERT_REQUIRED
    assert client._ssl_ctx.check_hostname
    assert DualQwenVisionClient(endpoints=[]).endpoints == []
