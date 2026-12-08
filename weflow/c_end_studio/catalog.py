"""C-End Digital Product SKU Catalog & Drop Planner for studio.spartina.tech (6 AIGC Categories)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Any

from ..rag.engine import validate_hard_guardrails


@dataclass(frozen=True)
class SkuCategorySpec:
    category: str
    display_name: str
    aspect_ratio: str
    resolution: str
    deliverables: tuple[str, ...]
    comfyui_workflow_hint: str
    price_usd_band: tuple[float, float]
    price_cny_band: tuple[int, int]
    platforms: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


C_END_SKU_CATALOG: dict[str, SkuCategorySpec] = {
    "4k_wallpaper_drop": SkuCategorySpec(
        category="4k_wallpaper_drop",
        display_name="4K Multi-Device Wallpaper Drop",
        aspect_ratio="9:16 + 16:9 + 21:9",
        resolution="2160x3840 / 3840x2160 / 5120x2160",
        deliverables=("mobile_4k.png", "desktop_4k.png", "ultrawide_5k.png", "color_palette.json"),
        comfyui_workflow_hint="Z-Image-Turbo + ESRGAN 4x upscale + zero-text clean focal negative margin",
        price_usd_band=(4.9, 14.9),
        price_cny_band=(19, 49),
        platforms=("studio.spartina.tech", "xiaohongshu", "pinterest", "instagram"),
    ),
    "live_animated_wallpaper": SkuCategorySpec(
        category="live_animated_wallpaper",
        display_name="Live Animated Wallpaper Loop Pack",
        aspect_ratio="9:16 + 16:9",
        resolution="1080x1920@60fps / 2560x1440@60fps",
        deliverables=("iphone_live.mov", "mp4_loop.mp4", "desktop_webm.webm", "cover_still.png"),
        comfyui_workflow_hint="Z-Image-Turbo keyframe -> Spartina Video MCP subtle ambient motion seamless loop",
        price_usd_band=(7.9, 19.9),
        price_cny_band=(29, 69),
        platforms=("studio.spartina.tech", "xiaohongshu", "douyin", "instagram_reels"),
    ),
    "printable_wall_art_set": SkuCategorySpec(
        category="printable_wall_art_set",
        display_name="Printable Archival Wall Art Triptych",
        aspect_ratio="2:3 + 4:5",
        resolution="4000x6000 (300 DPI CMYK/RGB)",
        deliverables=("panel_left_300dpi.png", "panel_center_300dpi.png", "panel_right_300dpi.png", "print_guide.pdf"),
        comfyui_workflow_hint="Qwen-Image-2512 fine-art paper texture + Qwen4-VL palette harmony check",
        price_usd_band=(12.9, 29.9),
        price_cny_band=(49, 129),
        platforms=("studio.spartina.tech", "pinterest", "instagram"),
    ),
    "icon_widget_theme_pack": SkuCategorySpec(
        category="icon_widget_theme_pack",
        display_name="iOS/Android Icon & Widget Theme Kit",
        aspect_ratio="1:1 + 9:16",
        resolution="1024x1024 icons + 2160x3840 dock wallpapers",
        deliverables=("icons_png_set.zip", "widget_cards_png.zip", "setup_guide.md"),
        comfyui_workflow_hint="Consistent isometric icon grid + Qwen-Image-Edit-2511 FP8 style lock",
        price_usd_band=(9.9, 24.9),
        price_cny_band=(39, 99),
        platforms=("studio.spartina.tech", "xiaohongshu", "pinterest", "instagram"),
    ),
    "creator_notion_template_pack": SkuCategorySpec(
        category="creator_notion_template_pack",
        display_name="Creator & Productivity Visual OS Kit",
        aspect_ratio="16:9 + 3:4",
        resolution="2560x1440 banners + 1200x1600 cover cards",
        deliverables=("cover_banners.zip", "notion_export.zip", "database_schema.json"),
        comfyui_workflow_hint="Editorial minimal header visuals + Playwright Retina cover preview",
        price_usd_band=(14.9, 39.9),
        price_cny_band=(59, 149),
        platforms=("studio.spartina.tech", "xiaohongshu", "linkedin"),
    ),
    "phone_case_merch_art": SkuCategorySpec(
        category="phone_case_merch_art",
        display_name="POD Phone Case & Merch Die-Cut Art",
        aspect_ratio="9:16 bleed",
        resolution="2400x4800 transparent/bleed PNG",
        deliverables=("print_bleed_4800.png", "3d_device_mockup.png", "sku_spec.json"),
        comfyui_workflow_hint="Seamless pattern tile + camera-cutout safe zone + device mockup preview",
        price_usd_band=(16.9, 34.9),
        price_cny_band=(69, 139),
        platforms=("studio.spartina.tech", "xiaohongshu", "instagram", "pinterest"),
    ),
}


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", text.strip().lower()).strip("-")
    return s[:48] or "spartina-drop"


def _sanitize_ad_law(text: str) -> str:
    """Delegate Ad-Law & credential sanitization to the shared hard-guardrails engine."""
    return str(validate_hard_guardrails(text, target_domain="public_client")["sanitized_text"]).strip()


def plan_sku_drop(
    ip_name: str,
    theme_brief: str,
    category: str = "4k_wallpaper_drop",
    sku_count: int = 6,
    target_storefront: str = "studio.spartina.tech",
) -> dict[str, Any]:
    """Generates a concrete C-End digital product SKU drop manifest with Ad-Law validation."""
    if category not in C_END_SKU_CATALOG:
        raise ValueError(f"Unknown SKU category: {category!r}. Valid: {list(C_END_SKU_CATALOG)}")
    spec = C_END_SKU_CATALOG[category]
    count = max(1, min(24, int(sku_count)))
    safe_brief = _sanitize_ad_law(theme_brief)
    safe_ip = _sanitize_ad_law(ip_name)
    slug = _slugify(f"{safe_ip}-{category}")

    items: list[dict[str, Any]] = []
    for idx in range(1, count + 1):
        sku_code = f"{slug}-{idx:02d}"
        title = _sanitize_ad_law(f"{safe_ip} · {spec.display_name} #{idx:02d}")
        guard = validate_hard_guardrails(f"{title} {safe_brief}", target_domain="public_client")
        items.append(
            {
                "sku_id": sku_code,
                "edition_index": idx,
                "title": title,
                "category": category,
                "aspect_ratio": spec.aspect_ratio,
                "resolution": spec.resolution,
                "deliverables": [f"{sku_code}_{d}" for d in spec.deliverables],
                "comfyui_workflow_hint": spec.comfyui_workflow_hint,
                "suggested_price_usd": round(spec.price_usd_band[0] + (idx % 2) * 2.0, 2),
                "suggested_price_cny": spec.price_cny_band[0] + (idx % 2) * 10,
                "guardrail_ok": bool(guard["passed"]),
            }
        )

    return {
        "ip_name": safe_ip,
        "theme_brief": safe_brief,
        "category": category,
        "category_spec": spec.to_dict(),
        "sku_count": count,
        "target_storefront": target_storefront,
        "storefront_url": f"https://{target_storefront}/zh/wallpapers",
        "review_required": True,
        "ai_content_disclosure_required": True,
        "items": items,
    }
