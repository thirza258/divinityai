import { API_BASE } from "../api";

export const TASK_STATUS = {
  awaiting_plan: "Awaiting approval",
  ready: "Ready",
  running: "Running",
  completed: "Completed",
  cancelled: "Cancelled",
  failed: "Failed",
};

export const STEP_STATUS = {
  pending: "Pending",
  running: "Running",
  completed: "Completed",
  skipped: "Skipped",
  failed: "Failed",
  cancelled: "Cancelled",
};

export function isTaskActive(task) {
  return Boolean(task && ["running", "awaiting_plan", "ready"].includes(task.status));
}

export function isTaskRunning(task) {
  return Boolean(task && task.status === "running");
}

export function parseSubQuestions(text) {
  return String(text || "")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .slice(0, 6);
}

export function planText(plan) {
  return (plan?.sub_questions || []).join("\n");
}

export function reportExportHref(workspaceId, reportId, format) {
  return `${API_BASE}/api/v1/research/reports/${workspaceId}/${reportId}/export/?format=${format}`;
}

export function shortExcerpt(text, length = 220) {
  const value = String(text || "").replace(/\s+/g, " ").trim();
  return value.length > length ? `${value.slice(0, length - 1)}…` : value;
}

export function budgetPayload({ maxSeconds, maxLlmCalls, maxSources, maxSubquestions }) {
  const numeric = (value, fallback) => {
    const parsed = Number.parseInt(value, 10);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
  };
  return {
    max_seconds: numeric(maxSeconds, 120),
    max_llm_calls: numeric(maxLlmCalls, 4),
    max_sources: numeric(maxSources, 24),
    max_subquestions: numeric(maxSubquestions, 4),
  };
}

export function formatCounts(counts) {
  if (!counts) return "";
  return ["sources", "notes", "tasks", "reports"]
    .map((key) => `${counts[key] ?? 0} ${key}`)
    .join(" · ");
}