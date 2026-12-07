"""Toonflow-Inspired Multi-Modal Production Layer for ComfyUI (:8400) & Video MCP (:8010).

Solves the 4 real production gaps analyzed in Toonflow:
1. Asset Layer: immutable character/scene/prop reference anchors + user_fact vs ai_candidate provenance.
2. Canvas Layer: explicit DAG dependency graph (Setting -> Candidate -> Adopted -> Downstream);
   upstream mutation marks ONLY affected downstream nodes stale instead of re-rendering everything.
3. Task-Identity Media Generation: separates budget confirmation, submission, provider status,
   output file, QC verification, and adoption — never treating expensive GPU renders as plain functions.
4. Rule Layering: deterministic constraints enforced here in Python code.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import uuid

from ..models import MediaAsset, MediaTask, MediaTaskState


class MediaBudgetError(RuntimeError):
    """Raised when an unconfirmed or invalid media render is submitted."""


@dataclass
class CanvasNode:
    node_id: str
    kind: str  # setting | asset_ref | render_shot | assembly
    upstream_ids: list[str] = field(default_factory=list)
    adopted_task_id: str = ""
    stale: bool = False
    stale_reason: str = ""


class ToonflowMediaCanvas:
    """Shared Human + Agent DAG Canvas with Asset Anchor Ledger and Task-Identity State Machine."""

    def __init__(self) -> None:
        self.assets: dict[str, MediaAsset] = {}
        self.nodes: dict[str, CanvasNode] = {}
        self.tasks: dict[str, MediaTask] = {}
        self.facts_ledger: list[dict] = []

    def register_asset(self, asset: MediaAsset) -> None:
        """Register an immutable visual anchor; AI candidates cannot silently overwrite user facts."""
        existing = self.assets.get(asset.asset_id)
        if existing and existing.provenance == "user_fact" and asset.provenance != "user_fact":
            raise MediaBudgetError(
                f"AI candidate cannot overwrite user_fact asset {asset.asset_id!r}"
            )
        self.assets[asset.asset_id] = asset
        self.facts_ledger.append({
            "asset_id": asset.asset_id,
            "version": asset.version,
            "provenance": asset.provenance,
            "uri": asset.reference_uri,
        })

    def add_node(self, node: CanvasNode) -> None:
        self.nodes[node.node_id] = node

    def mark_upstream_changed(self, node_id: str, reason: str) -> list[str]:
        """Propagate staleness ONLY along DAG edges from node_id to downstream dependents."""
        affected: list[str] = []
        queue = [node_id]
        visited = {node_id}
        while queue:
            cur = queue.pop(0)
            for nid, node in self.nodes.items():
                if cur in node.upstream_ids and nid not in visited:
                    visited.add(nid)
                    node.stale = True
                    node.stale_reason = f"upstream:{cur}:{reason}"
                    affected.append(nid)
                    queue.append(nid)
        return affected

    def create_draft_task(
        self,
        *,
        node_id: str,
        provider: str,
        prompt: str,
        asset_ids: list[str],
        estimated_cost_units: float,
    ) -> MediaTask:
        if node_id not in self.nodes:
            raise MediaBudgetError(f"Unknown canvas node: {node_id!r}")
        for aid in asset_ids:
            if aid not in self.assets:
                raise MediaBudgetError(f"Missing immutable asset anchor: {aid!r}")
        tid = f"media_{uuid.uuid4().hex[:10]}"
        task = MediaTask(
            task_id=tid,
            node_id=node_id,
            provider=provider,
            prompt=prompt,
            asset_ids=list(asset_ids),
            estimated_cost_units=float(estimated_cost_units),
        )
        self.tasks[tid] = task
        return task

    def confirm_and_submit(self, task_id: str, *, user_confirmed: bool) -> MediaTask:
        task = self.tasks[task_id]
        if not user_confirmed:
            raise MediaBudgetError("Expensive media generation requires explicit user budget confirmation")
        task.user_confirmed = True
        task.state = MediaTaskState.SUBMITTED
        return task

    def mark_generated(self, task_id: str, output_uri: str) -> MediaTask:
        task = self.tasks[task_id]
        if task.state not in (MediaTaskState.SUBMITTED, MediaTaskState.RUNNING):
            raise MediaBudgetError(f"Invalid transition to generated from {task.state.value}")
        task.output_uri = output_uri
        task.state = MediaTaskState.GENERATED_UNVERIFIED
        return task

    def adopt_after_qc(self, task_id: str, *, qc_passed: bool, notes: str = "") -> MediaTask:
        task = self.tasks[task_id]
        if task.state != MediaTaskState.GENERATED_UNVERIFIED:
            raise MediaBudgetError("Only GENERATED_UNVERIFIED outputs can enter QC adoption")
        task.qc_passed = qc_passed
        task.qc_notes = notes
        if qc_passed:
            task.state = MediaTaskState.ADOPTED
            node = self.nodes[task.node_id]
            node.adopted_task_id = task.task_id
            node.stale = False
            node.stale_reason = ""
        else:
            task.state = MediaTaskState.REJECTED
        return task
