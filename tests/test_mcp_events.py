"""Exercise UTF-8 framing with the public tools/list handler and local byte streams."""
import io
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from weflow.forge_bridge.mcp_events import MCPResponseError, decode_mcp_response, read_mcp_response
from weflow.forge_bridge.mcp_readonly_registry import MCPReadOnlyAnnotationRegistry
from weflow.mcp_server import WeFlowMCPServer


SCRIPT = Path(__file__).resolve().parents[1] / "weflow" / "forge_bridge" / "mcp_events.py"
LABEL = "查找已复核的短片版本"


def frame(obj):
    return ("data: " + json.dumps(obj, ensure_ascii=False) + "\r\n\r\n").encode()


def response(key=1):
    return {"jsonrpc": "2.0", "id": key, "result": {"description": LABEL}}


class OneByteResponse(io.BytesIO):
    status = 200
    headers = {"Content-Type": "text/event-stream"}

    def read(self, size=-1):
        assert size > 0
        return super().read(1)

    @property
    def text(self):
        raise AssertionError("Never use a guessed text encoding")


def test_public_read_only_catalog_survives_one_byte_http_reads():
    # Use the actual handler without initializing unrelated persistence or tools.
    server = SimpleNamespace(
        readonly_registry=MCPReadOnlyAnnotationRegistry(["cut.lookup"]),
        _tools={"cut.lookup": ({"name": "cut.lookup", "description": LABEL}, None)},
    )
    message = WeFlowMCPServer.handle_jsonrpc(server, {"jsonrpc": "2.0", "method": "tools/list", "id": 1})
    raw = frame(message)
    assert LABEL not in raw.decode("latin-1")
    stream = OneByteResponse(raw)
    result = read_mcp_response(stream, 1)
    tool = result["tools"][0]
    assert tool["description"] == LABEL
    assert server.readonly_registry.classify_access(tool) == "read"
    assert stream.tell() == len(raw) and not stream.closed


def test_every_boundary_including_bom_crlf_and_multiline_data():
    raw = ('\ufeff: keep alive\r\nevent: message\r\nid: transport-only\r\n'
           'data: {"jsonrpc":"2.0","id":"one",\r\n'
           'data: "result":{"title":"短片 🎬\u2028版本"}}\r\n\r\n').encode()
    for i in range(len(raw) + 1):
        assert decode_mcp_response([raw[:i], b"", raw[i:]], "one") == {"title": "短片 🎬\u2028版本"}


def test_progress_other_requests_and_transport_id_cannot_claim_the_result():
    progress = {"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progress": 1}}
    raw = b": ping\n\n" + frame(progress) + frame(response("1")) + frame(response()) + b"data: [DONE]\n\n"
    assert decode_mcp_response(raw, 1) == response()["result"]
    for incomplete in (frame(progress), frame(response("1")), frame(response(True)), frame(response(1.0)),
                       b"id: 1\n" + frame(response(2))):
        with pytest.raises(MCPResponseError, match="Missing"):
            decode_mcp_response(incomplete, 1)


@pytest.mark.parametrize("media", ["application/json; charset=utf-8", "TEXT/EVENT-STREAM; charset=latin1"])
def test_json_and_event_batches_return_only_the_requested_result(media):
    batch = [response("other"), response("x")]
    raw = frame(batch) if "event" in media.lower() else json.dumps(batch, ensure_ascii=False).encode()
    assert decode_mcp_response([raw[:3], raw[3:]], "x", content_type=media) == response()["result"]


@pytest.mark.parametrize("raw,reason", [
    (frame(response()) * 2, "Duplicate"),
    (frame(response())[:-2], "Incomplete"),
    (frame(response()) + b"data: \xe5\xae", "Invalid UTF-8"),
    (b"data: \xff\n\n", "Invalid UTF-8"),
    (b'data: {"jsonrpc":"2.0","id":1,"id":1,"result":{}}\n\n', "Invalid JSON"),
    (b'data: {"jsonrpc":"2.0","id":1,"result":{"x":NaN}}\n\n', "Invalid JSON"),
    (b'data: {"jsonrpc":"2.0","id":1,"result":{"x":"\\ud800"}}\n\n', "Invalid JSON"),
    (b'data: {"id":1}\n\n', "Invalid JSON-RPC"),
    (frame(dict(response(), result=None)), "request failed"),
    (frame({"jsonrpc": "2.0", "id": 1, "error": {"message": "private detail"}}), "request failed"),
])
def test_ambiguous_incomplete_and_invalid_responses_fail_closed(raw, reason):
    with pytest.raises(MCPResponseError, match=reason) as caught:
        decode_mcp_response([raw[i:i + 1] for i in range(len(raw))], 1)
    assert "private detail" not in str(caught.value)


def test_http_errors_types_and_bounds():
    stream = OneByteResponse(frame(response()))
    stream.status = 503
    with pytest.raises(MCPResponseError, match="HTTP"):
        read_mcp_response(stream, 1)
    assert stream.tell() == 0
    with pytest.raises(MCPResponseError, match="content type"):
        decode_mcp_response(b"<html>", 1, content_type="text/html")
    with pytest.raises(MCPResponseError, match="raw bytes"):
        decode_mcp_response([frame(response()).decode("latin-1")], 1)
    with pytest.raises(MCPResponseError, match="request ID"):
        decode_mcp_response(frame(response()), True)
    raw = frame(response())
    assert decode_mcp_response(raw, 1, max_bytes=len(raw)) == response()["result"]
    with pytest.raises(MCPResponseError, match="limit"):
        decode_mcp_response([raw, b" "], 1, max_bytes=len(raw))


def test_stdin_cli_has_no_site_package_or_checkout_dependency(tmp_path):
    cmd = [sys.executable, "-I", "-B", "-S", str(SCRIPT), "--request-id", "1"]
    good = subprocess.run(cmd, input=frame(response()), capture_output=True, cwd=tmp_path, timeout=10)
    assert good.returncode == 0 and good.stderr == b""
    assert json.loads(good.stdout) == {"description": LABEL}
    bad = subprocess.run(cmd, input=frame(response("1")), capture_output=True, cwd=tmp_path, timeout=10)
    assert bad.returncode == 1 and bad.stdout == b""
    assert bad.stderr.strip() == b"Missing response for request ID"
