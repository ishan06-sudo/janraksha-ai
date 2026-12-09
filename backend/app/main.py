import json
import logging
import os 
import re
import secrets
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI, Header, HTTPException, Path, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import RequestResponseEndpoint
from starlette.requests import ClientDisconnect

from .alerts import SOURCE, Sachet
from .config import Settings
from .decision import analyze, packet
from .demo import DEMOS, demo_result
from .gemini import AIProvider, Gemini
from .models import ActionPacket, Answer, Feed, Guidance, Result, Submission
from .security import COOKIE, SESSION_SECONDS, Sessions
from .store import FirestoreStore, SQLiteStore, Store
from .workflow import DB_FAILURES, Workflow, bounded_json, ready_result

LOG = logging.getLogger("uvicorn.error")
MAX_BODY = 8_600_000
ReportID = Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]


async def intake(request: Request) -> Submission:
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Submit a JSON incident report.")
    length = request.headers.get("content-length")
    if length and (not length.isdecimal() or len(length) > 8 or int(length) > MAX_BODY):
        raise HTTPException(413, "The report exceeds the upload limit.")
    body = bytearray()
    try:
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_BODY:
                raise HTTPException(413, "The report exceeds the upload limit.")
            body.extend(chunk)
        return bounded_json(bytes(body))
    except (ValueError, ValidationError, RecursionError, ClientDisconnect):
        raise HTTPException(422, "Check the report fields, attachment sizes, and analysis consent.") from None


def create_app(
    settings: Settings | None = None, store: Store | None = None, provider: AIProvider | None = None,
    alert_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    cfg = settings or Settings.from_env()
    public_deployment = (
        cfg.production
        or os.getenv("VERCEL_ENV") in ("production", "preview")
    )
    repository: Store = store or (
        FirestoreStore(cfg.project, cfg.database) if cfg.store == "firestore" else SQLiteStore(cfg.local_db)
    )
    sessions = Sessions(cfg.session_secret)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        live_ai = Gemini(cfg.gemini_key, cfg.model) if cfg.gemini_key and provider is None else None
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(5, connect=4), follow_redirects=False, trust_env=False, transport=alert_transport,
            headers={"User-Agent": "Janraksha-AI/0.1 (+public warning reader)"},
        ) as http:
            alerts = Sachet(cfg.live_alerts, http)
            app.state.flow = Workflow(cfg, repository, sessions, alerts, provider or live_ai)
            try:
                yield
            finally:
                if live_ai:
                    await live_ai.close()

    app = FastAPI(
        title="JANRAKSHA AI", version="0.1.0", lifespan=lifespan,
        docs_url=None if public_deployment else "/api/docs", redoc_url=None,
        openapi_url=None if public_deployment else "/api/openapi.json",
    )

    def error(request: Request, status: int, detail: str) -> JSONResponse:
        return JSONResponse(
            status_code=status, content={
                "error": {"code": f"HTTP_{status}", "message": detail}, "request_id": request.state.request_id,
            },
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        response = error(request, exc.status_code, str(exc.detail))
        response.headers.update(exc.headers or {})
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, _: RequestValidationError) -> JSONResponse:
        return error(request, 422, "The request parameters are invalid.")

    @app.middleware("http")
    async def protect(request: Request, call_next: RequestResponseEndpoint) -> Response:
        start = time.monotonic()
        request.state.request_id = secrets.token_hex(8)
        try:
            response = await call_next(request)
        except DB_FAILURES:
            response = error(request, 503, "Report storage is temporarily unavailable. Emergency guidance still works.")
        except Exception:
            LOG.error(json.dumps({"event": "request_failed", "request_id": request.state.request_id}))
            response = error(request, 500, "The request could not be completed.")
        response.headers.update({
            "X-Request-ID": request.state.request_id,
            "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer", "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; "
                                        "img-src 'self' blob:; media-src 'self' blob:; font-src 'self'; connect-src 'self'; "
                                        "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        })
        if public_deployment:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.url.path.startswith("/api/") or request.url.path == "/":
            response.headers["Cache-Control"] = "no-store"
        route = request.scope.get("route")
        LOG.info(json.dumps({
            "request_id": request.state.request_id, "method": request.method,
            "route": getattr(route, "path", "static_or_missing"), "status": response.status_code,
            "duration_ms": round((time.monotonic() - start) * 1000),
        }))
        return response

    @app.get("/health/live")
    async def live() -> dict[str, str]:
        return {"status": "live"}

    @app.get("/health/ready")
    async def ready() -> dict[str, str]:
        await run_in_threadpool(repository.ready)
        return {"status": "ready"}

    @app.get("/api/v1/session")
    async def session(request: Request, response: Response) -> dict[str, str]:
        cookie = request.cookies.get(COOKIE, "")
        access = sessions.parse(cookie)
        if access is None:
            cookie = sessions.create()
            access = sessions.parse(cookie)
            assert access is not None
            response.set_cookie(COOKIE, cookie, max_age=SESSION_SECONDS, httponly=True,
                                secure=public_deployment, samesite="strict")
        return {"csrf": access.csrf}

    @app.get("/api/v1/system/status")
    async def status(request: Request) -> dict[str, str | None]:
        flow: Workflow = request.app.state.flow
        return {
            "gemini": "configured" if flow.ai else "unconfigured",
            "model": flow.ai.model if flow.ai else None,
            "official_source": "NDMA SACHET", "source_url": SOURCE,
            "feed": "not checked" if flow.alerts.snapshot.checked_at is None and cfg.live_alerts
                    and not flow.alerts.next_check else flow.alerts.snapshot.state,
            "operator": "simulation only",
        }

    @app.get("/api/v1/official-alerts")
    async def official_alerts(request: Request) -> Feed:
        flow: Workflow = request.app.state.flow
        return await flow.alerts.get()

    async def submit(
        request: Request, key: str, mode: Literal["incident", "forward"],
        identifier: str | None = None, version: int | None = None, retry: bool = False, additional: bool = False,
    ) -> Result:
        access = sessions.require(request, mutation=True)
        if not re.fullmatch(r"[0-9a-zA-Z-]{16,80}", key):
            raise HTTPException(422, "A submission key is required.")
        flow: Workflow = request.app.state.flow
        return await flow.submit(access, key, mode, await intake(request), identifier, version, retry, additional)

    @app.post("/api/v1/incidents/analyze")
    async def create(request: Request, key: Annotated[str, Header(alias="Idempotency-Key")]) -> Result:
        return await submit(request, key, "incident")

    @app.post("/api/v1/incidents/triage")
    async def triage(request: Request) -> list[Guidance]:
        sessions.require(request, mutation=True)
        source = await intake(request)
        if source.image or source.audio:
            raise HTTPException(422, "Initial safety triage accepts text only.")
        view = analyze("preview", 1, datetime.now(UTC), "incident", source, None, None,
                       Feed(state="not_applicable", checked_at=None, alerts=[]))
        return view.checklist

    @app.post("/api/v1/misinformation/check")
    async def check(request: Request, key: Annotated[str, Header(alias="Idempotency-Key")]) -> Result:
        return await submit(request, key, "forward")

    @app.get("/api/v1/incidents/{identifier}")
    async def get_incident(request: Request, identifier: ReportID) -> Result:
        flow: Workflow = request.app.state.flow
        return ready_result(await run_in_threadpool(flow.owned, sessions.require(request), identifier))

    async def replace(
        request: Request, identifier: str, key: str, version: int, retry: bool, additional: bool = False,
    ) -> Result:
        access = sessions.require(request, mutation=True)
        flow: Workflow = request.app.state.flow
        record = await run_in_threadpool(flow.owned, access, identifier)
        current = ready_result(record)
        if current.mode == "simulation" or (additional and current.mode != "incident"):
            raise HTTPException(404, "Report not found.")
        return await submit(request, key, current.mode, identifier, version, retry, additional)

    @app.post("/api/v1/incidents/{identifier}/clarifications")
    async def clarify(
        request: Request, identifier: ReportID, key: Annotated[str, Header(alias="Idempotency-Key")],
        version: Annotated[int, Header(alias="If-Match", ge=1)],
    ) -> Result:
        return await replace(request, identifier, key, version, False)

    @app.post("/api/v1/incidents/{identifier}/retry")
    async def retry(
        request: Request, identifier: ReportID, key: Annotated[str, Header(alias="Idempotency-Key")],
        version: Annotated[int, Header(alias="If-Match", ge=1)],
    ) -> Result:
        return await replace(request, identifier, key, version, True)

    @app.post("/api/v1/incidents/{identifier}/answers")
    async def answer(
        request: Request, identifier: ReportID, version: Annotated[int, Header(alias="If-Match", ge=1)],
    ) -> Result:
        access = sessions.require(request, mutation=True)
        try:
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > 2048:
                    raise HTTPException(413, "That clarification is too long.")
                body.extend(chunk)
            value = Answer.model_validate_json(bytes(body))
        except (ValueError, ClientDisconnect):
            raise HTTPException(422, "Enter a valid clarification.") from None
        flow: Workflow = request.app.state.flow
        return await run_in_threadpool(flow.answer, access, identifier, version, value)

    @app.post("/api/v1/incidents/{identifier}/updates")
    async def update_incident(
        request: Request, identifier: ReportID, key: Annotated[str, Header(alias="Idempotency-Key")],
        version: Annotated[int, Header(alias="If-Match", ge=1)],
    ) -> Result:
        return await replace(request, identifier, key, version, retry=False, additional=True)

    @app.get("/api/v1/incidents/{identifier}/action-packet")
    async def action_packet(request: Request, identifier: ReportID) -> ActionPacket:
        return packet(await get_incident(request, identifier))

    @app.delete("/api/v1/incidents/{identifier}", status_code=204)
    async def delete(request: Request, identifier: ReportID) -> Response:
        flow: Workflow = request.app.state.flow
        await run_in_threadpool(flow.remove, sessions.require(request, mutation=True), identifier)
        return Response(status_code=204)

    @app.get("/api/v1/demo/scenarios")
    async def scenarios() -> list[dict[str, str]]:
        return [{"id": id_, "title": title, "text": sample} for id_, (title, sample) in DEMOS.items()]

    @app.get("/api/v1/demo/scenarios/{scenario_id}")
    async def scenario(scenario_id: str, outage: bool = False) -> Result:
        return demo_result(scenario_id, outage)

    @app.get("/api/v1/demo/scenarios/{scenario_id}/action-packet")
    async def demo_packet(scenario_id: str, outage: bool = False) -> ActionPacket:
        return packet(demo_result(scenario_id, outage))

    @app.api_route("/api/v1/operator/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    async def operator_disabled(path: str) -> None:
        raise HTTPException(403, "Live operator access is disabled. Use the isolated synthetic workspace.")

    if cfg.static.is_dir():
        app.mount("/", StaticFiles(directory=cfg.static, html=True), name="frontend")
    return app
