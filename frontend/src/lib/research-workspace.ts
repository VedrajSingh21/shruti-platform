import { api } from "./api";

export type ResourceKind = "dataset" | "profile" | "experiment" | "audio";
export type ResourceLink = { kind: ResourceKind; resource_id: string; title: string | null; created: string };
export type ProjectItem = { id: string; name: string; description: string; created: string; updated: string; resource_count: number };
export type ProjectDetail = Omit<ProjectItem, "resource_count"> & { resources: ResourceLink[] };
export type Page<T> = { items: T[]; total: number; limit: number; offset: number };
export type JobState = "queued" | "running" | "succeeded" | "failed" | "cancelled";
export type ValidationJob = {
  id: string; kind: "dataset_validation"; state: JobState; attempts: number;
  created: string; updated: string; error: string | null;
  input: { dataset_id: string; version: number };
  result?: { valid_integrity: boolean; manifest_sha256: string; issues: { issue: string; sample_id: string | null }[] } | null;
};
export type AgentGoal = "workspace_audit" | "validate_dataset" | "inspect_recording" | "compare_recordings" | "measure_variability" | "screen_transcript" | "review_evidence" | "next_experiment" | "prepare_pair";
export type AgentCapabilities = { agent: string; goals: Record<AgentGoal, string>; step_limit: number; default_policy: string; tools: Record<string, string> };
export type AgentSummary = { id: string; agent: string; goal: AgentGoal | null; status: string; summary: string; created: string; audit_sha256: string; applied_experiment: string | null; applied_at: string | null };
export type AgentRun = AgentSummary & {
  steps_used: number; step_limit: number; provider_calls: number; policy: string;
  findings: { text: string; status: string; step: number }[];
  next_actions: { action: string; target: string | null; reference: string | null }[];
  trace: { step: number; tool: string; status: string; elapsed_ms: number; observation_sha256?: string; observation?: unknown; error?: string }[];
  proposal: { operation: string; payload: { baseline: string; variant: string; [key: string]: unknown }; approval_checksum: string; requires_explicit_confirmation: boolean } | null;
};
export type AgentInput = { goal: AgentGoal; dataset_id?: string; sample_ids?: string[]; case_id?: string; representation?: string; transcript?: string; fictional_only?: boolean; max_steps?: number };
export const readable = (s: string) => s.replaceAll("_", " ");
export const message = (e: unknown) => e instanceof Error ? e.message : "Request failed. Try again.";
export const activeJob = (j: ValidationJob) => j.state === "queued" || j.state === "running";
export const datasetVersion = (v: string) => /^v[1-9]\d*$/.test(v) ? Number(v.slice(1)) : null;
export const listProjects = (signal?: AbortSignal) => api<Page<ProjectItem>>("/projects?limit=100", undefined, signal);
export async function listJobs(signal?: AbortSignal) {
  const first = await api<Page<ValidationJob>>("/jobs?limit=100", undefined, signal);
  if (first.total <= 100) return first;
  const next = await api<Page<ValidationJob>>("/jobs?limit=100&offset=100", undefined, signal);
  const items = [...new Map([...first.items, ...next.items].map(j => [j.id, j])).values()];
  return {...first, items};
}
export const getAgentRuns = (signal?: AbortSignal) => api<{ runs: AgentSummary[] }>("/agent/runs", undefined, signal);
export const getAgentRun = (id: string) => api<AgentRun>("/agent/runs/" + encodeURIComponent(id));
export const downloadJson = (value: unknown, filename: string) => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }));
  const link = document.createElement("a"); link.href = url; link.download = filename; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
