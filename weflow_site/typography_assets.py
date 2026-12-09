"""Pinned self-hosted Manrope typography assets and binary verification helpers."""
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
}


def verify_typography_assets() -> tuple[bytes, str]:
    """Read and hash-verify the vendored Manrope font and OFL notice."""
    ttf_path = ASSETS_DIR / "Manrope-Variable.ttf"
    ofl_path = ASSETS_DIR / "Manrope-OFL.txt"
    ttf_bytes = ttf_path.read_bytes()
    ofl_text = ofl_path.read_text(encoding="utf-8")

    expected_ttf = TYPOGRAPHY_FILES["Manrope-Variable.ttf"]
    if len(ttf_bytes) != expected_ttf["bytes"]:
        raise ValueError(f"Manrope-Variable.ttf byte mismatch: {len(ttf_bytes)}")
    ttf_sha = hashlib.sha256(ttf_bytes).hexdigest()
    if ttf_sha != expected_ttf["sha256"]:
        raise ValueError(f"Manrope-Variable.ttf sha256 mismatch: {ttf_sha}")

    ofl_bytes = ofl_path.read_bytes()
    expected_ofl = TYPOGRAPHY_FILES["Manrope-OFL.txt"]
    if len(ofl_bytes) != expected_ofl["bytes"]:
        raise ValueError(f"Manrope-OFL.txt byte mismatch: {len(ofl_bytes)}")
    ofl_sha = hashlib.sha256(ofl_bytes).hexdigest()
    if ofl_sha != expected_ofl["sha256"]:
        raise ValueError(f"Manrope-OFL.txt sha256 mismatch: {ofl_sha}")

    return ttf_bytes, ofl_text


def manrope_data_uri() -> tuple[str, str]:
    """Return (data:font/ttf;base64,..., ofl_text) for portable standalone SVG embedding."""
    ttf_bytes, ofl_text = verify_typography_assets()
    encoded = base64.b64encode(ttf_bytes).decode("ascii")
    return f"data:font/ttf;base64,{encoded}", ofl_text
