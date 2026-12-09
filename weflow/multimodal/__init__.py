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
from .sticker_vision import (
    STANDARD_WECHAT_EMOJI_MAP,
    DualQwenVisionClient,
    StickerToImagePipeline,
    translate_text_emojis,
)

__all__ = [
    "PLATFORM_SPECS",
    "STANDARD_WECHAT_EMOJI_MAP",
    "ComfyUIPoolClient",
    "DualQwenVisionClient",
    "MultimodalStudio",
    "RealPhotoAnchorViolation",
    "StickerToImagePipeline",
    "VisionVLMClient",
    "build_editorial_card_html",
    "build_wenyan_wechat_html",
    "translate_text_emojis",
]
