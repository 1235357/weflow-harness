"""DeepSeek Harness Inline & Spill Chain-of-Recall Cache + Role-Scoped Dynamic Tool Pruner."""
from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Iterable

from ..models import InlineSpillCard


class InlineSpillGraph:
    """Manages bounded Inline previews + disk/store Spill with next-hop Chain-of-Recall links."""

    def __init__(self, *, max_inline_chars: int = 800, spill_dir: Path | None = None):
        self.max_inline_chars = max(120, max_inline_chars)
        self.spill_dir = spill_dir
        self._cards: dict[str, InlineSpillCard] = {}
        self._spills: dict[str, str] = {}

    def put_object(
        self,
        object_type: str,
        object_id: str,
        content: str,
        *,
        next_hop_ids: dict[str, str] | None = None,
    ) -> InlineSpillCard:
        text = str(content or "")
        spilled = len(text) > self.max_inline_chars
        locator = ""
        if spilled:
            spill_id = hashlib.sha256(f"{object_type}:{object_id}:{time.time_ns()}".encode()).hexdigest()[:12]
            self._spills[spill_id] = text
            locator = f"spill://{spill_id}"
            if self.spill_dir is not None:
                self.spill_dir.mkdir(parents=True, exist_ok=True)
                fpath = self.spill_dir / f"{spill_id}_{object_type}.txt"
                fpath.write_text(text, encoding="utf-8")
                locator = str(fpath)
            head = int(self.max_inline_chars * 0.65)
            tail = int(self.max_inline_chars * 0.25)
            preview = f"{text[:head]}\n... [SPILLED {len(text) - head - tail} chars] ...\n{text[-tail:]}"
        else:
            preview = text

        card = InlineSpillCard(
            object_type=object_type,
            object_id=object_id,
            preview=preview,
            total_chars=len(text),
            spilled=spilled,
            next_hop_ids=dict(next_hop_ids or {}),
            spill_locator=locator,
        )
        self._cards[f"{object_type}:{object_id}"] = card
        return card

    def recall_chain(self, object_type: str, object_id: str, max_hops: int = 3) -> list[InlineSpillCard]:
        """Follow next_hop_ids on demand (Chain-of-Recall)."""
        visited: set[str] = set()
        result: list[InlineSpillCard] = []
        queue: list[tuple[str, str, int]] = [(object_type, object_id, 0)]
        while queue:
            otype, oid, depth = queue.pop(0)
            key = f"{otype}:{oid}"
            if key in visited or depth > max_hops:
                continue
            visited.add(key)
            card = self._cards.get(key)
            if card is None:
                continue
            result.append(card)
            for next_type, next_id in card.next_hop_ids.items():
                queue.append((next_type, next_id, depth + 1))
        return result

    def read_spill(self, spill_locator: str) -> str:
        if spill_locator.startswith("spill://"):
            return self._spills.get(spill_locator.replace("spill://", ""), "")
        p = Path(spill_locator)
        return p.read_text(encoding="utf-8") if p.exists() else ""


class RoleToolPruner:
    """Strict-intersection role-scoped tool pruner with fail-closed readOnly filtering."""

    CORE = ("get_current_time", "get_model_info", "project_list", "project_get", "memory_search")
    ROLES: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
        ("coding", ("bug", "代码", "修复", "forge", "opencode", "测试", "diff"), ("forge_", "opencode_", "task_")),
        ("research", ("github", "pr", "issue", "论文", "科研", "知识库"), ("github_", "kb_")),
        ("business", ("crm", "客户", "邮件", "询盘"), ("crm_", "email_")),
        ("media", ("视频", "生图", "comfy", "短剧", "分镜"), ("forge_media_", "video_", "comfy_")),
        ("reporting", ("日报", "周报", "报告", "总结", "汇报", "研发", "各个项目", "最新进展", "运行状态"), ("daily_report", "weekly_report", "forge_org_", "forge_b2b_")),
        ("schedule", ("定时", "提醒", "日程", "分钟后", "小时后", "秒后", "分钟之后", "稍后", "主动汇报", "延迟", "延时"), ("schedule_", "get_current_time")),
    )
    _INVENTORY_KWS: tuple[str, ...] = (
        "有哪些工具",
        "所有工具",
        "全部工具",
        "工具列表",
        "可以调用哪些工具",
        "能调用哪些工具",
        "哪些工具",
        "list tools",
        "available tools",
    )

    @classmethod
    def prune(
        cls,
        query: str,
        allowed_tools: Iterable[str],
        *,
        threshold: int = 20,
        read_only_tools_only: bool = False,
        read_only_tools: Iterable[str] | Any | None = None,
    ) -> list[str]:
        pool = list(allowed_tools)
        if read_only_tools_only:
            if read_only_tools is None:
                return []
            if hasattr(read_only_tools, "is_read_only"):
                pool = [t for t in pool if read_only_tools.is_read_only(t)]
            else:
                ro_set = {str(t) for t in read_only_tools}
                pool = [t for t in pool if t in ro_set]
        if len(pool) <= threshold:
            return pool
        lowered = (query or "").lower()
        if any(k in lowered for k in cls._INVENTORY_KWS):
            return pool
        selected = {t for t in cls.CORE if t in pool}
        for _, kws, prefixes in cls.ROLES:
            if any(k in lowered for k in kws):
                for t in pool:
                    if t.startswith(prefixes):
                        selected.add(t)
        return [t for t in pool if t in selected] or pool[:threshold]


DomainToolPruner = RoleToolPruner
