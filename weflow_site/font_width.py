"""Stdlib TrueType cmap/hmtx metric measurer for pinned Manrope-Variable.ttf."""
from __future__ import annotations

from pathlib import Path
import struct

DEFAULT_TTF = Path(__file__).resolve().parent / "assets" / "typography" / "Manrope-Variable.ttf"


class FontMetricMeasurer:
    """Measure horizontal advance widths directly from Manrope-Variable.ttf hmtx."""

    def __init__(self, ttf_path: Path | None = None) -> None:
        raw = (ttf_path or DEFAULT_TTF).read_bytes()
        num_tables = struct.unpack(">H", raw[4:6])[0]
        tables: dict[str, tuple[int, int]] = {}
        for idx in range(num_tables):
            off = 12 + idx * 16
            tag = raw[off : off + 4].decode("ascii", errors="replace")
            t_off, t_len = struct.unpack(">II", raw[off + 8 : off + 16])
            tables[tag] = (t_off, t_len)

        head_off = tables["head"][0]
        self.units_per_em = struct.unpack(">H", raw[head_off + 18 : head_off + 20])[0]
        hhea_off = tables["hhea"][0]
        num_h_metrics = struct.unpack(">H", raw[hhea_off + 34 : hhea_off + 36])[0]

        hmtx_off, _ = tables["hmtx"]
        self._advances: list[int] = []
        for idx in range(num_h_metrics):
            adv = struct.unpack(">H", raw[hmtx_off + idx * 4 : hmtx_off + idx * 4 + 2])[0]
            self._advances.append(adv)
        self._last_adv = self._advances[-1] if self._advances else 1000

        # Parse cmap format 4 subtable (platform 3 encoding 1 or platform 0)
        cmap_off, _ = tables["cmap"]
        num_sub = struct.unpack(">H", raw[cmap_off + 2 : cmap_off + 4])[0]
        self._cmap: dict[int, int] = {}
        sub_offset = None
        for idx in range(num_sub):
            rec = cmap_off + 4 + idx * 8
            plat, enc, rel_off = struct.unpack(">HHI", raw[rec : rec + 8])
            if (plat == 3 and enc in (1, 10)) or plat == 0:
                sub_offset = cmap_off + rel_off
                if struct.unpack(">H", raw[sub_offset : sub_offset + 2])[0] == 4:
                    break
        if sub_offset is not None and struct.unpack(">H", raw[sub_offset : sub_offset + 2])[0] == 4:
            seg_count = struct.unpack(">H", raw[sub_offset + 6 : sub_offset + 8])[0] // 2
            end_codes = struct.unpack(f">{seg_count}H", raw[sub_offset + 14 : sub_offset + 14 + 2 * seg_count])
            start_off = sub_offset + 16 + 2 * seg_count
            start_codes = struct.unpack(f">{seg_count}H", raw[start_off : start_off + 2 * seg_count])
            delta_off = start_off + 2 * seg_count
            id_deltas = struct.unpack(f">{seg_count}h", raw[delta_off : delta_off + 2 * seg_count])
            range_off = delta_off + 2 * seg_count
            id_ranges = struct.unpack(f">{seg_count}H", raw[range_off : range_off + 2 * seg_count])
            for seg in range(seg_count):
                s_code, e_code = start_codes[seg], end_codes[seg]
                if s_code == 0xFFFF:
                    continue
                delta, r_val = id_deltas[seg], id_ranges[seg]
                for code in range(s_code, e_code + 1):
                    if code > 126:
                        break
                    if r_val == 0:
                        gid = (code + delta) & 0xFFFF
                    else:
                        addr = range_off + seg * 2 + r_val + (code - s_code) * 2
                        gid_raw = struct.unpack(">H", raw[addr : addr + 2])[0]
                        gid = ((gid_raw + delta) & 0xFFFF) if gid_raw else 0
                    self._cmap[code] = gid

    def measure_px(self, text: str, font_size: float = 17.0) -> float:
        total_units = 0
        for ch in text:
            gid = self._cmap.get(ord(ch), 0)
            adv = self._advances[gid] if gid < len(self._advances) else self._last_adv
            total_units += adv
        return total_units * font_size / self.units_per_em
