#!/usr/bin/env python3
"""Seed the database + storage with the demo songs (see stemme/seed.py).

Storage-agnostic: uploads the repo's sample audio (frontend/public/samples + backend/samples)
through the active storage adapter — local disk when STEMME_STORAGE_BACKEND=local,
or the Supabase/R2 bucket otherwise — then inserts the matching rows. Run once for
local dev, or after switching storage backends to populate the new target.

    python scripts/seed_demo.py
"""
from pathlib import Path

from stemme.config import get_settings
from stemme.db import get_sessionmaker, init_db, is_sqlite
from stemme.seed import DEMO_FILE, DEMO_ID, READY, STEMS, UNSEPARATED, seed, source_key, stem_key
from stemme.storage import get_storage

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SAMPLES = REPO_ROOT / "frontend" / "public" / "samples"


def main() -> None:
    settings = get_settings()
    if is_sqlite():
        init_db()  # dev convenience; Postgres schema comes from migrations

    storage = get_storage()
    backend = "local" if settings.storage_is_local else settings.storage_backend
    print(f"uploading sample audio via storage backend: {backend} …")

    for sid, _, _ in READY + UNSEPARATED:
        # The demo track is a real recording; everything else is the synthetic mix.
        src = DEMO_FILE if sid == DEMO_ID else SAMPLES / "mix.wav"
        storage.put_bytes(source_key(sid), src.read_bytes(), "audio/wav")
    for sid, _, _ in READY:
        for st in STEMS:
            storage.put_bytes(stem_key(sid, st), (SAMPLES / f"{st}.wav").read_bytes(), "audio/wav")

    db = get_sessionmaker()()
    try:
        added = seed(db)
    finally:
        db.close()
    print(f"seeded {added} new songs; demo audio now in '{backend}' storage")


if __name__ == "__main__":
    main()
