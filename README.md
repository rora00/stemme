# StemMe

**Upload a song, get back six isolated stems — vocals, drums, bass, guitar, piano, and everything else — playable and downloadable in the browser.**

StemMe runs [Demucs `htdemucs_6s`](https://github.com/facebookresearch/demucs) behind a FastAPI backend and a Next.js multitrack player. Separate once, cache forever: identical tracks are deduplicated by content fingerprint so the (expensive) ML inference never runs twice on the same audio.

```
"I want the isolated vocals + drums from this song."
        │
        ▼
  upload or search  →  separate once  →  stream stems instantly, forever
```

## Table of contents

- [Features](#features)
- [Tech stack](#tech-stack)
- [Architecture](#architecture)
- [Project structure](#project-structure)
- [Getting started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Quick start: full stack](#quick-start-full-stack)
  - [Frontend only, no backend](#frontend-only-no-backend)
  - [Configuration](#configuration)
- [Troubleshooting](#troubleshooting)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [Authors](#authors)
- [License](#license)

## Features

| | |
|---|---|
| 🎚️ **6-stem separation** | Vocals, drums, bass, guitar, piano, other — via Demucs `htdemucs_6s` |
| 🔁 **Separate once, serve forever** | Content-fingerprint dedup means a track is never re-processed |
| 🎧 **In-browser multitrack player** | Per-stem mute/solo/volume, synced playback, waveform scrubbing |
| ⬇️ **Per-stem download** | Grab any isolated stem as a WAV |
| 🧪 **Runs with zero external services** | SQLite + local disk storage + an in-process worker thread out of the box — no Postgres, Redis, or object store required for local dev |
| 🔌 **Swappable infrastructure** | Storage (local / S3-compatible) and the job queue (in-process thread / Redis+RQ) are both config-flag switches, not code changes |

## Tech stack

| Layer | Choice |
|---|---|
| ML model | PyTorch + [Demucs](https://github.com/facebookresearch/demucs) `htdemucs_6s` |
| Backend API | FastAPI + SQLAlchemy |
| Database | Postgres (Supabase) in production, SQLite file for local dev |
| Object storage | S3-compatible (Supabase Storage / Cloudflare R2) in production, local disk for dev |
| Job queue | Redis + RQ in production, an in-process daemon thread for dev |
| Frontend | Next.js 14 (App Router) + TypeScript + Tailwind CSS |
| Playback | [wavesurfer.js](https://wavesurfer.xyz/) |

## Architecture

```
Browser  ──HTTP──▶  FastAPI  ──cache-aside──▶  Redis*
                       │
                       ├──enqueue──▶  Queue*  ──▶  Worker  ──▶  Demucs (PyTorch)
                       │                                          │
                       └──metadata──▶  Postgres/SQLite            └──▶  Object storage
                                                                          (local disk / S3)
```
<sub>*Redis and the queue are only used when `STEMME_REDIS_URL` is set — see [Configuration](#configuration).</sub>

Two request paths drive the whole design:

- **Fast path** (stems already exist): the API reads the cached manifest and returns signed URLs — no GPU/CPU inference touched.
- **Slow path** (first time seeing this track): the API enqueues a `SeparationJob`, a worker runs Demucs, uploads six stems, and marks the song `ready`. The UI polls (or subscribes to SSE) for progress.

The full design rationale, data model, and API contract are documented in [`docs/system-design/`](docs/system-design/README.md) — see [Documentation](#documentation) below.

## Project structure

```
backend/            FastAPI app, domain models, ML separator, worker (see backend/README.md)
backend/samples/     Bundled demo recording seeded into the starter library
frontend/           Next.js app (see frontend/README.md)
docs/system-design/  Architecture, data model, API contract, roadmap
backend-phases/      Phased implementation notes for the backend build-out
dev.sh               One-command launcher for backend + frontend together
```

## Getting started

### Prerequisites

| Tool | Version | Needed for |
|---|---|---|
| [Python](https://www.python.org/) | **3.10 – 3.12** (3.12 recommended) | Backend + the separation model |
| [Node.js](https://nodejs.org/) | 18.17+ (20 LTS recommended) | Frontend |
| Disk space | ~1.5 GB | PyTorch (~1 GB), `node_modules` (~330 MB), model weights (~50 MB) |

- **Stick to 3.10 – 3.12.** Python 3.13+ is untested, and PyTorch has no wheels for it on some platforms (e.g. Intel Macs). If your default `python3` is older than 3.10 or is 3.13+, install a supported one (e.g. `brew install python@3.12`) and use `python3.12` in place of `python3` below.
- A bash shell is required for `dev.sh`. It was tested on macOS; on Windows use WSL.
- No database, Redis, or object-storage account is needed — everything runs locally.

### Quick start: full stack

This is the default path: a real backend running real Demucs separation behind the real UI. **It's the only mode that turns your own songs into stems.**

```bash
python3 --version     # must say 3.10, 3.11 or 3.12 — see Prerequisites if not
node --version        # must be 18.17 or newer

git clone https://github.com/rora00/stemme.git
cd stemme

# 1. Backend (one-time). [worker] pulls in PyTorch + Demucs — a big download.
cd backend
python3 -m venv .venv
./.venv/bin/pip install -e '.[dev,worker]'
cd ..

# 2. Frontend (one-time)
cd frontend
npm install
cd ..

# 3. Run both
./dev.sh
```

`dev.sh` seeds a tiny starter library on first run, then starts:

- Backend — **http://localhost:8000**
- Frontend — **http://localhost:3000** (pointed at the real backend)

Press `Ctrl+C` to stop both.

**Then, in the browser at http://localhost:3000:**

1. Click **Upload a song** and choose your own track (MP3, WAV, FLAC, M4A or OGG, up to 50 MB).
2. Preview it, then press **Split This**.
3. Wait for the progress bar. The very first separation is the slowest: it downloads the ~50 MB model weights once and loads PyTorch cold. After that, time is roughly proportional to song length — on an older Intel MacBook CPU the 75-second demo took about 3 minutes the first time and about 1½ minutes after (a GPU is much faster).
4. Play the six stems together — mute, solo, and set the volume of each — and use the download button on a track to save that stem as a WAV (e.g. `My Song - vocals.wav`).

Your stems are also plain files on disk at `backend/media/stems/<song-id>/` (`vocals.wav`, `drums.wav`, `bass.wav`, `guitar.wav`, `piano.wav`, `other.wav`).

**Want something to try first?** The starter library has two songs:

- **Demo track** — a real 75-second recording, not yet separated. Open it and press **Split This** to see what real separation sounds like.
- **Neon Skyline** — a short synthetic sample that is already "separated", so you can explore the player instantly. Its stems are generated tones, not real separation output.

### Frontend only, no backend

If you just want a look at the UI without installing Python or any ML dependencies, the frontend ships with an in-browser mock API:

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:3000**. Everything runs against fixture data and *simulated* jobs, so **no real separation happens and your uploads are not processed** — use the full-stack quick start above for that.

### Configuration

Local dev needs no configuration out of the box. Set things up further only if you need to:

| I want to... | Do this |
|---|---|
| Just run it locally (default) | Nothing — SQLite, local disk storage, and an in-process worker are used automatically |
| Point a standalone frontend at a real backend | Set `NEXT_PUBLIC_API_MODE=real` — see [`frontend/README.md`](frontend/README.md#mock-vs-real-backend) (`./dev.sh` already does this for you) |
| Connect real Postgres, Redis, or S3-compatible storage | Copy `backend/.env.example` to `backend/.env` and fill in credentials — see [`backend/README.md`](backend/README.md) |
| Start over with a clean library | `rm -rf backend/media backend/stemme_dev.db backend/.seeded`, then re-run `./dev.sh` |

## Troubleshooting

**Setup**

- **`pip install` fails with `setup.py not found` or `requires a different Python`** — your `python3` is older than 3.10. Delete the venv and recreate it with a supported interpreter: `rm -rf .venv && python3.12 -m venv .venv`, then run the `pip install` again.
- **`No matching distribution found for torch`** — your Python is probably too new (3.13+) for PyTorch on your platform. Use Python 3.10–3.12.
- **`dev.sh` says `backend not set up` / `frontend deps missing`** — run the one-time setup steps above; the message shows the exact command.
- **`dev.sh` seems stuck on `checking the ML stack`** — on the very first run, importing PyTorch cold takes up to a minute; later runs start in seconds.
- **`dev.sh` prints `⚠ the ML stack … is not usable`** — the app still starts, but separation will fail. Run the `fix:` command it prints: `cd backend && ./.venv/bin/pip install -e '.[dev,worker]'`. If the last line says `Numpy is not available`, you have NumPy 2.x with an older PyTorch; the same command pins `numpy<2`, or run `./.venv/bin/pip install 'numpy<2'`.
- **Port already in use (`8000` or `3000`)** — something else is running there. Find it with `lsof -i :8000` (or `:3000`) and stop it, or edit the ports in `dev.sh`.

**Using the app**

- **Separation is slow** — expected on CPU (see the timing above); the very first job also downloads the model weights. Progress is shown in the UI.
- **A song shows "Separation failed"** — the UI only says it failed; the reason is the last line of the traceback printed in the terminal running `dev.sh`. Common causes are a missing/broken ML install (see above) or a file that isn't really audio. **Retry** starts a fresh job.
- **Upload rejected** — the file must be audio (MP3, WAV, FLAC, M4A or OGG) and at most 50 MB.
- **The library shows old or synthetic songs I didn't add** — it was seeded by an older version. Start over with the clean-library command in [Configuration](#configuration).
- **More backend and ML detail** — see [`backend/README.md`](backend/README.md).

## Documentation

- [`docs/system-design/`](docs/system-design/README.md) — the design source of truth: architecture, model choice, inference pipeline, storage/cache layers, data model, API contract, UI design, and roadmap
- [`backend/README.md`](backend/README.md) — backend-specific notes
- [`frontend/README.md`](frontend/README.md) — frontend-specific notes
- [`backend-phases/`](backend-phases/README.md) — phased implementation log for the backend build-out

## Contributing

Interested in working on StemMe itself, rather than just running it? Here's a dev-oriented setup.

**Run the backend standalone**, with autoreload and interactive API docs:

```bash
cd backend
python3 -m venv .venv
./.venv/bin/pip install -e '.[dev,worker]'
./.venv/bin/uvicorn stemme.main:app --reload --port 8000
```

Swagger UI is then at **http://localhost:8000/docs**; smoke-test the API directly with:

```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/songs -F "file=@/path/to/song.wav;type=audio/wav"
curl -X POST http://localhost:8000/songs/<songId>/separate
curl http://localhost:8000/jobs/<jobId>
```

**Useful scripts:**

| Backend (`cd backend`) | What |
|---|---|
| `./.venv/bin/pytest` | Run the test suite |
| `./.venv/bin/python scripts/seed_demo.py` | Seed the demo library |

| Frontend (`cd frontend`) | What |
|---|---|
| `npm run typecheck` | `tsc --noEmit` |
| `npm run lint` | Next.js lint |
| `npm run gen:samples` | Regenerate placeholder stem audio used by the mock API |

**Before opening a PR:**

1. Fork the repo and create a branch off `main` (`fix/...`, `feat/...`).
2. Keep backend and frontend changes in separate commits where practical.
3. Run `./.venv/bin/pytest` (backend) and `npm run typecheck && npm run lint` (frontend).
4. Open a pull request describing what changed, why, and how you verified it.

## Authors

- [Rohit Ravi](https://github.com/rora00)
- [Shehab Hassani](https://github.com/AreedAdmin)

## License

MIT — see [`LICENSE`](LICENSE).
