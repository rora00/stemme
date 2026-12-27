"""Phase 2: the read path returns the seeded library with playable URLs."""
import pytest
from fastapi.testclient import TestClient

from stemme.db import get_sessionmaker, init_db
from stemme.main import app
from stemme.seed import seed

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def _seeded():
    init_db()
    db = get_sessionmaker()()
    try:
        seed(db)
    finally:
        db.close()


def test_recent_lists_songs_with_preview_urls():
    res = client.get("/songs/recent")
    assert res.status_code == 200
    items = res.json()
    assert len(items) >= 1
    item = items[0]
    # camelCase contract + preview url present for every song.
    assert {"songId", "title", "artist", "hasStems", "originalUrl"} <= set(item)
    assert item["originalUrl"].startswith("http")


def test_search_matches_title():
    res = client.get("/songs/search", params={"q": "neon"})
    assert res.status_code == 200
    ids = [r["songId"] for r in res.json()]
    assert "neon-skyline" in ids


def test_get_ready_song_has_six_stems_with_urls():
    res = client.get("/songs/neon-skyline")
    assert res.status_code == 200
    song = res.json()
    assert song["status"] == "ready"
    assert song["durationSec"] == 12.0
    assert song["originalUrl"].endswith("/media/sources/neon-skyline.wav")
    assert len(song["stems"]) == 6
    types = {s["type"] for s in song["stems"]}
    assert types == {"vocals", "drums", "bass", "guitar", "piano", "other"}
    for stem in song["stems"]:
        assert stem["url"].startswith("http") and "/media/stems/neon-skyline/" in stem["url"]


def test_unseparated_song_has_no_stems_but_has_preview():
    res = client.get("/songs/demo-track")
    assert res.status_code == 200
    song = res.json()
    assert song["status"] == "queued"
    assert song["stems"] == []
    assert song["originalUrl"].endswith("/media/sources/demo-track.wav")
    assert 75 < song["durationSec"] < 76  # read from the real demo recording


def test_unknown_song_404():
    assert client.get("/songs/does-not-exist").status_code == 404


def test_stems_endpoint_matches_get_song():
    a = client.get("/songs/neon-skyline").json()
    b = client.get("/songs/neon-skyline/stems").json()
    assert a == b


def test_uploading_the_bundled_demo_dedups_to_the_seeded_song():
    """The seeded demo is fingerprinted like an upload, so re-uploading the same
    file lands on the existing library entry instead of creating a duplicate."""
    from stemme.seed import DEMO_FILE, DEMO_ID

    res = client.post(
        "/songs", files={"file": ("demo.wav", DEMO_FILE.read_bytes(), "audio/wav")}
    )
    assert res.status_code == 202
    body = res.json()
    assert body["deduped"] is True
    assert body["songId"] == DEMO_ID


def test_seed_is_idempotent():
    db = get_sessionmaker()()
    try:
        assert seed(db) == 0
    finally:
        db.close()
