"""WeFlow-Harness v5.15.0 — Unified 5-Architecture Super-Agent Reference Engine.

Synthesizes:
1. DeepSeek Harness / Super-agent: Source -> Trigger -> Thread -> Eval -> Ticket -> Channel
2. Tencent LoopForge: WatermarkBrake + 5-ring SOP + 0-Token objective gate
3. Alibaba AI Agent Handbook: 3-Gate Constrain -> Verify -> Correct
4. Toonflow: DeliverableLedger classifying assets into code, video, image, and grass
5. Grass Coordination Window: Group Chat History card comprehension + @mention formatting
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


def format_mention_prefix(text: str, at: list[str] | None = None) -> str:
    """Prepend WeChat @Name\\u2005 mention prefix without duplicating existing prefixes."""
    body = str(text or "")
    if not at:
        return body
    targets: list[str] = []
    seen: set[str] = set()
    for raw in at:
        name = str(raw or "").strip().lstrip("@").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        if body.startswith(f"@{name}") or f"@{name}\u2005" in body[:48] or f"@{name} " in body[:48]:
            continue
        targets.append(f"@{name}\u2005")
    if not targets:
        return body
    prefix = "".join(targets)
    return prefix + body if body else prefix.rstrip()


def parse_forwarded_chat_history(name: str, cls: str = "") -> dict[str, Any] | None:
    """Detect and normalize WeChat UIA forwarded chat history cards (Group Chat History / 聊天记录)."""
    raw_name = (name or "").strip()
    cls_low = (cls or "").lower()
    is_fwd_cls = any(tok in cls_low for tok in ("chatrecord", "mergemessage", "merge_msg", "forward"))
    is_fwd_txt = (
        "Group Chat History" in raw_name
        or raw_name.startswith(("[聊天记录]", "聊天记录\n", "合并转发的聊天记录", "[Group Chat History]"))
        or ("聊天记录" in raw_name and ("\n" in raw_name or "Chat History" in raw_name))
    )
    if not (is_fwd_cls or is_fwd_txt):
        return None
    lines = [ln.strip() for ln in raw_name.splitlines() if ln.strip()]
    cleaned: list[str] = []
    for idx, ln in enumerate(lines):
        low = ln.lower()
        if idx == 0 and low in ("group chat history", "[group chat history]", "聊天记录", "[聊天记录]", "合并转发的聊天记录"):
            continue
        if idx == len(lines) - 1 and low in ("chat history", "聊天记录", "[聊天记录]"):
            continue
        cleaned.append(ln)
    body = "\n".join(cleaned) if cleaned else raw_name
    return {
        "msg_type": "forwarded_chat_history",
        "text": f"[转发聊天记录]\n{body}" if body else "[转发聊天记录]",
        "forwarded": True,
    }


@dataclass(slots=True)
class OpportunityCandidate:
    opp_id: str
    source: str
    project_id: str
    deliverable_type: str  # code | video | image | grass
    priority: int
    title: str
    action_hint: str
    gates: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class DeliverableItem:
    item_id: str
    category: str  # code | video | image | grass
    title: str
    project_id: str
    status: str
    summary: str = ""
    thumbnail_url: str = ""


class AlibabaThreeGateEvaluator:
    """Alibaba Handbook 3-Gate (Constrain -> Verify -> Correct) contract builder."""

    @staticmethod
    def evaluate(opp: OpportunityCandidate) -> dict[str, Any]:
        constrain = [
            f"Scope bounded to project `{opp.project_id}` ({opp.deliverable_type})",
            "Zero-secret credential isolation",
            "Non-destructive mutation gate",
        ]
        if opp.deliverable_type == "video":
            verify = "Verify video output non-empty bytes and duration metadata"
            correct = "Fallback to storyboard frame strip and notify @owner"
        elif opp.deliverable_type == "image":
            verify = "Verify resolution & Vision VLM QC without overwriting real photos"
            correct = "Re-render poster template while keeping pixel lock"
        elif opp.deliverable_type == "grass":
            verify = "Verify @mention formatting & outbound delivery receipt"
            correct = "Queue draft in notifier store for retry"
        else:
            verify = "Run 0-Token unit test & build gate (exit code 0)"
            correct = "Inspect failure log once; escalate blocker via @owner"
        return {"constrain": constrain, "verify": verify, "correct": correct}


class LoopForgeWatermarkBrake:
    """LoopForge queue-depth WatermarkBrake preventing unbounded autonomous queueing."""

    def __init__(self, max_active_watermark: int = 8) -> None:
        self.max_active_watermark = max(1, int(max_active_watermark))

    def inspect(self, active_tasks: int) -> dict[str, Any]:
        active = max(0, int(active_tasks))
        engaged = active >= self.max_active_watermark
        return {
            "engaged": engaged,
            "active_tasks": active,
            "max_active_watermark": self.max_active_watermark,
            "reason": f"queue {active}/{self.max_active_watermark} at watermark" if engaged else "below_watermark",
        }


class ToonflowDeliverableLedger:
    """Groups real deliverables into Code, Video, Image, and Grass buckets."""

    VALID_TYPES = ("code", "video", "image", "grass")

    @classmethod
    def classify(cls, items: list[DeliverableItem]) -> dict[str, Any]:
        by_type: dict[str, list[dict[str, Any]]] = {k: [] for k in cls.VALID_TYPES}
        for it in items:
            cat = it.category if it.category in cls.VALID_TYPES else "code"
            by_type[cat].append(asdict(it))
        counts = {k: len(v) for k, v in by_type.items()}
        return {"counts": counts, "total": sum(counts.values()), "by_type": by_type}


class UnifiedSuperHarness:
    """Coordinates 5-architecture autonomous opportunity hunting & @owner reporting."""

    PIPELINE_STAGES = ("Source", "Trigger", "Thread", "Eval(Gate)", "Ticket", "Channel")

    def __init__(self, *, max_active_watermark: int = 8, owner_name: str = "雨影") -> None:
        self.brake = LoopForgeWatermarkBrake(max_active_watermark=max_active_watermark)
        self.owner_name = owner_name.strip().lstrip("@") or "雨影"

    def hunt(
        self,
        candidates: list[OpportunityCandidate],
        *,
        active_tasks: int = 0,
        limit: int = 8,
    ) -> dict[str, Any]:
        brake_info = self.brake.inspect(active_tasks)
        ranked: list[dict[str, Any]] = []
        for cand in sorted(candidates, key=lambda c: c.priority, reverse=True)[:limit]:
            cand.gates = AlibabaThreeGateEvaluator.evaluate(cand)
            ranked.append(asdict(cand))
        return {
            "pipeline": list(self.PIPELINE_STAGES),
            "brake": brake_info,
            "discovered_count": len(ranked),
            "opportunities": ranked,
            "auto_dispatch_allowed": (not brake_info["engaged"]) and len(ranked) > 0,
        }

    def format_owner_report(self, title: str, summary: str, *, extra_mentions: list[str] | None = None) -> str:
        mentions = [self.owner_name]
        for m in extra_mentions or []:
            if m and m not in mentions:
                mentions.append(m)
        body = f"【{title.strip()}】\n{summary.strip()}" if title.strip() else summary.strip()
        return format_mention_prefix(body, mentions)
