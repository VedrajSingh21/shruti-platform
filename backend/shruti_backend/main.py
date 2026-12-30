"""Local FastAPI application; direct browser writes require exact origin."""

import logging
import tempfile
import threading
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .agent.api import router as agent_router
from .api import router
from .audio_library.api import router as audio_library_router
from .audio_library.media import available as media_available
from .audio_refinement.api import router as audio_refinement_router
from .auth import current_user
from .auth import router as auth_router
from .comparison_lab.api import router as comparison_lab_router
from .config import Settings
from .controls import router as controls_router
from .db import Database, dumps
from .evidence import router as evidence_router
from .editorial_agent.api import router as editorial_agent_router
from .foundation.api import router as shared_router
from .foundation.jobs import Worker as SharedWorker
from .foundation.schema import SCHEMA_VERSION
from .hub import router as hub_router
from .jobs import Worker
from .jobs import router as jobs_router
from .live import router as live_router
from .longform import router as longform_router
from .newsroom.api import router as newsroom_router
from .newsroom.editions import router as editions_router
from .newsroom.ingestion import router as newsroom_ingestion_router
from .newsroom.intelligence import router as intelligence_router
from .projects import router as projects_router
from .research import router as research_router
from .speech_atlas.api import router as speech_atlas_router
from .beta_lab.api import router as beta_lab_router
from .production_exports.api import router as production_exports_router
from .speech_verification.api import router as speech_verification_router
from .studio.api import router as studio_router
from .transcription.api import router as transcription_router
from .voice_anatomy.api import router as voice_anatomy_router
from .voice_profiles.api import router as voice_profiles_router

LOG = logging.getLogger("shruti.http")
UPLOAD_SLOTS = threading.BoundedSemaphore(4)


class RequestBoundary:
    def __init__(self, app, origin, audio_upload_mib=64, hosted=False):
        self.app = app
        self.origin = origin
        self.audio_upload_mib = audio_upload_mib
        self.hosted = hosted

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        request_id = uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        start = time.monotonic()
        spool = None
        upload_slot = False
        if scope["method"] not in ("GET", "HEAD", "OPTIONS"):
            if (
                headers.get(b"origin", b"").decode("latin1") != self.origin
                or headers.get(b"x-shruti-request") != b"1"
            ):
                return await JSONResponse(
                    {
                        "detail": "Same-origin request required.",
                        "error": {
                            "code": "access_denied",
                            "status": 403,
                            "request_id": request_id,
                        },
                    },
                    403,
                    headers={"X-Request-ID": request_id, "Cache-Control": "no-store"},
                )(scope, receive, send)
            # Bound before multipart/JSON parser allocation, including chunked input.
            cap = (
                17 * 1024 * 1024
                if scope["path"] in ("/api/v1/anatomy/inspect", "/api/v1/assets")
                else 65536
            )
            if scope["path"].startswith("/api/v1/transcripts"):
                cap = 2 * 1024 * 1024  # bounded transcript/cue edits
            if scope["path"].startswith("/api/v1/studio/scripts"):
                cap = 256 * 1024  # bounded UTF-8 scripts, including multilingual JSON
            if scope["path"].startswith("/api/v1/newsroom/"):
                cap = (
                    256 * 1024
                )  # bounded multilingual source, edition and claim drafts
            if scope["path"] == "/api/v1/beta-lab/suites":
                cap = 1024 * 1024
            elif scope["path"] == "/api/v1/beta-lab/suites/csv":
                cap = 512 * 1024
            elif scope["path"].startswith("/api/v1/agent/sessions/"):
                cap = 128 * 1024
            document_upload = scope["path"] == "/api/v1/newsroom/imports/documents"
            atlas_upload = scope["path"].startswith("/api/v1/hub/datasets/") and scope["path"].endswith("/metadata")
            if scope["path"].startswith("/api/v1/hub/datasets/") and scope["path"].endswith("/files"):
                cap = 4 * 1024 * 1024  # bounded aggregate transcript and metadata input
            library_upload = scope["path"] in (
                "/api/v1/audio/upload",
                "/api/v1/audio/recordings",
            )
            if library_upload or document_upload or atlas_upload:
                if not current_user(Request(scope)):
                    return await JSONResponse(
                        {
                            "detail": "Sign in to upload private media or documents.",
                            "error": {
                                "code": "authentication_required",
                                "status": 401,
                                "request_id": request_id,
                            },
                        },
                        401,
                        headers={
                            "X-Request-ID": request_id,
                            "Cache-Control": "no-store",
                        },
                    )(scope, receive, send)
                cap = (
                    min(
                        256,
                        self.audio_upload_mib
                        * (10 if scope["path"].endswith("/upload") else 1),
                    )
                    * 1024
                    * 1024
                    + 1024 * 1024
                )
                if document_upload:
                    cap = 8 * 1024 * 1024 + 64 * 1024
                elif atlas_upload:
                    cap = 2 * 1024 * 1024 + 64 * 1024
                if self.hosted:
                    cap = min(cap, 4 * 1024 * 1024)
                length = headers.get(b"content-length", b"")
                if length.isdigit() and len(length) < 20 and int(length) > cap:
                    return await JSONResponse(
                        {
                            "detail": "Request exceeds upload size limit.",
                            "error": {
                                "code": "size_limit",
                                "status": 413,
                                "request_id": request_id,
                            },
                        },
                        413,
                        headers={
                            "X-Request-ID": request_id,
                            "Cache-Control": "no-store",
                        },
                    )(scope, receive, send)
                upload_slot = UPLOAD_SLOTS.acquire(False)
                if not upload_slot:
                    return await JSONResponse(
                        {
                            "detail": "Upload server busy.",
                            "error": {
                                "code": "rate_limited",
                                "status": 429,
                                "request_id": request_id,
                            },
                        },
                        429,
                        headers={
                            "X-Request-ID": request_id,
                            "Cache-Control": "no-store",
                        },
                    )(scope, receive, send)
                try:
                    spool = tempfile.TemporaryFile()
                except OSError:
                    UPLOAD_SLOTS.release()
                    return await JSONResponse(
                        {"detail": "Temporary upload storage unavailable."}, 503
                    )(scope, receive, send)
            chunks = []
            size = 0
            while True:
                try:
                    event = await receive()
                except BaseException:
                    if spool:
                        spool.close()
                    if upload_slot:
                        UPLOAD_SLOTS.release()
                    raise
                if event["type"] == "http.disconnect":
                    if spool:
                        spool.close()
                    if upload_slot:
                        UPLOAD_SLOTS.release()
                    return
                body = event.get("body", b"")
                size += len(body)
                if size > cap:
                    if spool:
                        spool.close()
                    if upload_slot:
                        UPLOAD_SLOTS.release()
                    return await JSONResponse(
                        {
                            "detail": "Request exceeds size limit.",
                            "error": {
                                "code": "size_limit",
                                "status": 413,
                                "request_id": request_id,
                            },
                        },
                        413,
                        headers={
                            "X-Request-ID": request_id,
                            "Cache-Control": "no-store",
                        },
                    )(scope, receive, send)
                if spool:
                    try:
                        spool.write(body)
                    except OSError:
                        spool.close()
                        UPLOAD_SLOTS.release()
                        return await JSONResponse(
                            {"detail": "Temporary upload storage unavailable."}, 503
                        )(scope, receive, send)
                else:
                    chunks.append(body)
                if not event.get("more_body"):
                    break
            stored = b"".join(chunks)
            if spool:
                spool.seek(0)
            remaining = size
            used = False
            original_receive = receive

            async def replay():
                nonlocal used, remaining
                if spool and remaining:
                    data = spool.read(min(65536, remaining))
                    remaining -= len(data)
                    used = True
                    return {
                        "type": "http.request",
                        "body": data,
                        "more_body": remaining > 0,
                    }
                if not used:
                    used = True
                    return {"type": "http.request", "body": stored, "more_body": False}
                return await original_receive()

            receive = replay

        async def safe_send(message):
            if message["type"] == "http.response.start":
                LOG.info(
                    dumps(
                        {
                            "event": "http_response",
                            "request_id": request_id,
                            "method": scope["method"],
                            "status": message["status"],
                            "elapsed_ms": int((time.monotonic() - start) * 1000),
                        }
                    )
                )
                message.setdefault("headers", []).extend(
                    [
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"referrer-policy", b"no-referrer"),
                        (b"x-request-id", request_id.encode()),
                    ]
                )
            await send(message)

        try:
            return await self.app(scope, receive, safe_send)
        finally:
            if spool:
                spool.close()
            if upload_slot:
                UPLOAD_SLOTS.release()


def create_app(settings=None, database_factory=None):
    from dataclasses import replace
    settings = settings or Settings.load()
    if settings.hosted_verified_accounts:
        # This is a separate, explicit invited-account pilot, not a way to
        # upgrade temporary guest identities or enable general paid providers.
        if (not settings.hosted or settings.hosted_public_preview or settings.hosted_guest_code
                or not settings.email_configured or not settings.hosted_verified_email_allowlist):
            raise ValueError("Hosted verified accounts require HTTPS PostgreSQL, configured SMTP/email auth, an explicit email allowlist and disabled guest/preview access.")
    if settings.hosted:
        settings = replace(settings, provider_key="", preview_model="", preview_voice="", preview_voice_two="",
            live_enabled=False, foundation_enabled=False, foundation_free_credits=False, foundation_call_cap=0,
            local_auth=False, email_auth=settings.hosted_verified_accounts, github_id="", github_secret="", google_id="", google_secret="",
            audio_upload_mib=min(3, settings.audio_upload_mib), audio_max_seconds=min(25, settings.audio_max_seconds),
            audio_storage_mib=min(16, settings.audio_storage_mib))
    if database_factory is None:
        if settings.postgres_dsn:
            from .postgres import PostgresDatabase
            database_factory = lambda: PostgresDatabase(settings.postgres_dsn, settings.postgres_schema)
        else:
            database_factory = lambda: Database(settings.database)

    @asynccontextmanager
    async def lifespan(app):
        app.state.db = database_factory()
        if settings.hosted_preview_enabled:
            from .preview_onboarding import cleanup
            cleanup(app.state.db)  # validates the additive private migration before serving
        worker = Worker(app.state.db, onboarding_cleanup=settings.hosted_preview_enabled)
        app.state.worker = worker
        worker.start()
        shared_worker = SharedWorker(app.state.db, settings)
        app.state.shared_worker = shared_worker
        shared_worker.start()
        try:
            yield
        finally:
            shared_worker.close()
            worker.close()

    app = FastAPI(
        title="Shruti private REST API",
        version=str(SCHEMA_VERSION),
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = settings
    app.add_middleware(
        RequestBoundary,
        origin=settings.origin,
        audio_upload_mib=settings.audio_upload_mib,
        hosted=settings.hosted,
    )
    from urllib.parse import urlsplit

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=[
            "localhost",
            "127.0.0.1",
            "[::1]",
            urlsplit(settings.origin).hostname,
        ],
    )
    from .hosted_voice_trial import router as hosted_voice_router
    app.include_router(hosted_voice_router)
    app.include_router(auth_router)
    app.include_router(router)
    app.include_router(live_router)
    app.include_router(research_router)
    app.include_router(hub_router)
    app.include_router(controls_router)
    app.include_router(longform_router)
    app.include_router(projects_router)
    app.include_router(jobs_router)
    app.include_router(voice_profiles_router)
    app.include_router(evidence_router)
    app.include_router(agent_router)
    app.include_router(editorial_agent_router)
    app.include_router(newsroom_router)
    app.include_router(newsroom_ingestion_router)
    app.include_router(editions_router)
    app.include_router(intelligence_router)
    app.include_router(shared_router)
    app.include_router(audio_library_router)
    app.include_router(audio_refinement_router)
    app.include_router(studio_router)
    app.include_router(transcription_router)
    app.include_router(voice_anatomy_router)
    app.include_router(comparison_lab_router)
    app.include_router(speech_verification_router)
    app.include_router(speech_atlas_router)
    app.include_router(beta_lab_router)
    app.include_router(production_exports_router)

    @app.get("/api/v1/ready")
    def ready(request: Request):
        try:
            with request.app.state.db.connect() as c:
                c.execute("SELECT 1").fetchone()
            if (
                not request.app.state.worker.thread.is_alive()
                or not request.app.state.shared_worker.thread.is_alive()
            ):
                return JSONResponse({"status": "unavailable"}, 503)
            decoder = media_available(settings)
            return JSONResponse(
                {
                    "status": "ready" if decoder else "degraded",
                    "database": "ready",
                    "database_engine": getattr(request.app.state.db, "backend", "sqlite"),
                    "local_worker": "ready",
                    "shared_worker": "ready",
                    "media_decoder": "ready" if decoder else "unavailable",
                    "schema_version": SCHEMA_VERSION,
                    "provider_access_verified": False,
                },
                status_code=200 if decoder else 503,
            )
        except Exception:  # noqa: BLE001 - readiness must never expose internals
            return JSONResponse({"status": "unavailable"}, 503)

    def error(request, status, code, detail, headers=None):
        return JSONResponse(
            {
                "detail": detail,
                "error": {
                    "code": code,
                    "status": status,
                    "request_id": getattr(request.state, "request_id", None),
                },
            },
            status_code=status,
            headers=headers,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request, exc):
        return error(
            request,
            exc.status_code,
            {
                400: "invalid_request",
                401: "authentication_required",
                403: "access_denied",
                404: "not_found",
                409: "conflict",
                413: "size_limit",
                415: "unsupported_media",
                422: "invalid_fields",
                429: "rate_limited",
                503: "unavailable",
            }.get(exc.status_code, "http_error"),
            exc.detail if isinstance(exc.detail, str) else "Request failed.",
            exc.headers,
        )

    @app.exception_handler(ValueError)
    async def invalid(request: Request, exc: ValueError):
        return error(request, 400, "invalid_request", str(exc))

    @app.exception_handler(LookupError)
    async def missing(request: Request, exc: LookupError):
        if type(exc) is not LookupError:
            return error(request, 500, "internal_error", "Internal server error.")
        return error(request, 404, "not_found", "Resource not found.")

    @app.exception_handler(RequestValidationError)
    async def validation(request: Request, exc: RequestValidationError):
        return error(request, 422, "invalid_fields", "Invalid request fields.")

    @app.exception_handler(Exception)
    async def internal_error(request, exc):
        LOG.error(
            dumps(
                {
                    "event": "internal_error",
                    "request_id": getattr(request.state, "request_id", None),
                }
            )
        )
        return error(request, 500, "internal_error", "Internal server error.")

    return app


app = create_app()
