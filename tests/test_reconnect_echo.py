"""Synthetic desktop observations. No account, network, or chat transcript."""
import sqlite3
from contextlib import closing

import pytest

from weflow.wechat.echo import EchoIngress
from weflow.wechat.ingress import Message, Room

KEY = ("demo", "blue")
ROOMS = [Room(*KEY, "assistant"), Room("demo", "green", "assistant")]


def reopen(path):
    return EchoIngress(path, ROOMS, clock=lambda: 10000)


@pytest.mark.parametrize("tail", [
    "\nQuote Assistant's message: Which version?",
    "\n引用 小草 的消息：该用哪一版？",
    "\nQuote Grass’s message：Could you check?",
])
def test_human_quote_with_matching_short_ack_is_retained(tmp_path, tail):
    box = reopen(tmp_path / "events.db")
    box.record_outbound(*KEY, "receipt", "收到", "sent")
    box = reopen(box.path)
    assert box.is_recent_outbound_echo(*KEY, "收到")
    assert not box.is_recent_outbound_echo(*KEY, "收到" + tail)
    assert box.is_recent_outbound_echo(*KEY, "收到\n引用 工单员 的消息：什么时候？")
    assert box.ingest(Message(*KEY, "turn", "user", "收到" + tail, "assistant")).decision == "assistant"


def test_truncation_and_invisible_marks(tmp_path):
    box = reopen(tmp_path / "events.db")
    line = "Version two is ready ✨"
    box.record_outbound(*KEY, "reply", line, "sent")
    assert box.is_recent_outbound_echo(*KEY, "Version\u200btwo is ready ✨\ufe0f")
    assert box.is_recent_outbound_echo(*KEY, "Version twO ... More")
    assert not box.is_recent_outbound_echo(*KEY, "Version tw...More")
    assert not box.is_recent_outbound_echo(*KEY, "Version twO")
    assert not box.is_recent_outbound_echo(*KEY, "Version twO...More\nQuote Assistant's message: draft")
    assert not box.is_recent_outbound_echo("demo", "green", line)


def test_partial_multibubble_mention_and_restart(tmp_path):
    first = "A review of the last export. " + "z" * 1800
    second = "Second bubble after a long break. " + "x" * 200
    box = reopen(tmp_path / "inbox.db")
    text = first + "\n\n" + second
    box.record_outbound(*KEY, "multipart", text, "partial", mentions=["Team"])
    box = reopen(box.path)
    assert box.is_recent_outbound_echo(*KEY, second)
    assert box.is_recent_outbound_echo(*KEY, second[:31] + "...More")
    assert box.is_recent_outbound_echo(*KEY, "@Team\u2005" + first[:40] + "…更多")
    assert not box.is_recent_outbound_echo(*KEY, first[:38] + " I counted a different number of frames.")
    assert not box.is_recent_outbound_echo(*KEY, second[:35] + "…更多\nQuote Assistant’s message: same")
    with pytest.raises(ValueError):
        box.record_outbound(*KEY, "multipart", text, "sent", mentions=["Another"])
    box.record_outbound(*KEY, "multipart", text, "sent", mentions=["Team"])
    with closing(sqlite3.connect(box.path)) as db:
        assert "Second bubble" not in "\n".join(db.iterdump())


def test_older_digest_rows_remain_recognizable_without_migration(tmp_path):
    import hashlib
    box = reopen(tmp_path / "v1.db")
    with closing(sqlite3.connect(box.path)) as db, db:
        digest = hashlib.sha256(b"hello").digest()
        db.execute("INSERT INTO ingress_outbound VALUES(?,?,?,?,?,?,?,?)",
                   (*KEY, "v1", digest, 5, digest, "sent", 9900))
    assert reopen(box.path).is_recent_outbound_echo(*KEY, "Hello")
    assert not reopen(box.path).is_recent_outbound_echo(*KEY, "Hello\nQuote Assistant’s message: text")
