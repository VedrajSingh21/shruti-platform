"""Local FastAPI application; direct browser writes require exact origin."""

import logging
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
from .auth import router as auth_router
from .config import Settings
from .controls import router as controls_router
from .db import Database, dumps
from .evidence import router as evidence_router
from .foundation.api import router as shared_router
from .foundation.jobs import Worker as SharedWorker
from .hub import router as hub_router
from .jobs import Worker
from .jobs import router as jobs_router
from .live import router as live_router
from .longform import router as longform_router
from .newsroom.api import router as newsroom_router
from .projects import router as projects_router
from .research import router as research_router

LOG = logging.getLogger("shruti.http")


class RequestBoundary:
    def __init__(self, app, origin):
        self.app = app
        self.origin = origin

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        request_id = uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        start = time.monotonic()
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
            chunks = []
            size = 0
            while True:
                event = await receive()
                if event["type"] == "http.disconnect":
                    return
                body = event.get("body", b"")
                size += len(body)
                if size > cap:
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
                chunks.append(body)
                if not event.get("more_body"):
                    break
            stored = b"".join(chunks)
            used = False
            original_receive = receive

            async def replay():
                nonlocal used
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

        return await self.app(scope, receive, safe_send)


def create_app(settings=None):
    settings = settings or Settings.load()

    @asynccontextmanager
    async def lifespan(app):
        app.state.db = Database(settings.database)
        worker = Worker(app.state.db)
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
        version="7",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = settings
    app.add_middleware(RequestBoundary, origin=settings.origin)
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
    app.include_router(auth_router)
    app.include_router(router)
    app.include_router(live_router)
    app.include_router(research_router)
    app.include_router(hub_router)
    app.include_router(controls_router)
    app.include_router(longform_router)
    app.include_router(projects_router)
    app.include_router(jobs_router)
    app.include_router(evidence_router)
    app.include_router(agent_router)
    app.include_router(newsroom_router)
    app.include_router(shared_router)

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
            return {
                "status": "ready",
                "database": "ready",
                "local_worker": "ready",
                "shared_worker": "ready",
            }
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
