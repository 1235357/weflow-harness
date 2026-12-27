"""消息列表指纹锚定（V1.1 P0-03）——纯逻辑，无 Windows 依赖，可跨平台测试。

微信 UIA 不提供稳定消息 ID；以旧窗口尾部与新窗口头部的最长重叠为锚：
锚之后的条目视为新消息。锚可信与否决定事件库去重策略：
- trusted=True（k>0）：新条目绕过时间窗去重——同一群连发相同文本是
  真实的多条消息，不得合并；
- trusted=False（无公共尾 = UIA 重渲染/重锚定）：锚不可信，只入库末条
  并保留时间窗安全网，防止历史消息回灌成假事件。
"""
from __future__ import annotations


def appended_window(prev: list[str], current: list[str]) -> tuple[bool, int]:
    """Return trust and the first new index for an oldest-first viewport."""
    if not prev:
        return False, 0
    if not current:
        return False, 0
    for size in range(min(len(prev), len(current)), 0, -1):
        if prev[-size:] == current[:size]:
            return True, size
    # Expanding upwards may reveal older rows without a new message.
    if current[-1] == prev[-1]:
        return False, len(current)
    return False, len(current) - 1


def tail_anchor(prev_fps: list[str],
                fps: list[str]) -> tuple[bool, int]:
    """返回 (anchor_trusted, k)：k = 最长公共尾长度（至少 0）。

    - k > 0 且 prev 非空 → 锚可信（trusted=True）；
    - prev 为空 / 无任何公共尾 → 锚不可信（trusted=False, k=0）。
    指纹 = f"{class_name}|{name}"，文本相同但控件类型不同不会误锚。
    """
    if not prev_fps or not fps:
        return False, 0
    max_k = min(len(prev_fps), len(fps))
    for cand in range(max_k, 0, -1):
        if prev_fps[-cand:] == fps[-cand:]:
            return True, cand
    return False, 0
