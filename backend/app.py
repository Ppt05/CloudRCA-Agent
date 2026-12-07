"""Authenticated loopback investigation API; live telemetry adapters are separate."""

from contextlib import asynccontextmanager
import json
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from backend.config import Settings, load_settings
from backend.database import Database
from backend.schemas import IncidentInput, SnapshotAnalysisInput
from backend.auth import LoginInput
from shared.json_input import reject_constant, unique_object


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else load_settings()
    database = Database(settings) if settings.database_url is not None else None

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            if database is not None:
                database.engine.dispose()

    app = FastAPI(title="CloudRCA snapshot API", debug=False, lifespan=lifespan)
    failed_logins = {}

    @app.middleware("http")
    async def strict_json(request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if origin and origin not in {str(request.base_url).rstrip("/"), "http://127.0.0.1:3000", "http://localhost:3000"}:
                return JSONResponse(status_code=403, content={"detail": "Origin rejected"})
        public = {"/api/health", "/api/auth/login"}
        if settings.require_auth and request.url.path.startswith("/api/") and request.url.path not in public:
            if database is None:
                return JSONResponse(status_code=503, content={"detail": "Local PostgreSQL is not configured"})
            try:
                user = database.session_user(request.cookies.get("cloudrca_session", ""))
            except SQLAlchemyError:
                return JSONResponse(status_code=503, content={"detail": "Database unavailable"})
            if user is None:
                return JSONResponse(status_code=401, content={"detail": "Sign in required"})
            request.state.user = user
        media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        is_json = not media_type or media_type == "application/json" or (media_type.startswith("application/") and media_type.endswith("+json"))
        if request.method == "POST" and is_json:
            try:
                body = await request.body()
                if len(body) > 10_000_000:
                    return JSONResponse(status_code=413, content={"detail": "Snapshot exceeds 10 MB"})
                json.loads(body, object_pairs_hook=unique_object, parse_constant=reject_constant)
            except (ValueError, UnicodeError):
                return JSONResponse(status_code=422, content={"detail": "Invalid JSON input; duplicate keys/nonfinite values are rejected"})
        return await call_next(request)

    def db():
        if database is None:
            raise HTTPException(503, "Local PostgreSQL is not configured")
        return database

    @app.post("/api/auth/login")
    def login(payload: LoginInput, request: Request, response: Response):
        import time
        host = request.client.host if request.client else "local"
        attempts = [t for t in failed_logins.get(host, []) if time.monotonic() - t < 60]
        if len(attempts) >= 5:
            raise HTTPException(429, "Too many sign-in attempts; retry in a minute")
        token = db().login(payload.email, payload.password.get_secret_value())
        if token is None:
            failed_logins[host] = attempts + [time.monotonic()]
            raise HTTPException(401, "Invalid sign-in")
        failed_logins.pop(host, None)
        response.set_cookie("cloudrca_session", token, httponly=True, samesite="strict", secure=request.url.scheme == "https", max_age=28800)
        return {"email": payload.email}

    @app.get("/api/auth/me")
    def me(request: Request):
        return {"email": getattr(request.state, "user", "local-test")}

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response):
        db().logout(request.cookies.get("cloudrca_session", ""))
        response.delete_cookie("cloudrca_session")
        return {"signed_out": True}

    @app.get("/api/demo/snapshot")
    def demo_snapshot():
        from scripts.demo_request import demo_request
        return demo_request().model_dump(mode="json", by_alias=True)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, error):
        return JSONResponse(status_code=422, content={"detail": [
            {"loc": list(item["loc"]), "type": item["type"]} for item in error.errors()
        ]})

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request, error):
        return JSONResponse(status_code=503, content={"detail": "Local PostgreSQL unavailable; credentials and raw errors withheld"})

    @app.get("/api/health")
    def health():
        try:
            healthy = database is not None and database.healthy()
        except SQLAlchemyError:
            healthy = False
        return {"status": "ok" if healthy else "degraded", "database": "reachable" if healthy else "unavailable",
                "configuration": settings.presence(), "analysis": "snapshot_b1", "llm_used": False}

    @app.post("/api/incidents", status_code=201)
    def create_incident(payload: IncidentInput):
        return db().create_incident(payload.description, payload.service)

    @app.get("/api/incidents")
    def incidents():
        return db().list_incidents()

    @app.post("/api/incidents/{incident_id}/investigations", status_code=202)
    def enqueue(incident_id: UUID, payload: SnapshotAnalysisInput):
        try:
            result = db().enqueue(incident_id, payload.model_dump(mode="json", by_alias=True))
        except ValueError:
            raise HTTPException(409, "Incident already has an active investigation") from None
        if result is None:
            raise HTTPException(404, "Incident not found")
        return result

    @app.get("/api/investigations/{investigation_id}")
    def investigation(investigation_id: UUID):
        result = db().investigation(investigation_id)
        if result is None:
            raise HTTPException(404, "Investigation not found")
        return result

    @app.get("/api/incidents/{incident_id}/investigations")
    def incident_investigations(incident_id: UUID):
        return db().incident_investigations(incident_id)

    @app.post("/api/investigations/{investigation_id}/cancel")
    def cancel(investigation_id: UUID):
        result = db().cancel(investigation_id)
        if result is None:
            raise HTTPException(404, "Investigation not found")
        return result

    @app.get("/api/investigations/{investigation_id}/report")
    def report(investigation_id: UUID):
        result = db().report(investigation_id)
        if result is None:
            raise HTTPException(404, "Report not available")
        return result

    @app.get("/api/investigations/{investigation_id}/events")
    def events(investigation_id: UUID):
        if db().investigation(investigation_id) is None:
            raise HTTPException(404, "Investigation not found")
        return db().events(investigation_id)

    @app.get("/api/investigations/{investigation_id}/correlation")
    def correlation(investigation_id: UUID):
        result = db().result(investigation_id)
        if result is None:
            raise HTTPException(404, "Correlation result not available")
        return result

    @app.get("/api/evidence/{evidence_id:path}")
    def evidence(evidence_id: str, investigation_id: UUID):
        result = db().evidence(investigation_id, evidence_id)
        if result is None:
            raise HTTPException(404, "Evidence not found in this investigation")
        return result

    return app
