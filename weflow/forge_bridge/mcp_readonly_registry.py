"""Standard MCP readOnlyHint annotation registry (stdlib-only, fail-closed)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Literal


@dataclass(frozen=True)
class MCPToolAnnotations:
    """Typed MCP 2024-11-05 / 2025-03-26 tool behavior annotations."""

    read_only_hint: bool
    destructive_hint: bool | None = None
    idempotent_hint: bool | None = None

    def to_mcp_dict(self) -> dict[str, bool]:
        if self.read_only_hint:
            return {
                "readOnlyHint": True,
                "destructiveHint": False if self.destructive_hint is None else bool(self.destructive_hint),
                "idempotentHint": True if self.idempotent_hint is None else bool(self.idempotent_hint),
            }
        out: dict[str, bool] = {"readOnlyHint": False}
        if self.destructive_hint is not None:
            out["destructiveHint"] = bool(self.destructive_hint)
        if self.idempotent_hint is not None:
            out["idempotentHint"] = bool(self.idempotent_hint)
        return out


class MCPReadOnlyAnnotationRegistry:
    """Audited allowlist that annotates MCP tools/list schemas without mutating inputs.

    Any tool not explicitly present in `read_only_tools` fails closed to
    `{"readOnlyHint": False}` and classifies as `"write"`.
    """

    def __init__(self, read_only_tools: Iterable[str]) -> None:
        self._read_only: frozenset[str] = frozenset(
            str(name).strip() for name in read_only_tools if str(name).strip()
        )

    @property
    def read_only_tools(self) -> frozenset[str]:
        return self._read_only

    def is_read_only(self, tool_name: str) -> bool:
        return (tool_name or "").strip() in self._read_only

    def annotations_for(self, tool_name: str) -> dict[str, bool]:
        return MCPToolAnnotations(read_only_hint=self.is_read_only(tool_name)).to_mcp_dict()

    def annotate_schema(self, tool_name: str, schema: dict[str, Any]) -> dict[str, Any]:
        """Return a shallow copy of `schema` with `annotations` attached."""
        copied = dict(schema)
        copied["annotations"] = self.annotations_for(tool_name)
        return copied

    @staticmethod
    def classify_access(tool_schema: dict[str, Any]) -> Literal["read", "write"]:
        ann = (tool_schema or {}).get("annotations") or {}
        if isinstance(ann, dict) and ann.get("readOnlyHint") is True:
            return "read"
        return "write"
