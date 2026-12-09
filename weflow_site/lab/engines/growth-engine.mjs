export const READINESS_STATES = [
  "DOCUMENTED",
  "AUTHORIZED",
  "TESTED",
  "PUBLIC_VERIFIED",
  "PRODUCTION_READY",
];

export function createGrowthState(platforms = [], initialReadiness = {}) {
  const byId = new Map();
  for (const p of platforms) {
    byId.set(p.platform_id, {
      ...p,
      readiness_state: initialReadiness[p.platform_id] ?? p.readiness_state ?? "DOCUMENTED",
    });
  }
  return {
    platforms: byId,
    emergencyStop: false,
    quotas: new Map(),
    jobs: [],
    nextJobSeq: 1,
  };
}

export function setReadiness(state, platformId, nextState) {
  if (!READINESS_STATES.includes(nextState)) {
    throw new Error(`Invalid readiness state: ${nextState}`);
  }
  const entry = state.platforms.get(platformId);
  if (!entry) {
    throw new Error(`Unknown platform_id: ${platformId}`);
  }
  entry.readiness_state = nextState;
  return entry;
}

export function setEmergencyStop(state, enabled) {
  state.emergencyStop = Boolean(enabled);
  return state.emergencyStop;
}

export function reserveDailyQuota(state, accountId, platformId, dayKey, limit = 5) {
  const cap = Math.max(1, Number(limit) || 1);
  const key = `${accountId}|${platformId}|${dayKey}`;
  const used = state.quotas.get(key) ?? 0;
  if (used >= cap) {
    return false;
  }
  state.quotas.set(key, used + 1);
  return true;
}

export function scheduleOrFailClosed(
  state,
  {
    projectId = "open-showcase",
    platformId,
    accountId = "acct_default",
    dayKey = "2026-12-09",
    approved = false,
    dailyLimit = 5,
  },
) {
  if (state.emergencyStop) {
    return { allowed: false, error: "EMERGENCY_STOP active" };
  }
  const plat = state.platforms.get(platformId);
  if (!plat) {
    return { allowed: false, error: `unknown platform_id: ${platformId}` };
  }
  if (plat.readiness_state !== "PRODUCTION_READY") {
    return {
      allowed: false,
      error: `platform ${platformId} readiness=${plat.readiness_state}; PRODUCTION_READY required`,
    };
  }
  if (!approved) {
    return { allowed: false, error: "Owner approval required before scheduling/publishing" };
  }
  if (!reserveDailyQuota(state, accountId, platformId, dayKey, dailyLimit)) {
    return { allowed: false, error: "daily quota exhausted" };
  }
  const jobId = `gjob_sim_${String(state.nextJobSeq).padStart(4, "0")}`;
  state.nextJobSeq += 1;
  const job = {
    job_id: jobId,
    project_id: projectId,
    platform_id: platformId,
    account_id: accountId,
    status: "SCHEDULED",
    remote_post_id: "",
  };
  state.jobs.push(job);
  return { allowed: true, status: "SCHEDULED", job_id: jobId };
}

export function reconcileAmbiguousTimeout(state, jobId, remotePostId = "") {
  const job = state.jobs.find((j) => j.job_id === jobId);
  if (!job) {
    throw new Error(`Job not found: ${jobId}`);
  }
  const nextStatus = remotePostId ? "PUBLISHED" : "AMBIGUOUS_MANUAL_CHECK";
  job.status = nextStatus;
  job.remote_post_id = remotePostId;
  return { job_id: jobId, status: nextStatus };
}

export function generateDailyReport(state, projectId = "open-showcase", dateCst = "2026-12-09") {
  const scopedJobs = state.jobs.filter((j) => j.project_id === projectId);
  return {
    report_time_cst: `${dateCst} 20:00 CST`,
    project_id: projectId,
    emergency_stop: state.emergencyStop,
    planned_count: scopedJobs.length,
    published_count: scopedJobs.filter((j) => j.status === "PUBLISHED").length,
    ambiguous_or_failed_count: scopedJobs.filter((j) =>
      j.status === "FAILED" || j.status === "DEAD_LETTER" || j.status === "AMBIGUOUS_MANUAL_CHECK",
    ).length,
    metrics: { impressions: "N/A", views: "N/A", leads: "N/A" },
  };
}
