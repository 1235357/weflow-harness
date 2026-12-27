from dataclasses import replace
import pytest

from weflow.wechat.desktop_checks import Bubble, modal_guard, quote_preflight, preview_stable
from weflow.wechat.ingress import Message
from weflow.wechat.reply_policy import Editor, QuotePlan

MAIN = "0x00000a 0 10 20 960 640 host WeChat"
POPUP = "0x00000b 0 20 40 330 230 WeChat"
PROPS = "_NET_WM_STATE(ATOM) = _NET_WM_STATE_MODAL\nWM_TRANSIENT_FOR(WINDOW): window id # 0xa"
EDITOR = Editor("demo", "blue", "main", ready=True, menu_open=False, owner_active=False, draft_present=False)
MSG = Message("demo", "blue", "m1", "member", "Find the last cut.", "editor")
PLAN = QuotePlan("quote", "verified_target", EDITOR, MSG)
ROW = Bubble(MSG, 40, 65)


def test_modal_seven_and_eight_columns():
    for extra in ("", "host "):
        listing = MAIN + "\n" + POPUP.replace("WeChat", extra + "WeChat")
        assert modal_guard("0xa", listing, {11: PROPS}) == "blocked"
        assert modal_guard("0xa", listing, {}) == "unknown"
        assert modal_guard("0xa", listing, {11: PROPS+"b"}) == "clear"
    assert modal_guard("0xa", MAIN, {}) == "clear"
    assert modal_guard("0xa", "", {}) == "unknown"


@pytest.mark.parametrize("rows", [[], [ROW, ROW], [replace(ROW, top=54)],
                                  [replace(ROW, message=replace(MSG, text="Other cut."))]])
def test_new_layout_cannot_reuse_a_stale_position(rows):
    assert quote_preflight(PLAN, EDITOR, rows, visible_top=0, visible_bottom=70, modal="clear") == "hold"


def test_two_reads_and_exactly_twelve_visible_pixels():
    for modal in ["unknown", "blocked", "clear"]:
        decision = quote_preflight(PLAN, EDITOR, [ROW], visible_top=53, visible_bottom=80, modal=modal)
        assert decision == ("check_preview" if modal == "clear" else "hold")
    selected = replace(EDITOR, preview_id="m1")
    assert preview_stable(PLAN, selected, selected)
    for change in (dict(room_id="red"), dict(preview_id="m2"), dict(owner_active=True)):
        assert not preview_stable(PLAN, selected, replace(selected, **change))
