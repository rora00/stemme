"""FastAPI application factory.

We build the app inside `create_app()` rather than at module top level so it can
be constructed with different config in tests, and so wiring (routers, middleware)
lives in one obvious place. `app` is the ASGI entrypoint used by uvicorn:

    uvicorn stemme.main:app --reload
"""
import os
from contextlib import asynccontextmanager
from urllib.parse import parse_qs

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from stemme import db
from stemme.api.routers import health, jobs, songs
from stemme.config import get_settings
from stemme.storage.disposition import content_disposition


class MediaFiles(StaticFiles):
    """StaticFiles that serves `?download=<name>` as an attachment.

    LocalStorage's stem download URLs carry that param; browsers ignore the HTML
    `download` attribute across origins (UI :3000 vs API :8000), so the server must
    send Content-Disposition itself or the click just navigates to the raw WAV.
    """

    def file_response(self, full_path, stat_result, scope, status_code=200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        name = parse_qs(scope.get("query_string", b"").decode()).get("download")
        if name:
            response.headers["Content-Disposition"] = content_disposition(name[0])
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Dev convenience: auto-create the SQLite schema on boot. In prod, Postgres
    # is owned by migrations/0001_init.sql, so we don't create_all there.
    if db.is_sqlite():
        db.init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.api_title,
        version=settings.api_version,
        lifespan=lifespan,
        summary="6-stem audio separation API. Implements the contract in "
        "frontend/lib/api/client.ts. See docs/10-backend-implementation-plan.md.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
    )

    # Serve local audio (dev LocalStorage) at /media. CORS middleware applies here
    # too, so the browser/wavesurfer can fetch stems cross-origin from the UI.
    os.makedirs(settings.media_dir, exist_ok=True)
    app.mount("/media", MediaFiles(directory=settings.media_dir), name="media")

    app.include_router(health.router)
    app.include_router(songs.router)
    app.include_router(jobs.router)
    return app


app = create_app()
