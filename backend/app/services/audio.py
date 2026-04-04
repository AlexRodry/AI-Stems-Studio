from __future__ import annotations

import audioop
import json
import subprocess
import wave
from pathlib import Path


def run_ffmpeg(*args: str) -> None:
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ffmpeg no pudo completar el procesamiento.")


def normalize_input(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        "-i",
        str(source),
        "-ac",
        "2",
        "-ar",
        "44100",
        "-c:a",
        "pcm_s16le",
        str(destination),
    )


def create_preview(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        "-i",
        str(source),
        "-vn",
        "-codec:a",
        "libmp3lame",
        "-b:a",
        "192k",
        str(destination),
    )


def create_waveform(source: Path, destination: Path, samples: int = 720) -> None:
    peaks: list[float] = []
    with wave.open(str(source), "rb") as wav_file:
        frame_count = wav_file.getnframes()
        frame_rate = wav_file.getframerate()
        sample_width = wav_file.getsampwidth()
        bucket_size = max(1, frame_count // samples)

        while True:
            chunk = wav_file.readframes(bucket_size)
            if not chunk:
                break
            peak = audioop.max(chunk, sample_width)
            max_value = float(2 ** (8 * sample_width - 1))
            peaks.append(round(peak / max_value, 4))

    payload = {
        "samples": peaks,
        "duration": round(frame_count / frame_rate, 4),
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload), encoding="utf-8")


def load_wav_tensor(source: Path) -> tuple[torch.Tensor, int]:
    import numpy as np
    import torch

    with wave.open(str(source), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_width = wav_file.getsampwidth()
        sample_rate = wav_file.getframerate()
        frame_count = wav_file.getnframes()
        frames = wav_file.readframes(frame_count)

    if sample_width != 2:
        raise RuntimeError("Solo se admite WAV PCM 16-bit en el pipeline interno.")

    samples = np.frombuffer(frames, dtype=np.int16).reshape(-1, channels)
    tensor = torch.from_numpy(samples.copy()).to(torch.float32).transpose(0, 1) / 32768.0
    return tensor, sample_rate


def write_wav_tensor(destination: Path, audio: torch.Tensor, sample_rate: int) -> None:
    import torch

    destination.parent.mkdir(parents=True, exist_ok=True)
    channels_first = audio.detach().cpu().clamp(-1, 1)
    pcm = (channels_first * 32767.0).to(torch.int16).transpose(0, 1).contiguous().numpy()

    with wave.open(str(destination), "wb") as wav_file:
        wav_file.setnchannels(channels_first.shape[0])
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm.tobytes())
