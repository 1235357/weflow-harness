"""AIGC Production Bridge & Live Node-15 8-GPU 4K/Audio Worker Client (WeFlow-Harness v5.7.0)."""
from __future__ import annotations

import json
import urllib.request
from typing import Any

NODE15_DEFAULT_SPEC: dict[str, Any] = {
    "node_id": "node-15",
    "host": "192.168.51.15",
    "port": 8775,
    "base_url": "http://192.168.51.15:8775",
    "service": "spartina-node15-worker",
    "gpu_count": 8,
    "gpu_inventory": "6x RTX 3090 + 2x Tesla V100S",
    "vram_total_gb": 208.0,
    "idle_vram_mib": 0,
    "min_4k_resolution": (2160, 3840),
    "endpoints": {
        "health": "/health",
        "telemetry": "/v1/telemetry",
        "upscale_4k": "/v1/media/upscale-4k",
        "audio_inspect": "/v1/media/audio-inspect",
    },
}


class VoiceMusicVideoCatalog:
    """Deterministic catalog and readiness summarizer for .18 CosyVoice/ACE-Step/Whisper/Video Engine."""

    COMPONENTS: dict[str, dict[str, str]] = {
        "cosyvoice_tts": {
            "engine": "CosyVoice-300M-Instruct",
            "host": "192.168.51.18",
            "role": "zero-shot & instruct Mandarin/English speech synthesis",
        },
        "ace_step_music": {
            "engine": "ACE-Step",
            "host": "192.168.51.18",
            "role": "generative BGM & short-video instrumental scoring",
        },
        "whisper_asr": {
            "engine": "Whisper ASR",
            "host": "192.168.51.18",
            "role": "timestamped speech-to-subtitle alignment",
        },
        "ffmpeg_tools": {
            "engine": "FFmpeg + FFprobe v7.0.2",
            "host": "192.168.51.18",
            "role": "deterministic container remuxing, probe & loudness normalization",
        },
    }
    VIDEO_ENGINE_URL = "http://127.0.0.1:8021/healthz"

    @classmethod
    def summarize_readiness(cls, probe_dict: dict[str, Any]) -> dict[str, Any]:
        """Summarize component readiness and Video Engine API liveliness from a probe snapshot."""
        components = probe_dict.get("components", probe_dict)
        ready: list[str] = []
        missing: list[str] = []
        for key in cls.COMPONENTS:
            entry = components.get(key)
            is_ready = bool(entry.get("ready")) if isinstance(entry, dict) else bool(entry)
            if is_ready:
                ready.append(key)
            else:
                missing.append(key)
        ve = probe_dict.get("video_engine_api", {})
        video_engine_alive = bool(ve.get("alive")) if isinstance(ve, dict) else False
        return {
            "ready_count": len(ready),
            "total_components": len(cls.COMPONENTS),
            "ready_components": ready,
            "missing_components": missing,
            "video_engine_alive": video_engine_alive,
            "production_ready": len(missing) == 0,
        }


class Storefront4KPreflightGate:
    """Deterministic 0-Token G_4K_RES_STRICT_V2 preflight gate for C-end 4K wallpapers."""

    GATE_ID = "G_4K_RES_STRICT_V2"

    @staticmethod
    def evaluate(
        width: int,
        height: int,
        has_blur_data_url: bool = True,
        *,
        min_width: int = 2160,
        min_height: int = 3840,
    ) -> dict[str, Any]:
        """Validate 4K portrait resolution floor and blurDataURL presence with zero LLM tokens."""
        w = int(width)
        h = int(height)
        blur_ok = bool(has_blur_data_url)
        reasons: list[str] = []
        if w < min_width or h < min_height:
            reasons.append(f"resolution {w}x{h} below 4K floor {min_width}x{min_height}")
        if not blur_ok:
            reasons.append("missing blurDataURL LQIP preview")
        passed = len(reasons) == 0
        action = (
            "PASS"
            if passed
            else f"Invoke Node-15 POST /v1/media/upscale-4k to reach >= {min_width}x{min_height} and emit blur_data_url"
        )
        return {
            "gate_id": Storefront4KPreflightGate.GATE_ID,
            "zero_token": True,
            "passed": passed,
            "width": w,
            "height": h,
            "has_blur_data_url": blur_ok,
            "reasons": reasons,
            "recommended_action": action,
        }


class Node15WorkerClient:
    """Stdlib HTTP client for the remote zero-idle-VRAM .15 8-GPU 4K/Audio worker."""

    def __init__(
        self,
        base_url: str = NODE15_DEFAULT_SPEC["base_url"],
        *,
        timeout_s: float = 15.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_s = float(timeout_s)

    def _request_json(
        self,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout_s: float | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        if payload is None:
            req = urllib.request.Request(url, method="GET")
        else:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
        with urllib.request.urlopen(req, timeout=timeout_s or self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def health(self) -> dict[str, Any]:
        return self._request_json("/health")

    def telemetry(self) -> dict[str, Any]:
        return self._request_json("/v1/telemetry")

    def upscale_4k(
        self,
        image_b64: str,
        *,
        target_width: int = 2160,
        target_height: int = 3840,
        output_format: str = "webp",
        include_image: bool = False,
        timeout_s: float = 25.0,
    ) -> dict[str, Any]:
        return self._request_json(
            "/v1/media/upscale-4k",
            {
                "image_b64": image_b64,
                "target_width": int(target_width),
                "target_height": int(target_height),
                "output_format": output_format,
                "include_image": bool(include_image),
            },
            timeout_s=timeout_s,
        )

    def audio_inspect(self, wav_b64: str, *, timeout_s: float = 15.0) -> dict[str, Any]:
        return self._request_json(
            "/v1/media/audio-inspect",
            {"wav_b64": wav_b64},
            timeout_s=timeout_s,
        )
