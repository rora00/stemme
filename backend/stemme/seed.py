"""Demo seed data: a tiny starter library so a first-time user sees something.

Two songs:
  - `neon-skyline` — a 12 s synthetic sample that is already separated, so the
    multitrack player can be explored instantly (its "stems" are synthetic tones,
    not real separation output).
  - `demo-track` — a real recording (samples/demo.wav) that is NOT separated yet:
    press "Split This" to run actual Demucs separation on it. Its fingerprint is
    the SHA-256 of the file, so uploading the same file later dedups to this entry.

`seed(session)` inserts rows only. Placing the actual audio into storage is done
by scripts/seed_demo.py (for LocalStorage dev) — separated because tests only need
the DB rows, not the bytes.
"""
import hashlib
import wave
from pathlib import Path

from stemme.repositories.tables import SongRow, StemRow

SAMPLE_DURATION_SEC = 12.0
STEMS = ("vocals", "drums", "bass", "guitar", "piano", "other")

# backend/samples/demo.wav — the real, not-yet-separated demo recording.
DEMO_FILE = Path(__file__).resolve().parent.parent / "samples" / "demo.wav"
DEMO_ID = "demo-track"

# (id, title, artist) — synthetic and already separated.
READY = [
    ("neon-skyline", "Neon Skyline", "Midnight Atlas"),
]
# (id, title, artist) — not separated yet; the user triggers it with "Split This".
UNSEPARATED = [
    (DEMO_ID, "Demo track", None),
]


def source_key(song_id: str) -> str:
    return f"sources/{song_id}.wav"


def stem_key(song_id: str, stem: str) -> str:
    return f"stems/{song_id}/{stem}.wav"


def _demo_fingerprint_and_duration() -> tuple[str, float]:
    # Same fingerprint as services.ingestion.fingerprint (SHA-256 of the bytes), so
    # an identical upload is recognised as this song instead of creating a copy.
    fingerprint = hashlib.sha256(DEMO_FILE.read_bytes()).hexdigest()
    with wave.open(str(DEMO_FILE)) as w:
        return fingerprint, w.getnframes() / w.getframerate()


def seed(session) -> int:
    """Insert demo songs (idempotent). Returns the number of new songs added."""
    added = 0
    for sid, title, artist in READY:
        if session.get(SongRow, sid):
            continue
        session.add(
            SongRow(
                id=sid,
                title=title,
                artist=artist,
                duration_sec=SAMPLE_DURATION_SEC,
                sample_rate=44100,
                fingerprint=f"seed:{sid}",
                source_key=source_key(sid),
                source="library",
                status="ready",
            )
        )
        for st in STEMS:
            session.add(
                StemRow(
                    id=f"{sid}-{st}",
                    song_id=sid,
                    stem_type=st,
                    storage_key=stem_key(sid, st),
                    format="wav",
                    sample_rate=44100,
                )
            )
        added += 1

    for sid, title, artist in UNSEPARATED:
        if session.get(SongRow, sid):
            continue
        fingerprint, duration = _demo_fingerprint_and_duration()
        session.add(
            SongRow(
                id=sid,
                title=title,
                artist=artist,
                duration_sec=duration,
                sample_rate=44100,
                fingerprint=fingerprint,
                source_key=source_key(sid),
                source="library",
                status="queued",
            )
        )
        added += 1

    session.commit()
    return added
