import { startTransition, useDeferredValue, useEffect, useMemo, useState } from "react";
import { ProgressConsole } from "./components/ProgressConsole";
import { StemMixer } from "./components/StemMixer";
import { UploadConsole } from "./components/UploadConsole";
import { WaveformScrubber } from "./components/WaveformScrubber";
import { createJob, fetchArtifacts, fetchJob, fetchModels, fetchSystemStatus, fetchWaveform } from "./lib/api";
import { formatSeconds } from "./lib/format";
import { useStemTransport } from "./lib/useStemTransport";
import type { JobArtifacts, JobStatus, ModelOption, SystemStatus, WaveformData } from "./lib/types";

const LAST_JOB_STORAGE_KEY = "ai-stems:last-job-id:v1";

function readStoredJobId() {
  try {
    return window.localStorage.getItem(LAST_JOB_STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeStoredJobId(jobId: string) {
  try {
    window.localStorage.setItem(LAST_JOB_STORAGE_KEY, jobId);
  } catch {
    // Ignore browsers where storage is unavailable.
  }
}

function clearStoredJobId() {
  try {
    window.localStorage.removeItem(LAST_JOB_STORAGE_KEY);
  } catch {
    // Ignore browsers where storage is unavailable.
  }
}

function App() {
  const [models, setModels] = useState<ModelOption[]>([]);
  const [selectedModel, setSelectedModel] = useState("");
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [job, setJob] = useState<JobStatus | null>(null);
  const [artifacts, setArtifacts] = useState<JobArtifacts | null>(null);
  const [waveform, setWaveform] = useState<WaveformData | null>(null);
  const [error, setError] = useState<string | null>(null);

  const deferredJob = useDeferredValue(job);
  const deferredModels = useDeferredValue(models);
  const {
    currentTime,
    duration,
    isPlaying,
    isReady,
    mixState,
    play,
    pause,
    seek,
    toggleMute,
    toggleSolo,
  } = useStemTransport(artifacts);

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      try {
        const [modelList, system] = await Promise.all([fetchModels(), fetchSystemStatus()]);
        const storedJobId = readStoredJobId();
        let restoredJob: JobStatus | null = null;
        let restoredArtifacts: JobArtifacts | null = null;
        let restoredWaveform: WaveformData | null = null;

        if (storedJobId) {
          try {
            restoredJob = await fetchJob(storedJobId);
            if (restoredJob.status === "completed") {
              restoredArtifacts = await fetchArtifacts(storedJobId);
              restoredWaveform = await fetchWaveform(restoredArtifacts.waveformUrl);
            }
          } catch {
            clearStoredJobId();
          }
        }

        if (cancelled) {
          return;
        }
        startTransition(() => {
          setModels(modelList);
          setSystemStatus(system);
          setSelectedModel(restoredJob?.model ?? modelList[0]?.id ?? "");
          setJob(restoredJob);
          setArtifacts(restoredArtifacts);
          setWaveform(restoredWaveform);
        });
      } catch (fetchError) {
        if (!cancelled) {
          setError(fetchError instanceof Error ? fetchError.message : "No se pudo iniciar la aplicacion.");
        }
      }
    }

    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!job?.jobId) {
      return;
    }

    let cancelled = false;
    let timer = 0;

    const poll = async () => {
      try {
        const nextJob = await fetchJob(job.jobId);
        if (cancelled) {
          return;
        }

        startTransition(() => {
          setJob(nextJob);
          setSystemStatus((current) =>
            current ? { ...current, activeJob: nextJob.status !== "completed" && nextJob.status !== "failed" } : current,
          );
        });
        writeStoredJobId(nextJob.jobId);

        if (nextJob.status === "completed") {
          const nextArtifacts = await fetchArtifacts(nextJob.jobId);
          const nextWaveform = await fetchWaveform(nextArtifacts.waveformUrl);
          if (!cancelled) {
            startTransition(() => {
              setArtifacts(nextArtifacts);
              setWaveform(nextWaveform);
            });
          }
          return;
        }

        if (nextJob.status === "failed") {
          return;
        }

        timer = window.setTimeout(poll, 1500);
      } catch (pollError) {
        if (!cancelled) {
          setError(pollError instanceof Error ? pollError.message : "No se pudo actualizar el progreso.");
        }
      }
    };

    timer = window.setTimeout(poll, 700);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [job?.jobId]);

  const selectedModelDetails = useMemo(
    () => deferredModels.find((model) => model.id === selectedModel) ?? null,
    [deferredModels, selectedModel],
  );

  async function handleSubmit() {
    if (!selectedFile || !selectedModel) {
      return;
    }
    try {
      setError(null);
      setArtifacts(null);
      setWaveform(null);
      const response = await createJob(selectedFile, selectedModel);
      startTransition(() => {
        setJob({
          jobId: response.jobId,
          fileName: selectedFile.name,
          model: selectedModel,
          status: "queued",
          progress: 5,
          phase: "Archivo recibido",
          stems: [],
          phases: [],
        });
        setSystemStatus((current) => (current ? { ...current, activeJob: true } : current));
      });
      writeStoredJobId(response.jobId);
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "No se pudo crear el trabajo.");
    }
  }

  return (
    <main className="app-shell">
      <div className="ambient-grid" aria-hidden="true" />
      <header className="hero-bar">
        <div>
          <span className="eyebrow">AI Stems Studio</span>
        </div>
        <div className="hero-stats">
          <div className="hero-stat">
            <span>GPU</span>
            <strong>{systemStatus?.gpuMode ?? "Detectando..."}</strong>
          </div>
          <div className="hero-stat">
            <span>Job</span>
            <strong>{job ? job.phase : systemStatus?.activeJob ? "Activo" : "En espera"}</strong>
          </div>
          <div className="hero-stat accent">
            <span>Modelo</span>
            <strong>{selectedModelDetails?.label ?? "Sin seleccionar"}</strong>
          </div>
        </div>
      </header>

      <section className="hero-grid">
        <UploadConsole
          file={selectedFile}
          models={deferredModels}
          selectedModel={selectedModel}
          onFileSelected={setSelectedFile}
          onModelSelected={setSelectedModel}
          onSubmit={() => void handleSubmit()}
          disabled={Boolean(job && (job.status === "queued" || job.status === "running"))}
          error={error}
        />
        <ProgressConsole job={deferredJob} />
      </section>

      {artifacts && waveform ? (
        <section className="studio-grid">
          <WaveformScrubber
            samples={waveform.samples}
            currentTime={currentTime}
            duration={duration || waveform.duration}
            onSeek={seek}
            isPlaying={isPlaying}
          />

          <section className="panel transport-panel">
            <div className="section-kicker">Transport</div>
            <div className="transport-topline">
              <div>
                <h2>Escucha todos los stems sincronizados</h2>
                <p>{artifacts.stems.length} stems cargados - {formatSeconds(duration || waveform.duration)}</p>
              </div>
              <div className="transport-actions">
                <button
                  className="primary-action"
                  type="button"
                  disabled={!isReady}
                  onClick={() => void (isPlaying ? pause() : play())}
                >
                  {isPlaying ? "Pausar" : "Reproducir mezcla"}
                </button>
              </div>
            </div>
            <div className="transport-readout">
              <span>{formatSeconds(currentTime)}</span>
              <span>{selectedModelDetails?.family}</span>
              <span>{isReady ? "Previews listas" : "Cargando audio..."}</span>
            </div>
          </section>

          <StemMixer
            artifacts={artifacts}
            mixState={mixState}
            isPlaying={isPlaying}
            onToggleMute={toggleMute}
            onToggleSolo={toggleSolo}
          />
        </section>
      ) : (
        <section className="panel empty-state">
          <div className="section-kicker">Output</div>
          <div className="section-heading">
            <h2>Los stems apareceran aqui al terminar el proceso</h2>
            <p>
              Podras reproducirlos superpuestos, saltar por la waveform completa, aislar pistas con
              `solo` y descargar cada stem por separado.
            </p>
          </div>
        </section>
      )}
    </main>
  );
}

export default App;
