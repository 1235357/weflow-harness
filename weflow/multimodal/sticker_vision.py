"""Dual-Node Qwen3.8 262K Multimodal Vision & WeChat Sticker-to-Image Pipeline.

Phase Z / WeFlow-Harness v6.1.0:
- Zero-token deterministic semantic table (`STANDARD_WECHAT_EMOJI_MAP`) for WeChat `[token]` emojis.
- `StickerToImagePipeline` converts static/animated `.gif` / `.webp` / `.png` / `.jpg` stickers into
  budgeted (`<= 512px`) alpha-flattened PNGs or multi-frame keyframe contact sheets via Pillow
  (with clean pass-through fallback for PNG/JPEG when Pillow is absent).
- `DualQwenVisionClient` routes natively across `.18:19443` (`nvidia/Qwen3.8-Flash-Next-FP4-Local`)
  and `.141:18085` (`qwen3.8-flash-next-ud-q5_k_xl`), handling both `reasoning` and
  `reasoning_content` fields cleanly under `max_tokens >= 640`.
"""
from __future__ import annotations

import base64
import io
import json
import os
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

try:
    from PIL import Image
except ImportError:  # pragma: no cover - optional extra
    Image = None  # type: ignore[assignment]

STANDARD_WECHAT_EMOJI_MAP: dict[str, str] = {
    "[微笑]": "友善微笑",
    "[撇嘴]": "撇嘴不悦",
    "[色]": "喜爱惊艳",
    "[发呆]": "发呆愣住",
    "[得意]": "得意自信",
    "[流泪]": "伤心流泪",
    "[害羞]": "害羞腼腆",
    "[闭嘴]": "闭嘴不语",
    "[睡]": "困倦想睡",
    "[大哭]": "崩溃大哭",
    "[尴尬]": "尴尬冷场",
    "[发怒]": "生气发怒",
    "[调皮]": "调皮吐舌",
    "[呲牙]": "开心露齿笑",
    "[惊讶]": "惊讶震惊",
    "[难过]": "难过低落",
    "[囧]": "窘迫无奈",
    "[抓狂]": "抓狂崩溃",
    "[吐]": "无语想吐",
    "[偷笑]": "偷笑暗喜",
    "[愉快]": "愉快开心",
    "[白眼]": "翻白眼无语",
    "[傲慢]": "傲慢轻视",
    "[困]": "困乏",
    "[惊恐]": "惊恐害怕",
    "[憨笑]": "憨厚傻笑",
    "[悠闲]": "悠闲喝茶",
    "[咒骂]": "不满抱怨",
    "[疑问]": "疑惑不解",
    "[嘘]": "嘘声小声",
    "[晕]": "头晕崩溃",
    "[衰]": "倒霉沮丧",
    "[骷髅]": "惊悚无语",
    "[敲打]": "敲打提醒",
    "[再见]": "再见告别",
    "[擦汗]": "擦汗紧张",
    "[抠鼻]": "敷衍抠鼻",
    "[鼓掌]": "鼓掌称赞",
    "[坏笑]": "坏笑调侃",
    "[右哼哼]": "傲娇哼气",
    "[鄙视]": "鄙视不屑",
    "[委屈]": "委屈巴巴",
    "[快哭了]": "感动或委屈快哭",
    "[阴险]": "腹黑窃笑",
    "[亲亲]": "亲吻示好",
    "[可怜]": "可怜求照顾",
    "[菜刀]": "警告/调侃",
    "[西瓜]": "吃瓜围观",
    "[啤酒]": "干杯庆祝",
    "[咖啡]": "提神喝咖啡",
    "[玫瑰]": "感谢送花",
    "[凋谢]": "遗憾萎靡",
    "[嘴唇]": "感谢飞吻",
    "[爱心]": "比心感谢",
    "[心碎]": "心碎失望",
    "[蛋糕]": "生日庆祝",
    "[炸弹]": "震惊爆炸",
    "[便便]": "吐槽搞笑",
    "[月亮]": "晚安",
    "[太阳]": "早安",
    "[拥抱]": "温暖拥抱",
    "[强]": "点赞认可",
    "[弱]": "踩/不认可",
    "[握手]": "握手成交/合作愉快",
    "[胜利]": "比耶胜利",
    "[抱拳]": "抱拳拜托/感谢支持",
    "[勾引]": "挑衅/招呼",
    "[拳头]": "加油拼搏",
    "[OK]": "确认没问题",
    "[跳跳]": "兴奋雀跃",
    "[发抖]": "紧张/惊喜发抖",
    "[转圈]": "欢呼",
    "[嘿哈]": "俏皮互动",
    "[捂脸]": "捂脸哭笑不得/自嘲无奈",
    "[奸笑]": "滑稽奸笑/懂的都懂",
    "[机智]": "机智自夸",
    "[皱眉]": "担忧皱眉",
    "[耶]": "开心比耶",
    "[吃瓜]": "吃瓜看戏",
    "[加油]": "加油打气",
    "[汗]": "流汗无语",
    "[天啊]": "震惊惊叹",
    "[Emm]": "思考犹豫",
    "[社会社会]": "敬佩服气",
    "[旺柴]": "柴犬狗头/调侃反讽/可爱吃瓜",
    "[好的]": "礼貌收到确认",
    "[打脸]": "打脸反转",
    "[哇]": "哇塞惊叹",
    "[翻白眼]": "无语翻白眼",
    "[666]": "赞叹厉害",
    "[让我看看]": "暗中观察/好奇围观",
    "[叹气]": "叹气无奈",
    "[苦涩]": "苦涩难言",
    "[裂开]": "心态裂开崩溃",
    "[合十]": "祈祷拜托/谢谢",
    "[破涕为笑]": "破涕为笑/惊喜感动",
}


def translate_text_emojis(text: str) -> tuple[str, list[dict[str, str]]]:
    """Extract standard WeChat `[token]` emojis deterministically with zero LLM token cost."""
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for token, meaning in STANDARD_WECHAT_EMOJI_MAP.items():
        if token in (text or "") and token not in seen:
            seen.add(token)
            found.append({"token": token, "meaning": meaning})
    if not found:
        return text, []
    hint = "；".join(f"{it['token']}={it['meaning']}" for it in found)
    return f"{text} [微信表情语义: {hint}]", found


class StickerToImagePipeline:
    """Normalize static images and animated WeChat stickers (GIF/WebP) into vision-ready PNGs."""

    @staticmethod
    def _flatten_rgba(img: Any) -> Any:
        rgba = img.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (250, 250, 248, 255))
        bg.alpha_composite(rgba)
        return bg.convert("RGB")

    @staticmethod
    def _sample_frame_indices(total: int, limit: int) -> list[int]:
        if total <= 1:
            return [0]
        if total <= limit:
            return list(range(total))
        if limit == 2:
            return [0, total - 1]
        return [0, total // 2, total - 1]

    @classmethod
    def normalize_bytes_to_png(
        cls,
        raw_bytes: bytes,
        *,
        max_dim: int = 512,
        is_sticker: bool = False,
        max_animated_frames: int = 3,
    ) -> dict[str, Any]:
        """Convert image/sticker bytes to a budgeted PNG binary + base64 data URI."""
        if not raw_bytes:
            raise ValueError("raw_bytes cannot be empty")
        if Image is None:
            mime = "image/jpeg" if raw_bytes[:2] == b"\xff\xd8" else "image/png"
            b64 = base64.b64encode(raw_bytes).decode("ascii")
            return {
                "ok": True,
                "png_bytes": raw_bytes,
                "data_uri": f"data:{mime};base64,{b64}",
                "width": 0,
                "height": 0,
                "source_format": mime.split("/")[-1].upper(),
                "source_frames": 1,
                "frames_used": 1,
            }

        with Image.open(io.BytesIO(raw_bytes)) as im:
            src_format = str(im.format or "PNG").upper()
            n_frames = int(getattr(im, "n_frames", 1) or 1)
            if (is_sticker or src_format in ("GIF", "WEBP")) and n_frames > 1:
                indices = cls._sample_frame_indices(n_frames, max_animated_frames)
                tiles: list[Any] = []
                frame_box = min(256, max(128, max_dim // 2))
                for idx in indices:
                    im.seek(idx)
                    flat = cls._flatten_rgba(im)
                    flat.thumbnail((frame_box, frame_box), Image.Resampling.LANCZOS)
                    tiles.append(flat)
                gap = 8
                total_w = sum(t.width for t in tiles) + gap * (len(tiles) - 1)
                total_h = max(t.height for t in tiles)
                sheet = Image.new("RGB", (total_w, total_h), (250, 250, 248))
                cur_x = 0
                for t in tiles:
                    sheet.paste(t, (cur_x, (total_h - t.height) // 2))
                    cur_x += t.width + gap
                out = sheet
                frames_used = len(tiles)
            else:
                out = cls._flatten_rgba(im)
                if max(out.size) > max_dim:
                    out.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
                frames_used = 1

            buf = io.BytesIO()
            out.save(buf, format="PNG", optimize=True)
            png_bytes = buf.getvalue()
            b64 = base64.b64encode(png_bytes).decode("ascii")
            return {
                "ok": True,
                "png_bytes": png_bytes,
                "data_uri": f"data:image/png;base64,{b64}",
                "width": out.width,
                "height": out.height,
                "source_format": src_format,
                "source_frames": n_frames,
                "frames_used": frames_used,
            }


def _default_vision_endpoints() -> list[dict[str, str]]:
    env_raw = os.environ.get("WEFLOW_VISION_ENDPOINTS_JSON", "").strip()
    if env_raw:
        try:
            parsed = json.loads(env_raw)
            if isinstance(parsed, list) and parsed:
                return parsed
        except ValueError:
            pass
    return [
        {
            "name": "node18_262k_vision",
            "url": "https://192.168.51.18:19443/v1/chat/completions",
            "model": "nvidia/Qwen3.8-Flash-Next-FP4-Local",
        },
        {
            "name": "node141_a5000_vision",
            "url": "http://10.33.112.141:18085/v1/chat/completions",
            "model": "qwen3.8-flash-next-ud-q5_k_xl",
        },
    ]


def _extract_vision_text(msg: dict[str, Any]) -> str:
    content = (msg.get("content") or "").strip()
    if content:
        return content
    return (msg.get("reasoning_content") or msg.get("reasoning") or "").strip()


class DualQwenVisionClient:
    """OpenAI-compatible multimodal client across `.18:19443` and `.141:18085` Qwen3.8 Vision nodes."""

    def __init__(self, endpoints: list[dict[str, str]] | None = None, timeout_s: float = 28.0) -> None:
        self.endpoints = endpoints if endpoints is not None else _default_vision_endpoints()
        self.timeout_s = timeout_s
        self._ssl_ctx = ssl._create_unverified_context()

    def analyze_media(
        self,
        *,
        image_bytes: bytes | None = None,
        image_base64: str | None = None,
        file_path: str | Path | None = None,
        prompt: str = "",
        is_sticker: bool = False,
        max_tokens: int = 768,
    ) -> dict[str, Any]:
        raw = self._load_raw_bytes(image_bytes=image_bytes, image_base64=image_base64, file_path=file_path)
        if not raw:
            return {"ok": False, "error": "empty_image_input"}

        norm = StickerToImagePipeline.normalize_bytes_to_png(raw, is_sticker=is_sticker)
        user_prompt = (prompt or "").strip()
        if not user_prompt:
            user_prompt = (
                "这是一张微信表情包/多帧拼图，请用简练中文描述动作、情绪语气与常见群聊含义。"
                if (is_sticker or norm["frames_used"] > 1)
                else "请用简洁中文描述这张图片的关键信息、文字（如有）与画面要素。"
            )

        payload = json.dumps(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": user_prompt},
                            {"type": "image_url", "image_url": {"url": norm["data_uri"]}},
                        ],
                    }
                ],
                "temperature": 0.2,
                "max_tokens": max(640, int(max_tokens)),
            },
            ensure_ascii=False,
        ).encode("utf-8")

        errors: list[str] = []
        for ep in self.endpoints:
            t0 = time.monotonic()
            body_obj = {"model": ep["model"], **json.loads(payload.decode("utf-8"))}
            req = urllib.request.Request(
                ep["url"],
                data=json.dumps(body_obj, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(
                    req,
                    timeout=self.timeout_s,
                    context=self._ssl_ctx if ep["url"].startswith("https://") else None,
                ) as resp:
                    parsed = json.loads(resp.read().decode("utf-8"))
                msg = ((parsed.get("choices") or [{}])[0] or {}).get("message") or {}
                desc = _extract_vision_text(msg)
                if not desc:
                    errors.append(f"{ep['name']}:empty_choice")
                    continue
                return {
                    "ok": True,
                    "description": desc,
                    "model": ep["model"],
                    "endpoint": ep["name"],
                    "latency_s": round(time.monotonic() - t0, 3),
                    "frames_used": norm["frames_used"],
                    "source_frames": norm["source_frames"],
                    "width": norm["width"],
                    "height": norm["height"],
                    "usage": parsed.get("usage") or {},
                }
            except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
                errors.append(f"{ep['name']}:{type(exc).__name__}")
        return {"ok": False, "error": ";".join(errors) or "all_vision_endpoints_failed"}

    @staticmethod
    def _load_raw_bytes(
        *,
        image_bytes: bytes | None,
        image_base64: str | None,
        file_path: str | Path | None,
    ) -> bytes:
        if image_bytes:
            return image_bytes
        if image_base64:
            clean = image_base64.strip()
            if clean.startswith("data:") and "," in clean:
                clean = clean.split(",", 1)[1]
            return base64.b64decode(clean)
        if file_path:
            p = Path(file_path)
            if p.exists():
                return p.read_bytes()
        return b""
