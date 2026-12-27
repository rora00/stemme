"""Upload decoding: libsndfile first, PyAV fallback for formats it can't read (M4A)."""
import numpy as np
import pytest

pytest.importorskip("soundfile")
pytest.importorskip("av")

import soundfile as sf  # noqa: E402

from stemme.ml import separator  # noqa: E402


def _write_wav(path, seconds=1.0, sr=22050, channels=2):
    t = np.arange(int(seconds * sr)) / sr
    tone = (0.3 * np.sin(2 * np.pi * 440 * t)).astype("float32")
    data = np.stack([tone] * channels, axis=1) if channels > 1 else tone[:, None]
    sf.write(path, data, sr)
    return data, sr


def test_read_audio_uses_libsndfile_when_it_can(tmp_path, monkeypatch):
    path = tmp_path / "a.wav"
    _, sr = _write_wav(path)
    monkeypatch.setattr(
        separator, "_read_audio_av", lambda p: pytest.fail("fallback should not run")
    )
    data, got_sr = separator.read_audio(path)
    assert got_sr == sr and data.shape == (sr, 2) and data.dtype == np.float32


def test_read_audio_falls_back_to_pyav_when_libsndfile_rejects(tmp_path, monkeypatch):
    path = tmp_path / "a.wav"
    ref, sr = _write_wav(path)

    def reject(*args, **kwargs):
        raise sf.LibsndfileError(1, "Format not recognised.")

    monkeypatch.setattr(sf, "read", reject)
    data, got_sr = separator.read_audio(path)
    assert got_sr == sr
    assert data.dtype == np.float32 and data.shape == ref.shape
    assert np.allclose(data, ref, atol=1e-3)


def test_pyav_decoder_makes_mono_stereo(tmp_path):
    path = tmp_path / "mono.wav"
    _write_wav(path, channels=1)
    data, _ = separator._read_audio_av(path)
    assert data.ndim == 2 and data.shape[1] == 2
    assert np.allclose(data[:, 0], data[:, 1])


def test_pyav_decoder_rejects_non_audio(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("not audio at all")
    with pytest.raises(Exception):
        separator._read_audio_av(path)
