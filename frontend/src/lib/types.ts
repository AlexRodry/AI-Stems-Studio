export type JobState = "queued" | "running" | "failed" | "completed";

export type ModelOption = {
  id: string;
  label: string;
  description: string;
  family: string;
  sources: number;
  sizeMb: number;
};

export type JobPhase = {
  key: string;
  label: string;
  status: "pending" | "active" | "done" | "error";
};

export type JobStatus = {
  jobId: string;
  fileName: string;
  model: string;
  status: JobState;
  progress: number;
  phase: string;
  error?: string | null;
  stems: string[];
  phases: JobPhase[];
};

export type StemArtifact = {
  name: string;
  previewUrl: string;
  downloadUrl: string;
};

export type JobArtifacts = {
  jobId: string;
  masterPreviewUrl: string;
  waveformUrl: string;
  downloadAllUrl: string;
  stems: StemArtifact[];
};

export type SystemStatus = {
  gpuMode: string;
  activeJob: boolean;
};

export type WaveformData = {
  samples: number[];
  duration: number;
};

export type StemMixState = Record<
  string,
  {
    muted: boolean;
    solo: boolean;
  }
>;
