"""WeFlow-Harness v4.4: Cross-Platform Social Publishing Adapters (WeChat OA / Xiaohongshu / Instagram / Pinterest) & Watermark Brake."""
from __future__ import annotations

import re
from typing import Any

XHS_BANNED = re.compile(r"(?:微信(?:号|联系)|加[Vv微]|全网最低|100%\s*必赚|保底月入)")


def validate_wechat_oa_draft(*, title: str, content_html: str, ai_disclosure: str = "本文由 AI 辅助创作并经人工审核。") -> dict[str, Any]:
    if not title.strip() or len(title) > 64:
        raise ValueError("WeChat OA title must be 1..64 chars")
    html = content_html if "AI" in content_html else f"{content_html}\n<p>【AI 标识】{ai_disclosure}</p>"
    return {"platform_id": "25", "native_drafts": True, "title": title.strip(), "content_html": html, "gate": "REVIEW_REQUIRED"}


def validate_xiaohongshu_note(*, title: str, body: str, hashtags: list[str]) -> dict[str, Any]:
    if not title.strip() or len(title) > 20:
        raise ValueError("Xiaohongshu title must be 1..20 chars")
    if len(body) > 1000:
        raise ValueError("Xiaohongshu body exceeds 1000 chars")
    if XHS_BANNED.search(f"{title}\n{body}"):
        raise ValueError("Xiaohongshu compliance blocked prohibited term")
    return {"platform_id": "29", "native_drafts": False, "title": title, "body": body, "hashtags": hashtags[:10], "mode": "CREATOR_PACK_OR_CONTROLLED_BRIDGE"}


def validate_instagram_post(*, caption: str, image_url: str) -> dict[str, Any]:
    if not image_url.startswith("https://") or any(p in image_url for p in ("localhost", "127.0.0.1", "192.168.", "10.")):
        raise ValueError("Instagram Graph API requires a public https:// image_url")
    if len(caption) > 2200:
        raise ValueError("Instagram caption exceeds 2200 chars")
    return {"platform_id": "03", "native_drafts": False, "caption": caption, "image_url": image_url, "protocol": "3-step-async-container"}


def check_watermark_brake(pending_drafts: int, watermark: int = 10) -> dict[str, Any]:
    return {"pending_drafts": pending_drafts, "watermark": watermark, "braked": pending_drafts >= watermark}
