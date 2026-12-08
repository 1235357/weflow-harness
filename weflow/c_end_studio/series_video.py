"""C-End Series Promo Video Orchestrator (9:16 3s Hook + Device Reveal + Spartina Video MCP)."""
from __future__ import annotations

import json
from typing import Any, Sequence
import urllib.error
import urllib.request

from ..distribution.connectors import SocialDistributionHub
from ..rag.engine import validate_hard_guardrails
from .catalog import _sanitize_ad_law


class CEndSeriesVideoOrchestrator:
    """Builds episodic vertical promo video batches targeting Spartina Video MCP & Social Hub."""

    def __init__(
        self,
        video_mcp_url: str = "http://127.0.0.1:8010/mcp",
        dist_hub: SocialDistributionHub | None = None,
    ) -> None:
        self.video_mcp_url = video_mcp_url.rstrip("/")
        self.dist_hub = dist_hub

    def probe_video_mcp(self, timeout: float = 2.0) -> dict[str, Any]:
        """Safely checks whether live Spartina Video MCP (:8010/mcp) is reachable."""
        req = urllib.request.Request(
            self.video_mcp_url,
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return {"reachable": True, "status": resp.status, "url": self.video_mcp_url}
        except urllib.error.HTTPError as err:
            # 401/403 proves the live MCP HTTP server is up & enforcing auth
            return {"reachable": True, "status": err.code, "auth_required": err.code in (401, 403), "url": self.video_mcp_url}
        except Exception as exc:
            return {"reachable": False, "error": str(exc), "url": self.video_mcp_url}

    def plan_series_promo_video(
        self,
        ip_name: str,
        sku_drop: dict[str, Any],
        episodes: int = 4,
        platforms: Sequence[str] = ("xiaohongshu", "douyin", "instagram_reels", "pinterest"),
    ) -> dict[str, Any]:
        ep_count = max(1, min(8, int(episodes)))
        safe_ip = _sanitize_ad_law(ip_name)
        items = list(sku_drop.get("items") or [])
        store_url = str(sku_drop.get("storefront_url") or "https://studio.spartina.tech/zh/wallpapers")
        category = str(sku_drop.get("category") or "4k_wallpaper_drop")

        hook_templates = (
            "0-3s 极限微距光影推镜：手机锁屏点亮瞬间，4K 壁纸丝滑显影",
            "0-3s 桌面对比震撼：杂乱默认桌面 vs 统一美学极简套装一秒切换",
            "0-3s 创作幕后揭秘：从灵感草图到 4K 视网膜精修的三步直出",
            "0-3s 多设备联动演示：iPhone 锁屏 + iPad + 桌面带鱼屏同步换装",
        )

        episode_plans: list[dict[str, Any]] = []
        mcp_shots: list[dict[str, Any]] = []

        for ep in range(1, ep_count + 1):
            sku_item = items[(ep - 1) % len(items)] if items else {"sku_id": f"{safe_ip}-ep{ep:02d}", "title": f"{safe_ip} Series #{ep}"}
            hook = hook_templates[(ep - 1) % len(hook_templates)]
            ep_title = _sanitize_ad_law(f"{safe_ip} 系列第{ep}集 · {sku_item.get('title', '')}")
            cta = _sanitize_ad_law(f"访问 {store_url} 获取同款 {category} 合集，支持单品与系列打包下载。")
            full_text = f"{ep_title} {hook} {cta}"
            guard = validate_hard_guardrails(full_text, target_domain="public_client")

            shots = [
                {
                    "shot_id": f"ep{ep:02d}_hook_0_3s",
                    "duration_s": 3.0,
                    "aspect_ratio": "9:16",
                    "prompt": f"Cinematic 9:16 macro handheld shot of glowing glass smartphone locking into sharp {sku_item.get('title')}, soft studio rim lighting, clean negative space, no text overlay",
                    "visual_beat": hook,
                },
                {
                    "shot_id": f"ep{ep:02d}_reveal_3_9s",
                    "duration_s": 6.0,
                    "aspect_ratio": "9:16",
                    "prompt": f"Smooth tabletop orbit revealing OLED laptop, tablet, and smartphone displaying matching {category} artwork from {safe_ip}, calm natural sunlight",
                    "visual_beat": f"多终端实物真机展示 {sku_item.get('sku_id')} 细节纹理",
                },
                {
                    "shot_id": f"ep{ep:02d}_cta_9_13s",
                    "duration_s": 4.0,
                    "aspect_ratio": "9:16",
                    "prompt": f"Minimalist dark oak desk flat-lay slow push-in toward clean display card, warm highlights, clean frame for end-card typography",
                    "visual_beat": cta,
                },
            ]
            mcp_shots.extend(shots)
            episode_plans.append(
                {
                    "episode_no": ep,
                    "sku_id": sku_item.get("sku_id"),
                    "title": ep_title,
                    "aspect_ratio": "9:16",
                    "target_platforms": list(platforms),
                    "hook_3s": hook,
                    "visual_beats": [s["visual_beat"] for s in shots],
                    "device_mockup_reveal": f"{sku_item.get('aspect_ratio', '9:16')} iPhone + Desktop synchronized reveal",
                    "cta": cta,
                    "ai_disclosure": "AI 辅助生成视觉素材 · 人工品控审核后发布",
                    "ad_law_clean": bool(guard["passed"]),
                    "shots": shots,
                }
            )

        video_mcp_batch = {
            "tool": "video_create_batch",
            "endpoint": self.video_mcp_url,
            "arguments": {
                "project_name": f"{safe_ip}_{category}_series",
                "aspect_ratio": "9:16",
                "resolution": "1080x1920",
                "review_required": True,
                "shots": mcp_shots,
            },
        }

        return {
            "ip_name": safe_ip,
            "category": category,
            "episodes_count": ep_count,
            "platforms": list(platforms),
            "storefront_url": store_url,
            "review_required": True,
            "episodes": episode_plans,
            "video_mcp_batch_payload": video_mcp_batch,
        }

    def stage_promo_drafts(
        self,
        campaign: dict[str, Any],
        project_id: str = "spartina_cend",
        image_paths: Sequence[str] = (),
    ) -> list[dict[str, Any]]:
        """Stages REVIEW_REQUIRED drafts into SocialDistributionHub respecting Watermark Brake."""
        if self.dist_hub is None:
            raise ValueError("SocialDistributionHub is required to stage promo drafts")

        staged: list[dict[str, Any]] = []
        platform_map = {
            "xiaohongshu": "xiaohongshu",
            "instagram_reels": "instagram",
            "pinterest": "pinterest",
            "wechat_oa": "wechat_oa",
        }
        imgs = list(image_paths)
        primary_img = imgs[0] if imgs else ""
        for ep in campaign.get("episodes", []):
            title = str(ep["title"])[:20]
            body = f"{ep['hook_3s']}\n{ep['cta']}\n（{ep['ai_disclosure']}）"
            campaign_id = f"{campaign['ip_name']}_{campaign['category']}_ep{ep['episode_no']:02d}"
            for plat in ep.get("target_platforms", []):
                target = platform_map.get(plat)
                if not target:
                    continue
                pub = self.dist_hub.stage_draft(
                    project_id=project_id,
                    campaign_id=campaign_id,
                    platform=target,
                    draft={
                        "title": title,
                        "body": body,
                        "caption": body,
                        "hashtags": [campaign["ip_name"], campaign["category"], "SpartinaStudio"],
                        "image_paths": imgs,
                        "image_path": primary_img,
                        "video_shots": ep["shots"],
                        "ai_generated": True,
                    },
                )
                staged.append(pub)
        return staged
