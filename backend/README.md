# StemMe — Backend

FastAPI + SQLAlchemy backend for StemMe: upload a song, separate it into six stems
with Demucs `htdemucs_6s`, serve the stems. It implements the API contract the
frontend codes against (`frontend/lib/api/client.ts`). Design rationale and the phased
build log live in [`../docs/system-design/`](../docs/system-design/README.md) and
[`../backend-phases/`](../backend-phases/README.md).

Most people should start from the [root README](../README.md#quick-start-full-stack),
which runs this backend and the frontend together with `./dev.sh`.

## Run it standalone

Needs Python **3.10 – 3.12**.

```bash
cd backend
python3 -m venv .venv                         # or python3.12 -m venv .venv
./.venv/bin/pip install -e '.[dev,worker]'    # [worker] = PyTorch + Demucs + audio decoders (~1 GB)
./.venv/bin/python scripts/seed_demo.py       # optional: starter library
./.venv/bin/uvicorn stemme.main:app --reload --port 8000
```

Interactive API docs: **http://localhost:8000/docs**. Health check: `curl localhost:8000/health`.

| Extra | Installs | Needed for |
|---|---|---|
| *(base)* | FastAPI, SQLAlchemy, boto3, redis client | The API itself |
| `dev` | pytest, httpx | Tests |
| `worker` | demucs, PyTorch, soundfile, PyAV, rq, `numpy<2` | Actually separating songs |

Without `[worker]` the API runs and serves the seeded library, but **separation jobs fail**
(the job is marked `failed` with the import error).

## Zero-config dev defaults

With no `.env`, the app uses a local SQLite file (`stemme_dev.db`), local disk storage
(`media/`, served at `/media`), and an in-process thread as the job queue. Copy
`.env.example` to `.env` to switch any of these to Postgres, Redis + RQ, or S3-compatible storage.

## Uploads and formats

MP3, WAV, FLAC, M4A, OGG, up to 50 MB. WAV/FLAC/OGG/MP3 are decoded with libsndfile
(`soundfile`); anything it can't read (notably **M4A/AAC**) falls back to PyAV's bundled ffmpeg.
Identical files (SHA-256) are deduplicated, so a track is only ever separated once.

Stems are written to `media/stems/<song-id>/{vocals,drums,bass,guitar,piano,other}.wav`.
Stem *download* URLs are served as attachments (`Content-Disposition`), so the browser saves
a file instead of navigating to it; the playback URLs are plain.

## Tests

```bash
./.venv/bin/pytest
```

Tests run against a throwaway SQLite DB and media dir; they don't need the model or a GPU.

## Troubleshooting

- **`pip install` fails with `setup.py not found` / `requires a different Python`** — `python3` is older than 3.10. Recreate the venv with `python3.12`.
- **Job fails with `Numpy is not available`** — NumPy 2.x with an older PyTorch. `./.venv/bin/pip install 'numpy<2'` (re-running the `pip install -e` above also fixes it).
- **Job fails with `No module named 'demucs'`** — installed without the `worker` extra; re-run the `pip install -e '.[dev,worker]'` above.
- **First separation is slow** — it downloads the ~50 MB model weights once and runs on CPU unless CUDA is available.

## Model spike (optional)

`scripts/spike_separate.py` runs Demucs directly on a file, without the API — useful for
checking the model/hardware in isolation:

```bash
./.venv/bin/pip install -r requirements-spike.txt
./.venv/bin/python scripts/spike_separate.py [path/to/song.wav]   # default: the repo's synthetic mix
```

Output goes to `spike_output/` (gitignored). `--device cpu` forces CPU (default: cuda → mps → cpu).
