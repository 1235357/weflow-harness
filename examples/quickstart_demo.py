#!/usr/bin/env python3
"""WeFlow-Harness v5.0.0 — 30-Second Runnable Quickstart Demo.

Run from repository root:
    python examples/quickstart_demo.py
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from weflow import (
    HybridRAGStore,
    MultimodalStudio,
    SocialDistributionHub,
    WeFlowMCPServer,
    validate_hard_guardrails,
)


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="weflow_v5_demo_") as tmp:
        root = Path(tmp)
        rag = HybridRAGStore(db_path=root / "rag.db")
        rag.ingest_text(
            project_id="hongmeiren",
            domain="public_client",
            title="象山红美人精品礼盒",
            content="艾岚岛红美人柑橘皮薄无核、汁水丰盈，采用顺丰原产地冷链直发，签收24小时内坏果包赔。",
            provenance="user_fact",
        )
        rag.ingest_text(
            project_id="hongmeiren",
            domain="private_company",
            title="经销商批发底价",
            content="大宗渠道内部结算底价 ¥88/箱，仅供商务组参考。",
            provenance="verified_system",
        )

        print("1) [RBAC Client RAG Query]:")
        print(json.dumps(rag.grounded_answer("红美人柑橘发货与售后怎么保障？", caller_role="client"), ensure_ascii=False, indent=2))

        print("\n2) [0-Token Out-of-Domain Hard Abstention]:")
        print(json.dumps(rag.grounded_answer("量子计算机超导比特退相干时间是多少？", caller_role="client"), ensure_ascii=False, indent=2))

        print("\n3) [Multimodal Studio + Governed Social Draft Staging]:")
        studio = MultimodalStudio(output_root=root / "studio", rag_store=rag)
        dist = SocialDistributionHub(db_path=root / "dist.db")
        camp = studio.run_campaign(project_id="hongmeiren", brief="象山红美人精品柑橘礼盒冷链直发", platforms=["xiaohongshu", "wechat_oa"])
        for plat, copy_item in camp["copy"].items():
            st = dist.stage_draft(
                project_id="hongmeiren",
                campaign_id=camp["campaign_id"],
                platform=plat,
                draft={**copy_item, "image_paths": [s["path"] for s in camp["cards"][plat]["slides"]]},
            )
            print(f"  Staged {plat} -> pub_id={st['pub_id']} status={st['status']}")

        print("\n4) [WeFlow MCP Server Tools Registered]:")
        mcp = WeFlowMCPServer(rag=rag, studio=studio, dist=dist)
        tools = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
        print(" ", [t["name"] for t in tools])


if __name__ == "__main__":
    main()
