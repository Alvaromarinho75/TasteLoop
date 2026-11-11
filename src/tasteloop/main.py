"""Same-origin anonymous session API. Importing this module does not open storage."""

import hmac
import json
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from tasteloop.catalog_store import CatalogStore
from tasteloop.database import Database, DatabaseConfig
from tasteloop.http_security import HttpSettings, RateLimits
from tasteloop.recommendations import (
    InvalidRecommendation,
    PopularityFiles,
    RecommendationRequest,
    RecommendationResponse,
    RecommendationService,
)
from tasteloop.sessions import SessionStore, SessionUnavailable, utc_now


class HealthResponse(BaseModel):
    status: Literal["ok"]


class SessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    persona_id: str = Field(strict=True, min_length=1, max_length=128, pattern=r"^[a-z][a-z0-9-]*$")


def _error(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _csrf(settings: HttpSettings, session_id: str) -> str:
    return hmac.new(
        settings.csrf_secret, b"TasteLoop CSRF v1:" + session_id.encode("ascii"), sha256
    ).hexdigest()


def _cookie(request: Request, name: str) -> str | None:
    values = []
    for header in request.headers.getlist("cookie"):
        for pair in header.split(";"):
            key, separator, value = pair.strip().partition("=")
            if key == name:
                values.append(value if separator else "")
    if len(values) > 1:
        raise SessionUnavailable("session unavailable")
    return values[0] if values else None


def create_app(
    *,
    settings: HttpSettings | None = None,
    database_config: DatabaseConfig | None = None,
    clock: Callable[[], datetime] = utc_now,
    popularity_directory: Path | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        configured = settings if settings is not None else HttpSettings.from_environment()
        db = Database(database_config or DatabaseConfig.from_environment())
        try:
            # Explicit provisioning/migration remains a maintenance operation.
            catalog = await run_in_threadpool(CatalogStore(db).load, configured.snapshot_id)
            app.state.settings = configured
            app.state.personas = frozenset(persona.id for persona in catalog.personas)
            app.state.store = SessionStore(db, clock=clock)
            app.state.recommendations = RecommendationService(
                app.state.store, PopularityFiles(popularity_directory)
            )
            app.state.limits = RateLimits()
            yield
        finally:
            await run_in_threadpool(db.close)

    app = FastAPI(title="TasteLoop", version="0.1.0", lifespan=lifespan, redirect_slashes=False)

    @app.middleware("http")
    async def protect_private_api(request: Request, call_next):
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        configured = request.app.state.settings

        async def guarded():
            origins = request.headers.getlist("origin")
            mutable = request.method not in {"GET", "HEAD", "OPTIONS"}
            if (mutable or origins) and origins != [configured.origin]:
                return _error(403, "Origin rejected")
            if (
                request.headers.getlist("host") != [configured.authority]
                or request.url.scheme != configured.origin.split(":", 1)[0]
            ):
                return _error(400, "Request origin mismatch")
            session_route = request.url.path == "/api/session" and request.method in {
                "GET",
                "POST",
                "DELETE",
            }
            recommendation_route = (
                request.url.path == "/api/recommendations" and request.method == "POST"
            )
            if not (session_route or recommendation_route):
                return await call_next(request)
            token = _cookie(request, configured.cookie_name)
            store = request.app.state.store
            session = None
            if token is not None:
                session = await run_in_threadpool(store.authenticate, token)
                digest = sha256(token.encode("ascii")).hexdigest()
                if not request.app.state.limits.allow(
                    "session:" + digest, configured.requests_per_minute
                ):
                    return _error(429, "Rate limit exceeded")
            elif not (session_route and request.method == "POST"):
                raise SessionUnavailable("session unavailable")
            if mutable and session is not None:
                supplied = request.headers.getlist("x-csrf-token")
                expected = _csrf(configured, session.id)
                if (
                    len(supplied) != 1
                    or len(supplied[0]) != 64
                    or not supplied[0].isascii()
                    or not hmac.compare_digest(supplied[0], expected)
                ):
                    return _error(403, "CSRF rejected")
            if session_route and request.method == "POST" and session is not None:
                return _error(409, "Session already exists")
            if request.query_params:
                return _error(422, "Query parameters are not accepted")
            if request.method == "POST":
                types = request.headers.getlist("content-type")
                if (
                    len(types) != 1
                    or types[0].split(";", 1)[0].strip().lower() != "application/json"
                ):
                    return _error(415, "application/json required")
                if session_route:
                    peer = request.client.host if request.client else "unknown"
                    if not request.app.state.limits.allow(
                        "create:" + peer, configured.creations_per_minute
                    ):
                        return _error(429, "Rate limit exceeded")
            request.state.session_token = token
            return await call_next(request)

        try:
            response = await guarded()
        except SessionUnavailable:
            response = _error(401, "Session unavailable")
        except Exception:
            # Do not rethrow private SQL parameters or request values into server logs.
            response = _error(500, "Internal server error")
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
                "Vary": "Cookie, Origin",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "X-Frame-Options": "DENY",
                "Content-Security-Policy": (
                    "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
                ),
            }
        )
        if response.status_code == 429:
            response.headers["Retry-After"] = "60"
        return response

    def summary(store, token, configured):
        session = store.authenticate(token)
        return {
            "expires_at": session.expires_at.isoformat(),
            "profile": store.read_profile(token).model_dump(mode="json"),
            "csrf_token": _csrf(configured, session.id),
        }

    @app.get("/api/session")
    def get_session(request: Request):
        return summary(
            request.app.state.store, request.state.session_token, request.app.state.settings
        )

    @app.post("/api/session")
    async def post_session(request: Request):
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > 4096:
                return _error(413, "Request body too large")
            data.extend(chunk)
        try:
            body = SessionCreate.model_validate_json(bytes(data))
        except (ValidationError, ValueError):
            return _error(422, "Invalid session request")
        store = request.app.state.store
        configured = request.app.state.settings
        if body.persona_id not in request.app.state.personas:
            return _error(422, "Unknown catalog persona")
        created = await run_in_threadpool(store.create, configured.snapshot_id, body.persona_id)
        result = await run_in_threadpool(summary, store, created.token, configured)
        response = JSONResponse(result, status_code=201)
        response.set_cookie(
            configured.cookie_name,
            created.token,
            max_age=86400,
            expires=created.session.expires_at,
            path="/",
            secure=configured.secure_cookie,
            httponly=True,
            samesite="strict",
        )
        return response

    @app.delete("/api/session", status_code=204)
    def delete_session(request: Request):
        configured = request.app.state.settings
        request.app.state.store.delete(request.state.session_token)
        response = Response(status_code=204)
        response.delete_cookie(
            configured.cookie_name,
            path="/",
            secure=configured.secure_cookie,
            httponly=True,
            samesite="strict",
        )
        return response

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok")

    @app.post(
        "/api/recommendations",
        response_model=RecommendationResponse,
        openapi_extra={
            "requestBody": {
                "description": "JSON member names must be unique within every object.",
                "required": True,
                "content": {
                    "application/json": {"schema": RecommendationRequest.model_json_schema()}
                },
            }
        },
    )
    async def post_recommendations(request: Request):
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > 4096:
                return _error(413, "Request body too large")
            data.extend(chunk)
        try:
            payload = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_json_object)
            body = RecommendationRequest.model_validate(payload)
        except (ValueError, RecursionError):
            return _error(422, "Invalid recommendation request")
        try:
            return await run_in_threadpool(
                request.app.state.recommendations.recommend, request.state.session_token, body
            )
        except InvalidRecommendation:
            return _error(422, "Unknown catalog area")

    return app


app = create_app()
