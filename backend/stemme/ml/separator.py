"""StemSeparator — production wrapper around Demucs htdemucs_6s.

This is the spike (backend/scripts/spike_separate.py) promoted to a reusable
service: load the model once, separate audio into six stems. Decoding uses
soundfile (+ PyAV for M4A) and resampling uses torchaudio.functional (no
audio-backend dependency), matching the spike. torch/demucs are imported lazily so
importing this module is cheap; the heavy import only happens when a separator is
actually constructed.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


def read_audio(path: str | Path) -> tuple[np.ndarray, int]:
    """Decode any supported upload to ``(samples, channels)`` float32 + sample rate.

    libsndfile (soundfile) handles WAV/FLAC/OGG/MP3 but cannot read M4A/AAC — the
    format iTunes and Voice Memos produce — so anything it rejects falls back to
    PyAV (a bundled ffmpeg). Both are lazy imports, like torch/demucs.
    """
    import soundfile as sf

    try:
        return sf.read(str(path), dtype="float32", always_2d=True)
    except sf.LibsndfileError:
        return _read_audio_av(path)


def _read_audio_av(path: str | Path) -> tuple[np.ndarray, int]:
    import av

    with av.open(str(path)) as container:
        if not container.streams.audio:
            raise RuntimeError(f"no audio stream found in {Path(path).name}")
        # Keep the native rate; just normalise to interleaved float32 stereo
        # (downmixes surround, duplicates mono — separate() expects 1-2 channels).
        resampler = av.AudioResampler(format="flt", layout="stereo")
        chunks, rate = [], None
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                rate = out.sample_rate
                chunks.append(out.to_ndarray().reshape(-1, 2))
        for out in resampler.resample(None):  # flush
            rate = out.sample_rate
            chunks.append(out.to_ndarray().reshape(-1, 2))
    if not chunks or rate is None:
        raise RuntimeError(f"could not decode any audio from {Path(path).name}")
    return np.concatenate(chunks), rate


@dataclass
class SeparationResult:
    sample_rate: int
    # name -> waveform shaped (samples, channels), ready for soundfile.write
    stems: dict[str, np.ndarray]


class StemSeparator:
    def __init__(self, model_name: str = "htdemucs_6s", device: str | None = None):
        import torch
        from demucs.pretrained import get_model

        self._torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model = get_model(model_name).to(self.device).eval()
        self.sample_rate: int = self.model.samplerate
        self.sources: list[str] = list(self.model.sources)

    def separate(self, audio_path: str | Path) -> SeparationResult:
        import torchaudio
        from demucs.apply import apply_model

        torch = self._torch
        data, sr = read_audio(audio_path)  # (samples, ch)
        wav = torch.from_numpy(data.T).contiguous()  # (channels, samples)
        if wav.shape[0] == 1:
            wav = wav.repeat(2, 1)
        elif wav.shape[0] > 2:
            wav = wav[:2]
        if sr != self.sample_rate:
            wav = torchaudio.functional.resample(wav, sr, self.sample_rate)

        ref = wav.mean(0)
        wav = (wav - ref.mean()) / (ref.std() + 1e-8)

        with torch.inference_mode():
            out = apply_model(
                self.model,
                wav[None].to(self.device),
                device=self.device,
                overlap=0.25,
                progress=False,
            )[0]
        out = out * ref.std() + ref.mean()

        stems = {
            name: out[i].cpu().numpy().T  # -> (samples, channels)
            for i, name in enumerate(self.sources)
        }
        return SeparationResult(sample_rate=self.sample_rate, stems=stems)
