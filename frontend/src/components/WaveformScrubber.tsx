import type { MouseEvent } from "react";
import { useEffect, useEffectEvent, useRef } from "react";
import { formatSeconds } from "../lib/format";

type WaveformScrubberProps = {
  samples: number[];
  currentTime: number;
  duration: number;
  onSeek: (time: number) => void;
  isPlaying: boolean;
};

export function WaveformScrubber({
  samples,
  currentTime,
  duration,
  onSeek,
  isPlaying,
}: WaveformScrubberProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const drawWaveform = useEffectEvent(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }
    const context = canvas.getContext("2d");
    if (!context) {
      return;
    }

    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    context.scale(dpr, dpr);

    context.clearRect(0, 0, rect.width, rect.height);
    context.fillStyle = "rgba(12, 16, 23, 0.6)";
    context.fillRect(0, 0, rect.width, rect.height);

    const barWidth = rect.width / Math.max(samples.length, 1);
    samples.forEach((sample, index) => {
      const height = Math.max(6, sample * rect.height * 0.94);
      const x = index * barWidth;
      const y = (rect.height - height) / 2;
      context.fillStyle = "rgba(110, 255, 214, 0.18)";
      context.fillRect(x, y, Math.max(1.2, barWidth - 1), height);
    });

    const ratio = duration > 0 ? currentTime / duration : 0;
    context.fillStyle = isPlaying ? "#ff8f4e" : "#c1d5ff";
    context.fillRect(ratio * rect.width, 0, 2, rect.height);
  });

  useEffect(() => {
    drawWaveform();
    window.addEventListener("resize", drawWaveform);
    return () => window.removeEventListener("resize", drawWaveform);
  }, [drawWaveform, samples, currentTime, duration, isPlaying]);

  function handleClick(event: MouseEvent<HTMLCanvasElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const ratio = (event.clientX - rect.left) / rect.width;
    onSeek(ratio * duration);
  }

  return (
    <section className="panel waveform-panel">
      <div className="section-kicker">Waveform</div>
      <div className="waveform-header">
        <h2>Timeline maestro</h2>
        <span>
          {formatSeconds(currentTime)} / {formatSeconds(duration)}
        </span>
      </div>
      <canvas className="waveform-canvas" ref={canvasRef} onClick={handleClick} />
    </section>
  );
}
