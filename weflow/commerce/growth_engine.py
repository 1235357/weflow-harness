"""Spartina Commerce & Growth OS module for WeFlow-Harness v5.5.0.

Implements the 3 Business Units x 9 Commerce Agents distribution matrix,
12-month Xiangshan + Yunnan seasonal fresh-fruit relay calendar,
dual-mode Unit Economics simulator (strictly flagged as scenario simulation),
SQLite WAL Creative Attribution + Creative RSI winner distillation,
verified order settlement ledger (strictly rejecting DEMO/TEST/MOCK/SAMPLE),
and DRAFT_ONLY B2B enterprise group-buy outreach generator.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


BUSINESS_UNITS: list[dict[str, Any]] = [
    {
        "bu_id": "spartina_growth",
        "name": "Spartina Growth · 企业增长服务",
        "scope": "B2B 工业品 / 外贸客户开发 / 询盘转化 / 商务自动化 / 文旅数字体验",
        "revenue_model": "基础服务费 + 成交佣金",
        "active_projects": ["jinhong-crm", "taoyuan-academy", "spartina-forge"],
    },
    {
        "bu_id": "spartina_fresh",
        "name": "Spartina Fresh · 生鲜数字分销",
        "scope": "象山红美人 + 云南四季时令水果产地直发 / 企业福利与年货团购",
        "revenue_model": "运营基础费 + 销售分成 / 产地一件代发（零自有重资产库存）",
        "active_projects": ["hongmeiren"],
    },
    {
        "bu_id": "spartina_commerce",
        "name": "Spartina Commerce · 全球消费品电商",
        "scope": "Spartina Studio 4K 壁纸、3D POD 手机壳、审美驱动型数字与跨境实体商品",
        "revenue_model": "数字订阅/单品直售 + POD 差价/分成",
        "active_projects": ["spartina-studio"],
    },
]

NINE_AGENT_COMMERCE_MATRIX: list[dict[str, Any]] = [
    {
        "agent_id": "supplier_agent",
        "name": "Supplier Agent",
        "role": "寻源与评估优质果园/工厂供应商，核验履约与售后资质",
        "kpi": "合规供应商数 & 履约准时率",
        "backing_service": "Forge /commerce 供应商库 + B2B Control",
    },
    {
        "agent_id": "product_agent",
        "name": "Product Agent",
        "role": "SKU 分级定价、规格整理、礼盒组合与利润边界计算",
        "kpi": "SKU 毛利率 & 价格合规 100%",
        "backing_service": "HongMeiRen V1.5 + Studio Catalog",
    },
    {
        "agent_id": "creative_agent",
        "name": "Creative Agent",
        "role": "前三秒 Hook、对照实验设计（E01-E08）与营销剧本批产",
        "kpi": "3 秒留存率 & Hook 胜率",
        "backing_service": "Story scripts + LoopForge SOP",
    },
    {
        "agent_id": "media_agent",
        "name": "Media Agent",
        "role": "ComfyUI / I2V / 实拍混剪批量渲染与视觉 QA 分级",
        "kpi": "S/A 级成片出片率",
        "backing_service": "Spartina Video MCP (:8010) + :8890 Gallery",
    },
    {
        "agent_id": "distribution_agent",
        "name": "Distribution Agent",
        "role": "抖音 / 微信视频号 / 小红书多平台人工复核发布排期",
        "kpi": "Top-12 准时投放率（0 无人群发）",
        "backing_service": "WeFlow SocialDistributionHub",
    },
    {
        "agent_id": "sales_agent",
        "name": "Sales Agent",
        "role": "B2B 企业工会福利 / 年货团购线索建档与 DRAFT_ONLY 触达话术",
        "kpi": "高客单团购转化率",
        "backing_service": "Commerce Hub + Grass Agent",
    },
    {
        "agent_id": "customer_agent",
        "name": "Customer Agent",
        "role": "微信小程序 / 私域售前答疑与产地直发售后闭环",
        "kpi": "坏果赔付响应时效 & 复购率",
        "backing_service": "Grass 1:1 DM + HongMeiRen 小程序",
    },
    {
        "agent_id": "analytics_agent",
        "name": "Analytics Agent",
        "role": "归因分析 & Creative RSI 从爆款成交率反哺下一轮拍摄参数",
        "kpi": "ROAS & 爆款脚本迭代周期",
        "backing_service": "CreativeAttributionLedger + RSI Engine",
    },
    {
        "agent_id": "settlement_agent",
        "name": "Settlement Agent",
        "role": "严格拒绝 DEMO/MOCK 订单，真实已核验成交记账与果园分账对账",
        "kpi": "账实 100% 一致 · 0→10 首单里程碑",
        "backing_service": "Verified Settlement Ledger",
    },
]

SEASONAL_FRESH_CALENDAR: list[dict[str, Any]] = [
    {"month": 1, "season": "冬季/年货高峰", "region": "浙江象山 & 云南新平", "primary_product": "象山红美人（春节礼盒） / 新平冰糖橙", "supply_status": "contracted_v1 (艾岚岛红美人)", "priority": "P0 黄金年货期"},
    {"month": 2, "season": "冬末/春节尾季", "region": "浙江象山 & 云南红河/安宁", "primary_product": "设施大棚红美人尾季 / 早熟云南蓝莓预热", "supply_status": "contracted_v1 + prospect", "priority": "P0 收尾+春季切换"},
    {"month": 3, "season": "春季错峰", "region": "云南红河/安宁", "primary_product": "云南高原蓝莓", "supply_status": "reference_uncontracted", "priority": "P1 云南首轮拓展目标"},
    {"month": 4, "season": "春末夏初", "region": "云南安宁/玉溪", "primary_product": "云南高原蓝莓 / 早熟芒果预热", "supply_status": "reference_uncontracted", "priority": "P1"},
    {"month": 5, "season": "夏季开篇", "region": "云南元江 & 浙江象山", "primary_product": "云南元江干热河谷芒果 / 象山杨梅预热", "supply_status": "reference_uncontracted", "priority": "P1"},
    {"month": 6, "season": "盛夏果季", "region": "浙江象山 & 云南元江", "primary_product": "象山东魁杨梅 / 元江芒果", "supply_status": "reference_uncontracted", "priority": "P1 艾岚岛扩展候选"},
    {"month": 7, "season": "盛夏", "region": "云南保山/昭通 & 浙江象山", "primary_product": "高山葡萄 / 象山翠冠梨", "supply_status": "reference_uncontracted", "priority": "P2"},
    {"month": 8, "season": "夏末早秋", "region": "云南蒙自/宾川", "primary_product": "云南蒙自早熟软籽石榴 / 阳光玫瑰", "supply_status": "reference_uncontracted", "priority": "P1"},
    {"month": 9, "season": "中秋礼盒季", "region": "云南蒙自 & 云南昭通", "primary_product": "蒙自突尼斯软籽石榴 / 昭通早熟丑苹果", "supply_status": "reference_uncontracted", "priority": "P0 中秋高客单"},
    {"month": 10, "season": "深秋衔接", "region": "云南昭通 & 浙江象山", "primary_product": "昭通糖心丑苹果 / 早熟设施柑橘试采", "supply_status": "reference_uncontracted", "priority": "P1"},
    {"month": 11, "season": "冬果启幕", "region": "浙江象山（艾岚岛）", "primary_product": "象山红美人头茬尝鲜装 / 黄美人候选", "supply_status": "contracted_v1 (艾岚岛红美人)", "priority": "P0 主力开卖期"},
    {"month": 12, "season": "双旦高峰", "region": "浙江象山（艾岚岛）", "primary_product": "象山红美人精品礼盒 & 企业团购福利专案", "supply_status": "contracted_v1 (艾岚岛红美人)", "priority": "P0 最高冲刺期"},
]

FORBIDDEN_DEMO_MARKERS = ("DEMO", "TEST", "MOCK", "SAMPLE")


class UnitEconomicsCalculator:
    """Dual-mode Scenario Simulator (Agency Commission vs Origin Direct Spread)."""

    @staticmethod
    def simulate(
        mode: str = "agency_commission",
        *,
        orders: int = 3000,
        avg_order_value: float = 131.0,
        commission_rate: float = 0.16,
        base_service_fee: float = 8500.0,
        refund_rate: float = 0.07,
        cac_per_order: float = 8.0,
        other_ops_cost: float = 10000.0,
        retail_price: float = 129.0,
        supply_cost: float = 70.0,
        packaging_cost: float = 8.0,
        logistics_cost: float = 14.0,
        after_sales_reserve: float = 5.0,
        daily_boxes: int = 100,
    ) -> dict[str, Any]:
        clean_mode = (mode or "agency_commission").strip().lower()
        disclaimer = (
            "情景模拟（假设供应商承担货品、包装与物流履约；未计税费及公司公共管理费用）"
        )
        if clean_mode == "direct_spread":
            monthly_boxes = max(1, daily_boxes) * 30
            gross_gmv = round(monthly_boxes * retail_price, 2)
            net_gmv = round(gross_gmv * max(0.0, 1.0 - refund_rate), 2)
            unit_cogs = supply_cost + packaging_cost + logistics_cost + after_sales_reserve
            total_cost = round(monthly_boxes * (unit_cogs + cac_per_order) + other_ops_cost, 2)
            total_revenue = net_gmv
            contribution_profit = round(total_revenue - total_cost, 2)
            margin_pct = round((contribution_profit / total_revenue * 100.0) if total_revenue > 0 else 0.0, 2)
            scale_matrix = [
                {
                    "orchards": k,
                    "annual_gmv": round(net_gmv * 12 * k, 2),
                    "spartina_revenue": round(contribution_profit * 12 * k, 2),
                }
                for k in (5, 10, 30, 100, 300)
            ]
            return {
                "is_simulation": True,
                "mode": "direct_spread",
                "disclaimer": disclaimer,
                "gmv": gross_gmv,
                "net_gmv": net_gmv,
                "total_revenue": total_revenue,
                "total_cost": total_cost,
                "contribution_profit": contribution_profit,
                "contribution_margin_pct": margin_pct,
                "unit_gross_margin": round(retail_price - unit_cogs, 2),
                "scale_matrix": scale_matrix,
            }

        gross_gmv = round(max(1, orders) * avg_order_value, 2)
        net_gmv = round(gross_gmv * max(0.0, 1.0 - refund_rate), 2)
        commission_rev = round(net_gmv * commission_rate, 2)
        total_revenue = round(commission_rev + base_service_fee, 2)
        acquisition_cost = round(max(1, orders) * cac_per_order, 2)
        total_cost = round(acquisition_cost + other_ops_cost, 2)
        contribution_profit = round(total_revenue - total_cost, 2)
        margin_pct = round((contribution_profit / total_revenue * 100.0) if total_revenue > 0 else 0.0, 2)
        scale_matrix = [
            {
                "orchards": k,
                "annual_gmv": round(net_gmv * k, 2),
                "spartina_revenue": round(total_revenue * k, 2),
            }
            for k in (5, 10, 30, 100, 300)
        ]
        return {
            "is_simulation": True,
            "mode": "agency_commission",
            "disclaimer": disclaimer,
            "gmv": gross_gmv,
            "net_gmv": net_gmv,
            "commission_revenue": commission_rev,
            "base_service_fee": round(base_service_fee, 2),
            "total_revenue": total_revenue,
            "acquisition_cost": acquisition_cost,
            "total_cost": total_cost,
            "contribution_profit": contribution_profit,
            "contribution_margin_pct": margin_pct,
            "scale_matrix": scale_matrix,
        }


class CreativeAttributionLedger:
    """Honest SQLite WAL ledger for Creative RSI attribution, Verified Settlement, and B2B GroupBuy drafts."""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS video_attribution (
                    video_id TEXT PRIMARY KEY,
                    category TEXT NOT NULL DEFAULT '',
                    method TEXT NOT NULL DEFAULT '',
                    hook TEXT NOT NULL DEFAULT '',
                    platform TEXT NOT NULL DEFAULT 'douyin',
                    publish_status TEXT NOT NULL DEFAULT 'published',
                    impressions INTEGER NOT NULL DEFAULT 0,
                    views INTEGER NOT NULL DEFAULT 0,
                    retention_3s REAL NOT NULL DEFAULT 0.0,
                    completion_rate REAL NOT NULL DEFAULT 0.0,
                    clicks INTEGER NOT NULL DEFAULT 0,
                    orders INTEGER NOT NULL DEFAULT 0,
                    gmv REAL NOT NULL DEFAULT 0.0,
                    ad_spend REAL NOT NULL DEFAULT 0.0,
                    refunds REAL NOT NULL DEFAULT 0.0,
                    contribution_profit REAL NOT NULL DEFAULT 0.0,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS verified_orders (
                    order_id TEXT PRIMARY KEY,
                    supplier_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    video_id TEXT NOT NULL DEFAULT '',
                    groupbuy_lead_id TEXT NOT NULL DEFAULT '',
                    boxes INTEGER NOT NULL DEFAULT 1,
                    gmv REAL NOT NULL,
                    supplier_cost REAL NOT NULL DEFAULT 0.0,
                    commission_fee REAL NOT NULL DEFAULT 0.0,
                    logistics_fee REAL NOT NULL DEFAULT 0.0,
                    settlement_status TEXT NOT NULL DEFAULT 'pending_settlement',
                    customer_label TEXT NOT NULL DEFAULT '',
                    recorded_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS groupbuy_leads (
                    lead_id TEXT PRIMARY KEY,
                    company_name TEXT NOT NULL,
                    contact_person TEXT NOT NULL DEFAULT '',
                    contact_channel TEXT NOT NULL DEFAULT 'wechat_or_email',
                    lead_type TEXT NOT NULL DEFAULT 'enterprise_welfare',
                    estimated_boxes INTEGER NOT NULL DEFAULT 50,
                    target_project TEXT NOT NULL DEFAULT 'hongmeiren',
                    notes TEXT NOT NULL DEFAULT '',
                    outreach_draft_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                """
            )

    def record_video_attribution(
        self,
        video_id: str,
        *,
        platform: str = "douyin",
        publish_status: str = "published",
        impressions: int = 0,
        views: int = 0,
        retention_3s: float = 0.0,
        completion_rate: float = 0.0,
        clicks: int = 0,
        orders: int = 0,
        gmv: float = 0.0,
        ad_spend: float = 0.0,
        refunds: float = 0.0,
        category: str = "",
        method: str = "",
        hook: str = "",
    ) -> dict[str, Any]:
        contrib = round(float(gmv) - float(refunds) - float(ad_spend), 2)
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_attribution (
                    video_id, category, method, hook, platform, publish_status,
                    impressions, views, retention_3s, completion_rate, clicks,
                    orders, gmv, ad_spend, refunds, contribution_profit, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(video_id) DO UPDATE SET
                    category=excluded.category,
                    method=excluded.method,
                    hook=excluded.hook,
                    platform=excluded.platform,
                    publish_status=excluded.publish_status,
                    impressions=excluded.impressions,
                    views=excluded.views,
                    retention_3s=excluded.retention_3s,
                    completion_rate=excluded.completion_rate,
                    clicks=excluded.clicks,
                    orders=excluded.orders,
                    gmv=excluded.gmv,
                    ad_spend=excluded.ad_spend,
                    refunds=excluded.refunds,
                    contribution_profit=excluded.contribution_profit,
                    updated_at=excluded.updated_at
                """,
                (
                    video_id,
                    category,
                    method,
                    hook,
                    platform,
                    publish_status,
                    int(impressions),
                    int(views),
                    float(retention_3s),
                    float(completion_rate),
                    int(clicks),
                    int(orders),
                    float(gmv),
                    float(ad_spend),
                    float(refunds),
                    contrib,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM video_attribution WHERE video_id=?", (video_id,)).fetchone()
        return {"record": dict(row), "creative_rsi": self.compute_creative_rsi()}

    def compute_creative_rsi(self, total_catalog_videos: int = 157) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM video_attribution").fetchall()]
        published = [r for r in rows if r["publish_status"] == "published" or r["views"] > 0 or r["orders"] > 0]
        if not published:
            return {
                "data_status": "awaiting_first_publish",
                "published_videos": 0,
                "total_catalog_videos": total_catalog_videos,
                "total_views": 0,
                "total_orders": 0,
                "total_gmv": 0.0,
                "winning_categories": [],
                "winning_methods": [],
                "winning_hooks": [],
                "recommendation": "当前成片尚无真实投放数据，待 Top-12 首投并回填播放/转化后自动蒸馏爆款公式。",
            }

        by_cat: dict[str, dict[str, Any]] = {}
        by_method: dict[str, dict[str, Any]] = {}
        for r in published:
            cat = r["category"] or "UNKNOWN"
            m = r["method"] or "UNKNOWN"
            for bucket, key in ((by_cat, cat), (by_method, m)):
                cur = bucket.setdefault(key, {"key": key, "videos": 0, "views": 0, "orders": 0, "gmv": 0.0, "profit": 0.0})
                cur["videos"] += 1
                cur["views"] += r["views"]
                cur["orders"] += r["orders"]
                cur["gmv"] = round(cur["gmv"] + r["gmv"], 2)
                cur["profit"] = round(cur["profit"] + r["contribution_profit"], 2)

        win_cats = sorted(by_cat.values(), key=lambda x: (x["orders"], x["gmv"], x["views"]), reverse=True)
        win_methods = sorted(by_method.values(), key=lambda x: (x["orders"], x["gmv"], x["views"]), reverse=True)
        win_hooks = sorted(
            [
                {
                    "video_id": r["video_id"],
                    "hook": r["hook"],
                    "retention_3s": r["retention_3s"],
                    "orders": r["orders"],
                    "gmv": r["gmv"],
                }
                for r in published
            ],
            key=lambda x: (x["orders"], x["gmv"], x["retention_3s"]),
            reverse=True,
        )[:5]

        total_views = sum(r["views"] for r in published)
        total_orders = sum(r["orders"] for r in published)
        total_gmv = round(sum(r["gmv"] for r in published), 2)
        return {
            "data_status": "active_attribution",
            "published_videos": len(published),
            "total_catalog_videos": total_catalog_videos,
            "total_views": total_views,
            "total_orders": total_orders,
            "total_gmv": total_gmv,
            "winning_categories": win_cats,
            "winning_methods": win_methods,
            "winning_hooks": win_hooks,
            "recommendation": (
                f"已基于 {len(published)} 条真实投放样本蒸馏：优先放大类别 `{win_cats[0]['key']}` "
                f"与制作路线 `{win_methods[0]['key']}`。"
            ),
        }

    def record_verified_order(
        self,
        order_id: str,
        *,
        gmv: float,
        boxes: int = 1,
        supplier_id: str = "sup_ailan_hmr",
        channel: str = "wechat_direct",
        video_id: str = "",
        groupbuy_lead_id: str = "",
        supplier_cost: float = 0.0,
        commission_fee: float = 0.0,
        logistics_fee: float = 0.0,
        settlement_status: str = "pending_settlement",
        customer_label: str = "",
    ) -> dict[str, Any]:
        oid = (order_id or "").strip()
        if not oid or len(oid) < 2:
            raise ValueError("订单号无效")
        upper = oid.upper()
        for marker in FORBIDDEN_DEMO_MARKERS:
            if marker in upper:
                raise ValueError("DEMO/MOCK 演示订单严禁写入真实商业分账台账！")
        if gmv <= 0:
            raise ValueError("真实订单实付金额必须大于 0")
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO verified_orders (
                    order_id, supplier_id, channel, video_id, groupbuy_lead_id,
                    boxes, gmv, supplier_cost, commission_fee, logistics_fee,
                    settlement_status, customer_label, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    oid,
                    supplier_id,
                    channel,
                    video_id,
                    groupbuy_lead_id,
                    int(boxes),
                    float(gmv),
                    float(supplier_cost),
                    float(commission_fee),
                    float(logistics_fee),
                    settlement_status,
                    customer_label,
                    now,
                ),
            )
        return self.get_settlement_ledger()

    def get_settlement_ledger(self, first_milestone_target: int = 10) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM verified_orders ORDER BY recorded_at DESC").fetchall()]
        total_gmv = round(sum(float(r["gmv"]) for r in rows), 2)
        total_comm = round(sum(float(r["commission_fee"]) for r in rows), 2)
        pending_comm = round(
            sum(float(r["commission_fee"]) for r in rows if r["settlement_status"] != "settled"),
            2,
        )
        return {
            "first_milestone_target": first_milestone_target,
            "verified_order_count": len(rows),
            "verified_boxes": sum(int(r["boxes"]) for r in rows),
            "verified_gmv_cny": total_gmv,
            "verified_commission_cny": total_comm,
            "pending_settlement_cny": pending_comm,
            "orders": rows,
        }

    def create_groupbuy_lead(
        self,
        company_name: str,
        *,
        contact_person: str = "",
        contact_channel: str = "wechat_or_email",
        lead_type: str = "enterprise_welfare",
        estimated_boxes: int = 50,
        target_project: str = "hongmeiren",
        notes: str = "",
    ) -> dict[str, Any]:
        lid = f"gb_{uuid.uuid4().hex[:10]}"
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO groupbuy_leads (
                    lead_id, company_name, contact_person, contact_channel,
                    lead_type, estimated_boxes, target_project, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (lid, company_name.strip(), contact_person.strip(), contact_channel, lead_type, int(estimated_boxes), target_project, notes, now),
            )
            row = conn.execute("SELECT * FROM groupbuy_leads WHERE lead_id=?", (lid,)).fetchone()
        return dict(row)

    def generate_groupbuy_outreach_draft(self, lead_id: str) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM groupbuy_leads WHERE lead_id=?", (lead_id,)).fetchone()
            if row is None:
                raise KeyError(f"Unknown groupbuy lead: {lead_id}")
            lead = dict(row)
            salutation = lead["contact_person"] or "负责人"
            msg = (
                f"您好 {salutation}，得悉贵单位「{lead['company_name']}」近期正在筹备员工福利/年货礼品采购（预计 {lead['estimated_boxes']} 箱）。\n"
                f"米草科技（Spartina Fresh）直接对接象山艾岚岛红美人原产地果园，支持现摘分拣、产地直发与多地址一件代发（零中间商压货）。\n"
                f"如方便，我们可先安排产地实拍试看视频及试吃样箱供贵司品鉴确认（本消息为 DRAFT_ONLY 人工核验草稿）。"
            )
            draft = {
                "draft_only": True,
                "status": "DRAFT_ONLY",
                "requires_human_send": True,
                "lead_id": lead_id,
                "message": msg,
                "generated_at": _utc_now(),
            }
            conn.execute(
                "UPDATE groupbuy_leads SET outreach_draft_json=? WHERE lead_id=?",
                (json.dumps(draft, ensure_ascii=False), lead_id),
            )
        return {"lead_id": lead_id, "draft": draft}
