"""Build a safe `Content-Disposition: attachment` header value.

Why this exists: the UI (localhost:3000) and the audio (localhost:8000, or an S3
host) are different origins, and browsers ignore the HTML `download` attribute on
cross-origin links. Without this header, clicking "Download" navigates the tab to
the raw WAV instead of saving a file. The server has to say "attachment".
"""
import re
from urllib.parse import quote

_UNSAFE = re.compile(r'[\x00-\x1f\x7f/\\"]')


def content_disposition(filename: str) -> str:
    """`attachment` header for `filename`, safe against header injection.

    Emits both a plain ASCII `filename=` (old clients) and an RFC 6266
    `filename*=` (non-ASCII titles such as "Café del Mar").
    """
    cleaned = _UNSAFE.sub("", filename).strip() or "download"
    ascii_name = cleaned.encode("ascii", "ignore").decode().strip() or "download"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(cleaned)}"
