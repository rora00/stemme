"""Stem downloads must be served as attachments.

The UI and the audio live on different origins, where browsers ignore the HTML
`download` attribute — so without a server-sent Content-Disposition the Download
button navigates away from the app to the raw WAV instead of saving a file.
"""
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from stemme.db import get_sessionmaker, init_db
from stemme.main import app
from stemme.seed import seed
from stemme.storage import get_storage
from stemme.storage.disposition import content_disposition

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def _seeded():
    init_db()
    db = get_sessionmaker()()
    try:
        seed(db)
    finally:
        db.close()


def test_content_disposition_is_attachment_with_filename():
    value = content_disposition("My Song - vocals.wav")
    assert value.startswith("attachment;")
    assert 'filename="My Song - vocals.wav"' in value


def test_content_disposition_strips_header_injection_and_paths():
    value = content_disposition('evil"\r\nX-Injected: 1/../name.wav')
    assert "\r" not in value and "\n" not in value
    assert value.count('"') == 2  # only the delimiting quotes survive
    assert "/" not in value and "\\" not in value


def test_content_disposition_handles_non_ascii_titles():
    value = content_disposition("Café del Mar - bass.wav")
    assert 'filename="Caf del Mar - bass.wav"' in value  # ASCII fallback
    assert "filename*=UTF-8''Caf%C3%A9%20del%20Mar%20-%20bass.wav" in value


def test_song_stems_expose_attachment_download_urls():
    song = client.get("/songs/neon-skyline").json()
    for stem in song["stems"]:
        # Playback URL stays plain (wavesurfer streams it); only the download URL
        # asks for an attachment, and it carries a readable filename.
        assert "download=" not in stem["url"]
        assert "download=" in stem["downloadUrl"]
        assert unquote(stem["downloadUrl"]).endswith(f"Neon Skyline - {stem['type']}.wav")


def test_media_served_as_attachment_only_when_download_requested():
    get_storage().put_bytes("stems/dl-test/vocals.wav", b"RIFFfake", "audio/wav")

    plain = client.get("/media/stems/dl-test/vocals.wav")
    assert plain.status_code == 200
    assert "content-disposition" not in plain.headers

    dl = client.get("/media/stems/dl-test/vocals.wav", params={"download": "Song - vocals.wav"})
    assert dl.status_code == 200
    assert dl.content == b"RIFFfake"
    assert dl.headers["content-disposition"].startswith("attachment;")
    assert 'filename="Song - vocals.wav"' in dl.headers["content-disposition"]


def test_s3_presigned_download_url_requests_attachment():
    """Presigning is offline, so fake credentials are enough to inspect the URL."""
    from stemme.config import Settings
    from stemme.storage.s3_storage import S3Storage

    storage = S3Storage(
        Settings(
            storage_endpoint_url="https://example.invalid/storage/v1/s3",
            storage_access_key_id="test-key",
            storage_secret_access_key="test-secret",
        )
    )
    plain = storage.signed_url("stems/x/vocals.wav")
    dl = storage.signed_url("stems/x/vocals.wav", download_name="Song - vocals.wav")
    assert "response-content-disposition" not in plain
    assert "response-content-disposition=attachment" in unquote(dl)
