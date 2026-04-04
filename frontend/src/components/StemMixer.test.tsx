import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { StemMixer } from "./StemMixer";
import type { JobArtifacts, StemMixState } from "../lib/types";

const artifacts: JobArtifacts = {
  jobId: "job-1",
  masterPreviewUrl: "/master.mp3",
  waveformUrl: "/waveform",
  downloadAllUrl: "/download/all",
  stems: [
    { name: "vocals", previewUrl: "/vocals.mp3", downloadUrl: "/vocals.wav" },
    { name: "drums", previewUrl: "/drums.mp3", downloadUrl: "/drums.wav" },
  ],
};

const mixState: StemMixState = {
  vocals: { muted: false, solo: false },
  drums: { muted: true, solo: false },
};

describe("StemMixer", () => {
  it("renders rows and dispatches actions", () => {
    const onToggleMute = vi.fn();
    const onToggleSolo = vi.fn();

    render(
      <StemMixer
        artifacts={artifacts}
        mixState={mixState}
        isPlaying={true}
        onToggleMute={onToggleMute}
        onToggleSolo={onToggleSolo}
      />,
    );

    expect(screen.getByText("Descargar todo")).toHaveAttribute("href", "/download/all");

    fireEvent.click(screen.getAllByText("Mute")[0]);
    fireEvent.click(screen.getAllByText("Solo")[1]);

    expect(onToggleMute).toHaveBeenCalledWith("vocals");
    expect(onToggleSolo).toHaveBeenCalledWith("drums");
  });
});
