"""Pinned self-hosted Sunlit Paper 2.0 typography assets and binary verification helpers."""
from __future__ import annotations

import base64
import hashlib
from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent / "assets" / "typography"

TYPOGRAPHY_FILES: dict[str, dict[str, object]] = {
    "Manrope-Variable.ttf": {
        "bytes": 164700,
        "sha256": "3ae11c49db0455a3cc33e37d380f20fdb8c7f8b41dc07625c177e3d87a9d6ae6",
    },
    "Manrope-OFL.txt": {
        "bytes": 4387,
        "sha256": "58172e0c0fac2cda8a37b348164bb55e44b0e69051e557e92b1d3f6910141f7b",
    },
    "newsreader-normal.woff2": {
        "bytes": 132000,
        "sha256": "6e4f2958c3a7c4a80acde4e5a679abe7e01bc1e30b92be3c7a8b696ef401d101",
    },
    "newsreader-italic.woff2": {
        "bytes": 146872,
        "sha256": "5dfcd10d24af8c82927ba57f7983dd997f7b200594c09c35a1b1ed9fc4597506",
    },
    "Newsreader-OFL.txt": {
        "bytes": 4520,
        "sha256": "26028ec4e13b650065fa525a09532176f8a668b76ff849ea01c564a7480f91e7",
    },
    "AtkinsonHyperlegibleNext-Variable.woff2": {
        "bytes": 48188,
        "sha256": "f46cf9d7703fba89c62c184926ade3c950af6e35ccfeba5f01b8f4fd81f95b88",
    },
    "AtkinsonHyperlegibleNext-OFL.txt": {
        "bytes": 4431,
        "sha256": "aca6a428580965d2297d1b718042dd427c2a9443ece3b0d02d758e161e0c4030",
    },
    "AtkinsonHyperlegibleMono-Variable.woff2": {
        "bytes": 25752,
        "sha256": "9f4131382bb1d8af2f5fc31b2baed6200b314ad838371dcf3e1f85b6156de698",
    },
    "AtkinsonHyperlegibleMono-OFL.txt": {
        "bytes": 4436,
        "sha256": "1ebb31cf7393164f20d10c1d48406cddb5314feff8465531cf1e4ba37e9dd740",
    },
}


def verify_typography_assets() -> tuple[bytes, str]:
    """Hash-verify all vendored fonts and OFL notices; return (Manrope bytes, Manrope OFL text)."""
    verified: dict[str, bytes] = {}
    for filename, expected in TYPOGRAPHY_FILES.items():
        asset_path = ASSETS_DIR / filename
        raw = asset_path.read_bytes()
        if len(raw) != expected["bytes"]:
            raise ValueError(f"{filename} byte mismatch: {len(raw)}")
        digest = hashlib.sha256(raw).hexdigest()
        if digest != expected["sha256"]:
            raise ValueError(f"{filename} sha256 mismatch: {digest}")
        verified[filename] = raw

    return verified["Manrope-Variable.ttf"], verified["Manrope-OFL.txt"].decode("utf-8")


def manrope_data_uri() -> tuple[str, str]:
    """Return (data:font/ttf;base64,..., ofl_text) for portable standalone SVG embedding."""
    ttf_bytes, ofl_text = verify_typography_assets()
    encoded = base64.b64encode(ttf_bytes).decode("ascii")
    return f"data:font/ttf;base64,{encoded}", ofl_text
