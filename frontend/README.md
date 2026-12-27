# StemMe — Frontend

Next.js 14 (App Router) + TypeScript + Tailwind UI for StemMe. It can run against
the real FastAPI backend (real separation — the normal way, via `../dev.sh`; see the
[root README](../README.md#quick-start-full-stack)) or **fully against a mock API** with
no backend, which is handy for UI work: search, upload, *simulated* separation
progress and the multitrack player all work, but nothing is actually separated.
Switching is a single env flag.

## Quick start (mock API, no backend)

For real stems from your own songs, use the [full-stack quick start](../README.md#quick-start-full-stack) instead.

```bash
cd frontend
npm install
npm run gen:samples   # generate placeholder stem audio into public/samples (Python 3)
npm run dev           # http://localhost:3000
```

> `gen:samples` is only needed once (the committed repo may already include the
> generated WAVs). It synthesises six short, distinct-sounding stems so the player
> actually plays and each track shows a different waveform.

## Mock vs real backend

Configured via `.env.local` (see `.env.local.example`):

| `NEXT_PUBLIC_API_MODE` | Behavior |
|------------------------|----------|
| `mock` (default) | In-browser `MockApiClient` — fixtures, simulated jobs, bundled audio |
| `real` | `RealApiClient` against the FastAPI backend (`NEXT_PUBLIC_API_BASE_URL`, default `http://localhost:8000`) — what `../dev.sh` uses |

The UI only ever calls `getApiClient()` (`lib/api/index.ts`); no component knows
which implementation is active.

## Architecture

```
app/                       Routes (App Router)
  layout.tsx               Shell: header + page container  [foundation]
  page.tsx                 Home / search
  upload/page.tsx          Upload & ingest
  songs/[id]/page.tsx      Processing → Stem player
components/
  ui/                      Design-system primitives (Button, Slider, ...) [foundation]
  layout/                  Header                                          [foundation]
  home/  upload/  player/  processing/   Feature components
lib/
  types.ts                 API/domain types (mirror docs/06, docs/07)      [foundation]
  stems.ts                 Per-stem labels, colors, experimental flags     [foundation]
  api/                     ApiClient interface + mock + real stub          [foundation]
  hooks/                   Data hooks (useSearch, useSong, useJobProgress…) [foundation]
  format.ts, cn.ts         Utilities                                       [foundation]
scripts/gen_samples.py     Placeholder-audio generator
public/samples/*.wav       Generated demo stems
```

The contract this UI codes against is documented in [`../docs/system-design`](../docs/system-design/README.md) — notably
the API layer and UI design docs. `lib/api/real.ts` implements `ApiClient` against the
FastAPI backend; `lib/api/mock.ts` is the in-browser stand-in.

## Scripts

| Command | What |
|---------|------|
| `npm run dev` | Dev server |
| `npm run build` / `npm start` | Production build / serve |
| `npm run typecheck` | `tsc --noEmit` |
| `npm run lint` | Next lint |
| `npm run gen:samples` | Regenerate placeholder stem audio |
