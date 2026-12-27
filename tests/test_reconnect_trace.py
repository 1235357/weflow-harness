from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
import time
from urllib.error import HTTPError

import pytest

from deploy import host
from weflow.orchestration.reconnect_trace import sample_reconnect, sample_request
from weflow.orchestration.team_service import TeamService
from weflow.wechat.conversation import _compact_clause_no_ellipsis, is_peer_closing_pleasantry
from weflow.wechat.linux_snapshot import snapshot_guard


def test_scenes_are_real_observations_from_independent_databases():
    trace = sample_reconnect()
    assert trace == sample_reconnect()
    expected = {"titles": ["M4", "M6"], "date": ["M4", "M5"],
                "wrong_room": ["M4", "M5", "M6"], "external": []}
    assert trace["scenes"].keys() == expected.keys()
    for key, scene in trace["scenes"].items():
        keep = expected[key]
        assert [r["message_id"] for r in scene["decisions"] if r["reason"] == "included"] == keep
        assert scene["replayed"] and scene["case_id"] == scene["after_id"]
        assert scene["count"] == bool(keep)
        assert scene["anchor"] == (keep[-1] if keep else None)
        assert scene["state"] == ("pending_approval" if keep else "quiet")
        brief = "\n\n".join(m["text"] for m in trace["messages"] if m["message_id"] in keep)
        assert (scene["brief"] or "") == brief


def test_http_never_leaks_operator_data_into_replay(tmp_path):
    root = tmp_path/"state"
    host.init(root)
    secret = "private-draft-not-in-replay"
    payload = sample_request(int(time.time()))
    payload["messages"][3]["text"] = secret
    with host.server(root, 0) as server, ThreadPoolExecutor(max_workers=1) as pool:
        port = server.server_address[1]
        work = pool.submit(server.serve_forever)
        try:
            with pytest.raises(HTTPError) as exc:
                host.call(root, port, "/v1/team", payload, authenticated=False)
            assert exc.value.code == 401
            data = host.call(root, port, "/v1/team", payload)
            assert data["state"] == "pending_approval" and secret in data["case"]["text"]
            assert host.call(root, port, "/v1/team", payload) == dict(data, replayed=True)
            for route, link in [("/reconnect", "/team"), ("/team", "/reconnect")]:
                client = HTTPConnection("127.0.0.1", port, timeout=5)
                client.request("GET", route)
                response = client.getresponse()
                page = response.read().decode()
                assert response.status == 200 and "script-src 'nonce-" in response.headers["Content-Security-Policy"]
                assert f'href="{link}"' in page
                assert not any(s in page for s in (secret, host.read_token(root), "__TRACE__", "__NONCE__"))
                if route == "/reconnect":
                    result = json.loads(page.split("const trace = ", 1)[1].split(";\n", 1)[0])
                    assert result == sample_reconnect()
                client.close()
        finally:
            server.shutdown()
            work.result(timeout=5)


def test_rule_keeps_questions_and_filters_conversation_closings():
    assert is_peer_closing_pleasantry("谢谢！辛苦了")
    assert not is_peer_closing_pleasantry("谢谢，能否解释队列？")
    assert not is_peer_closing_pleasantry("哈"*250 + "x")
    assert _compact_clause_no_ellipsis("上次审核过的版本是第二版。第三版在等审核。", 14) == "上次审核过的版本是第二版。"


def test_secondary_check_changes_if_a_send_arrives_while_composing(tmp_path):
    app = TeamService(tmp_path)
    args = ("demo", "internal", "The team reviewed version two.")
    assert app.ingress.check_draft(*args, "Please review") == "review"
    assert app.ingress.check_draft(*args, "这是网关回显，不再补发") == "hold_meta_reply"
    app.ingress.record_outbound(*args[:2], "r", args[2], "sent")
    assert app.ingress.check_draft(*args, "Please review") == "outbound_echo_candidate"


def test_recorded_linux_snapshot_excludes_other_windows_and_ambiguous_previews():
    def node(role, name, y, **kw):
        return dict(dict(role=role, name=name, x=410, y=y, w=300, h=21, depth=1), **kw)
    header = node("label", "Cut review (3)", 62)
    overlay = node("list item", "Top Hits\nCut review", 124)
    remove = node("push button", "Remove quote", 760)
    preview = node("label", "Alex: Please confirm the title cards.", 762, depth=2)
    def check(*nodes):
        return snapshot_guard(list(nodes), "Cut review", frame_x=50, frame_y=20,
                              input_y=495, input_h=270, send_y=844, expected_snippet="Please confirm the title")
    assert check(header, remove, preview) == "check_target_id"
    assert check(header, overlay, remove, preview) == "search_overlay"
    assert check(header, dict(overlay, top_frame="Other"), remove, preview) == "check_target_id"
    assert check(dict(header, name="Cut review2"), remove, preview) == "wrong_room"
    assert check(dict(header, visible=False), remove, preview) == "missing_header"
    assert check(header, remove, preview, remove) == "ambiguous_preview"
    for text in ("...", "Please confirm the date", "draft"):
        assert check(header, remove, dict(preview, name=text)) == "unverified_preview"
