import type { JobStatus } from "../lib/types";

type ProgressConsoleProps = {
  job: JobStatus | null;
};

export function ProgressConsole({ job }: ProgressConsoleProps) {
  if (!job) {
    return (
      <section className="panel progress-panel is-idle">
        <div className="section-kicker">Engine</div>
        <div className="section-heading">
          <h2>Pipeline listo para recibir audio</h2>
          <p>Cuando cargues una pista veras aqui el progreso real del job y cada fase del procesamiento.</p>
        </div>
      </section>
    );
  }

  return (
    <section className="panel progress-panel">
      <div className="section-kicker">Pipeline</div>
      <div className="section-heading compact">
        <h2>{job.phase}</h2>
        <p>
          Archivo: <strong>{job.fileName}</strong> · Modelo: <strong>{job.model}</strong>
        </p>
      </div>

      <div className="meter-shell" aria-hidden="true">
        <div className="meter-fill" style={{ width: `${job.progress}%` }} />
      </div>

      <div className="phase-row">
        {job.phases.map((phase) => (
          <div key={phase.key} className={`phase-chip phase-${phase.status}`}>
            <span>{phase.label}</span>
          </div>
        ))}
      </div>

      {job.error ? <p className="error-copy">{job.error}</p> : null}
    </section>
  );
}
