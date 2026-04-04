import type { JobArtifacts, StemMixState } from "../lib/types";

type StemMixerProps = {
  artifacts: JobArtifacts;
  mixState: StemMixState;
  isPlaying: boolean;
  onToggleMute: (name: string) => void;
  onToggleSolo: (name: string) => void;
};

export function StemMixer({
  artifacts,
  mixState,
  isPlaying,
  onToggleMute,
  onToggleSolo,
}: StemMixerProps) {
  return (
    <section className="panel mixer-panel">
      <div className="section-kicker">Mixer</div>
      <div className="section-heading compact">
        <h2>Stems listos para escuchar y descargar</h2>
        <a className="download-all" href={artifacts.downloadAllUrl}>
          Descargar todo
        </a>
      </div>

      <div className="stem-list">
        {artifacts.stems.map((stem) => {
          const state = mixState[stem.name] ?? { muted: false, solo: false };
          const isActive = isPlaying && !state.muted;
          return (
            <article className="stem-row" key={stem.name}>
              <div className="stem-nameplate">
                <span className={`stem-led ${isActive ? "is-on" : ""}`} />
                <div>
                  <strong>{stem.name}</strong>
                  <p>{state.solo ? "Solo" : state.muted ? "Silenciado" : "En mezcla"}</p>
                </div>
              </div>

              <div className="stem-actions">
                <button
                  className={`mini-action ${state.muted ? "is-active" : ""}`}
                  type="button"
                  onClick={() => onToggleMute(stem.name)}
                >
                  Mute
                </button>
                <button
                  className={`mini-action ${state.solo ? "is-active alt" : ""}`}
                  type="button"
                  onClick={() => onToggleSolo(stem.name)}
                >
                  Solo
                </button>
                <a className="mini-action download" href={stem.downloadUrl}>
                  Descargar
                </a>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
