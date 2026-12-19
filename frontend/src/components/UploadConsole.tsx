import type { ChangeEvent, DragEvent } from "react";
import type { ModelOption } from "../lib/types";

type UploadConsoleProps = {
  file: File | null;
  models: ModelOption[];
  selectedModel: string;
  onFileSelected: (file: File | null) => void;
  onModelSelected: (modelId: string) => void;
  onSubmit: () => void;
  disabled: boolean;
  error: string | null;
};

const ACCEPTED_TYPES = ".m4a,.flac,.mp3,.aif,.aiff,.wav";

export function UploadConsole({
  file,
  models,
  selectedModel,
  onFileSelected,
  onModelSelected,
  onSubmit,
  disabled,
  error,
}: UploadConsoleProps) {
  function handleFileInput(event: ChangeEvent<HTMLInputElement>) {
    onFileSelected(event.target.files?.[0] ?? null);
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    onFileSelected(event.dataTransfer.files?.[0] ?? null);
  }

  function handleDragOver(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
  }

  return (
    <section className="panel upload-panel">
      <div className="section-kicker">Ingest</div>
      <div className="section-heading">
        <h2>Arrastra la cancion y lanza Demucs con la RTX</h2>
        <p>
          El audio se normaliza, se separa en GPU y vuelve como un set de stems listo para escuchar,
          silenciar y descargar.
        </p>
      </div>

      <label className="dropzone" onDragOver={handleDragOver} onDrop={handleDrop}>
        <input accept={ACCEPTED_TYPES} className="hidden-input" type="file" onChange={handleFileInput} />
        <span className="dropzone-eyebrow">Drag and drop</span>
        <strong>{file ? file.name : "Suelta aqui tu pista o haz click para elegirla"}</strong>
        <span className="dropzone-meta">Formatos: M4A, FLAC, MP3, AIF y WAV</span>
      </label>

      <div className="model-strip-wrap">
        <div className="model-strip">
          {models.map((model) => (
            <button
              key={model.id}
              className={`model-card ${model.id === selectedModel ? "is-selected" : ""}`}
              type="button"
              onClick={() => onModelSelected(model.id)}
            >
              <span className="model-chip">{model.family}</span>
              <strong>{model.label}</strong>
              <p>{model.description}</p>
              <div className="model-meta">
                <span>{model.sources} stems</span>
                <span>{model.sizeMb} MB</span>
              </div>
            </button>
          ))}
        </div>
      </div>

      <div className="upload-footer">
        <div className="status-stack">
          <span className="status-pill">{file ? "Archivo listo" : "Esperando audio"}</span>
          {error ? <span className="status-pill is-error">{error}</span> : null}
        </div>
        <button className="primary-action" type="button" disabled={!file || disabled} onClick={onSubmit}>
          {disabled ? "Procesando..." : "Separar stems"}
        </button>
      </div>
    </section>
  );
}
