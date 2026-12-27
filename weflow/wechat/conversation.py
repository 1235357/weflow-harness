"""Small, offline conversation rules. Match the operator's configured assistant elsewhere."""
from __future__ import annotations

import re


_PEER_CLOSING_PLEASANTRY_RE = re.compile(
    r"^(?:@[^\s@\u2005]{1,16}[\s\u2005]*)*"
    r"(?:(?:谢谢|多谢|感谢|辛苦了?|收到|明白|了解|学到了|受教了|先这样|先忙|不打扰|晚安|早点休息|合作愉快|下次再聊|回头再聊|好的|行|没问题|非常清晰|思路很清晰|说得对|很棒|赞|不错|哈哈+(?!哈))"
    r"(?:assistant|兄弟|老师|同学)?[\s，,。！!～~、]*)+$",
    re.IGNORECASE,
)


_PEER_TECH_SIGNAL_RE = re.compile(
    r"(?:memory|记忆|冲突|仲裁|摘要|压缩|lossless|rsi|教训|沉淀|quote|引用|"
    r"video_health|video_voice_health|video[-_\s]?mcp|mcp|工具|网关|回显|echo|"
    r"rag|评测|架构|多智能体|agent|并发|队列|重试|超时|脱敏|隔离|风格|语气|prompt|上下文)",
    re.IGNORECASE,
)


def is_peer_closing_pleasantry(current_turn: str) -> bool:
    """True for pure gratitude/wrap-up turns with no question or new technical substance."""
    clean = (current_turn or "").strip()
    if not clean:
        return False
    if any(tok in clean for tok in ("?", "？", "怎么", "如何", "为什么", "吗", "是否", "能不能", "能否")):
        return False
    if _PEER_TECH_SIGNAL_RE.search(clean):
        return False
    return bool(_PEER_CLOSING_PLEASANTRY_RE.match(clean))


_ECHO_APOLOGY_META_RE = re.compile(
    r"(?:(?:这条|这句|刚才那条).{0,8}(?:还是|又是|是).{0,8}网关.{0,12}(?:回显|原样回读|重复回传)"
    r"|把我上一句原样回显"
    r"|这是.{0,6}(?:自身|网关)?回显.{0,12}(?:不|没)再(?:补发|回复)"
    r"|上一句原样回显.{0,12}不是新消息"
    r"|not\s+a\s+new\s+message.{0,24}gateway\s+echo)",
    re.IGNORECASE | re.DOTALL,
)


def is_echo_apology_meta_text(text: str) -> bool:
    """True for self-referential 'this is a gateway echo, I won't re-send' meta-apologies."""
    return bool(_ECHO_APOLOGY_META_RE.search(str(text or "")))


def _compact_clause_no_ellipsis(text: str, limit: int) -> str:
    """Trim text cleanly at a sentence/clause boundary without appending ellipsis markers."""
    s = str(text or "").strip()
    cap = max(12, int(limit or 120))
    if len(s) <= cap:
        return s
    head = s[:cap]
    for seps in ("。！？；", "；;", "，,、 "):
        idx = max((head.rfind(ch) for ch in seps), default=-1)
        if idx >= max(10, int(cap * 0.45)):
            clipped = head[:idx].rstrip("；;，,、 ")
            if clipped:
                return clipped + ("。" if seps[0] == "。" and not clipped.endswith(("。", "！", "？")) else "")
    return head.rstrip("；;，,、:：-.… ")
