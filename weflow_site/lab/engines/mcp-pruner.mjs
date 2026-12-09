export const CORE_TOOLS = [
  "get_current_time",
  "get_model_info",
  "project_list",
  "project_get",
  "memory_search",
];

export const ROLE_SPECS = [
  ["coding", ["bug", "\u4ee3\u7801", "\u4fee\u590d", "forge", "opencode", "\u6d4b\u8bd5", "diff"], ["forge_", "opencode_", "task_"]],
  ["research", ["github", "pr", "issue", "\u8bba\u6587", "\u79d1\u7814", "\u77e5\u8bc6\u5e93"], ["github_", "kb_"]],
  ["business", ["crm", "\u5ba2\u6237", "\u90ae\u4ef6", "\u8be2\u76d8"], ["crm_", "email_"]],
  ["media", ["\u89c6\u9891", "\u751f\u56fe", "comfy", "\u77ed\u5267", "\u5206\u955c"], ["forge_media_", "video_", "comfy_"]],
  ["reporting", ["\u65e5\u62a5", "\u5468\u62a5", "\u62a5\u544a", "\u603b\u7ed3", "\u6c47\u62a5", "\u7814\u53d1", "\u5404\u4e2a\u9879\u76ee", "\u6700\u65b0\u8fdb\u5c55", "\u8fd0\u884c\u72b6\u6001"], ["daily_report", "weekly_report", "forge_org_", "forge_b2b_"]],
  ["schedule", ["\u5b9a\u65f6", "\u63d0\u9192", "\u65e5\u7a0b", "\u5206\u949f\u540e", "\u5c0f\u65f6\u540e", "\u79d2\u540e", "\u5206\u949f\u4e4b\u540e", "\u7a0d\u540e", "\u4e3b\u52a8\u6c47\u62a5", "\u5ef6\u8fdf", "\u5ef6\u65f6"], ["schedule_", "get_current_time"]],
];

export const INVENTORY_KWS = [
  "\u6709\u54ea\u4e9b\u5de5\u5177",
  "\u6240\u6709\u5de5\u5177",
  "\u5168\u90e8\u5de5\u5177",
  "\u5de5\u5177\u5217\u8868",
  "\u53ef\u4ee5\u8c03\u7528\u54ea\u4e9b\u5de5\u5177",
  "\u80fd\u8c03\u7528\u54ea\u4e9b\u5de5\u5177",
  "\u54ea\u4e9b\u5de5\u5177",
  "list tools",
  "available tools",
];

export function pruneTools(
  query,
  allowedTools,
  { threshold = 20, readOnlyToolsOnly = false, readOnlyTools = null } = {},
) {
  let pool = Array.from(allowedTools ?? [], (t) => String(t));

  if (readOnlyToolsOnly) {
    if (readOnlyTools == null) {
      return [];
    }
    if (typeof readOnlyTools.isReadOnly === "function") {
      pool = pool.filter((t) => readOnlyTools.isReadOnly(t));
    } else {
      const roSet = new Set(Array.from(readOnlyTools, (t) => String(t)));
      pool = pool.filter((t) => roSet.has(t));
    }
  }

  if (pool.length <= threshold) {
    return pool;
  }

  const lowered = String(query ?? "").toLowerCase();
  if (INVENTORY_KWS.some((kw) => lowered.includes(kw))) {
    return pool;
  }

  const selected = new Set(CORE_TOOLS.filter((t) => pool.includes(t)));
  for (const [, kws, prefixes] of ROLE_SPECS) {
    if (kws.some((kw) => lowered.includes(kw))) {
      for (const t of pool) {
        if (prefixes.some((p) => t.startsWith(p))) {
          selected.add(t);
        }
      }
    }
  }

  const filtered = pool.filter((t) => selected.has(t));
  return filtered.length > 0 ? filtered : pool.slice(0, threshold);
}
