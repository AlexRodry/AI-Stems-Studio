import type { JobArtifacts, JobStatus, ModelOption, SystemStatus, WaveformData } from "./types";

async function request<T>(input: RequestInfo, init?: RequestInit): Promise<T> {
  const response = await fetch(input, init);
  if (!response.ok) {
    const fallback = "La solicitud no pudo completarse.";
    let detail = fallback;
    try {
      const payload = (await response.json()) as { detail?: string };
      detail = payload.detail ?? fallback;
    } catch {
      detail = fallback;
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export function fetchModels() {
  return request<ModelOption[]>("/api/models");
}

export function fetchSystemStatus() {
  return request<SystemStatus>("/api/system");
}

export async function createJob(file: File, model: string) {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("model", model);
  return request<{ jobId: string }>("/api/jobs", {
    method: "POST",
    body: formData,
  });
}

export function fetchJob(jobId: string) {
  return request<JobStatus>(`/api/jobs/${jobId}`);
}

export function fetchArtifacts(jobId: string) {
  return request<JobArtifacts>(`/api/jobs/${jobId}/artifacts`);
}

export function fetchWaveform(url: string) {
  return request<WaveformData>(url);
}
