"""WeFlow-Harness v5.0 — Closed-Loop Multimodal Creation, Vision Co-Editing & Editorial Card Studio."""
from .studio import (
    PLATFORM_SPECS,
    ComfyUIPoolClient,
    MultimodalStudio,
    RealPhotoAnchorViolation,
    VisionVLMClient,
    build_editorial_card_html,
    build_wenyan_wechat_html,
)

__all__ = [
    "PLATFORM_SPECS",
    "ComfyUIPoolClient",
    "MultimodalStudio",
    "RealPhotoAnchorViolation",
    "VisionVLMClient",
    "build_editorial_card_html",
    "build_wenyan_wechat_html",
]
