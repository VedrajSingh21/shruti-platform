"""Local FastAPI application; direct browser writes require exact origin."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .agent.api import router as agent_router
from .api import router
from .auth import router as auth_router
from .config import Settings
from .controls import router as controls_router
from .db import Database
from .hub import router as hub_router
from .live import router as live_router
from .longform import router as longform_router
from .research import router as research_router
from .projects import router as projects_router
from .jobs import router as jobs_router, Worker
from .evidence import router as evidence_router
from .newsroom.api import router as newsroom_router


class RequestBoundary:
    def __init__(self, app, origin):
        self.app = app
        self.origin = origin

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        if scope["method"] not in ("GET", "HEAD", "OPTIONS"):
            if (
                headers.get(b"origin", b"").decode("latin1") != self.origin
                or headers.get(b"x-shruti-request") != b"1"
            ):
                return await JSONResponse(
                    {"detail": "Same-origin request required."}, 403
                )(scope, receive, send)
            # Bound before multipart/JSON parser allocation, including chunked input.
            cap = (
                17 * 1024 * 1024
                if scope["path"] == "/api/v1/anatomy/inspect"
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
                        {"detail": "Request exceeds size limit."}, 413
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
                message.setdefault("headers", []).extend(
                    [
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"referrer-policy", b"no-referrer"),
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
        try:
            yield
        finally:
            worker.close()

    app = FastAPI(
        title="Shruti private REST API",
        version="6",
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

    @app.get("/api/v1/ready")
    def ready(request: Request):
        try:
            with request.app.state.db.connect() as c:
                c.execute("SELECT 1").fetchone()
            if not request.app.state.worker.thread.is_alive():
                return JSONResponse({"status": "unavailable"}, 503)
            return {"status": "ready", "database": "ready", "local_worker": "ready"}
        except Exception:
            return JSONResponse({"status": "unavailable"}, 503)

    @app.exception_handler(ValueError)
    async def invalid(request: Request, exc: ValueError):
        return JSONResponse({"detail": str(exc)}, 400)

    @app.exception_handler(LookupError)
    async def missing(request: Request, exc: LookupError):
        if type(exc) is not LookupError:
            return JSONResponse({"detail": "Internal server error."}, 500)
        return JSONResponse({"detail": "Resource not found."}, 404)

    @app.exception_handler(RequestValidationError)
    async def validation(request: Request, exc: RequestValidationError):
        return JSONResponse({"detail": "Invalid request fields."}, 422)

    return app


app = create_app()
