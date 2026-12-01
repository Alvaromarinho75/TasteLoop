"""Same-origin demonstration and API. Importing this module does not open storage."""

import hmac
import json
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from jinja2 import Environment, FileSystemLoader
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from starlette.concurrency import run_in_threadpool

from tasteloop.catalog_store import CatalogStore
from tasteloop.conversations import (
    ConversationCapacityExceeded,
    ConversationConflict,
    ConversationResponse,
    ConversationService,
    ConversationUnavailable,
)
from tasteloop.database import Database, DatabaseConfig
from tasteloop.feedback import (
    ExposureContextChanged,
    FeedbackConflict,
    FeedbackReceipt,
    FeedbackRequest,
    FeedbackService,
    FeedbackTargetUnavailable,
)
from tasteloop.http_security import HttpSettings, RateLimits
from tasteloop.recommendations import (
    InvalidRecommendation,
    PopularityFiles,
    RecommendationRequest,
    RecommendationResponse,
    RecommendationService,
)
from tasteloop.sessions import SessionStore, SessionUnavailable, utc_now

DEMO_FILES = Path(__file__).with_name("demo")
DEMO_TEMPLATES = Environment(loader=FileSystemLoader(DEMO_FILES), autoescape=True)
EXPOSURE_HEADER = "X-TasteLoop-Exposure"


class HealthResponse(BaseModel):
    status: Literal["ok"]


class SessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    persona_id: str = Field(strict=True, min_length=1, max_length=128, pattern=r"^[a-z][a-z0-9-]*$")


class ConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    action: Literal["send", "reset"]
    message: Annotated[str, Field(min_length=1, max_length=500)] | None
    conversation_id: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")] | None
    revision: Annotated[int, Field(ge=1, le=20)] | None

    @model_validator(mode="after")
    def verify_action(self) -> Self:
        if (self.conversation_id is None) != (self.revision is None):
            raise ValueError("conversation ID and revision must be supplied together")
        if self.action == "reset":
            if self.message is not None or self.conversation_id is None:
                raise ValueError("reset requires an existing reference and no message")
        elif self.message is None or not self.message.strip():
            raise ValueError("send requires a nonempty message")
        else:
            # Escaped lone surrogates are not valid Unicode text.
            self.message.encode("utf-8")
        return self


class RequestBodyTooLarge(ValueError):
    pass


async def _read_json(request: Request) -> Any:
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 4096:
            raise RequestBodyTooLarge
        data.extend(chunk)
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique_json_object)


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


def _same_transport(request: Request, settings: HttpSettings) -> bool:
    return (
        request.headers.getlist("host") == [settings.authority]
        and request.url.scheme == settings.origin.split(":", 1)[0]
    )


def _clear_session_cookie(response: Response, settings: HttpSettings) -> None:
    response.delete_cookie(
        settings.cookie_name,
        path="/",
        secure=settings.secure_cookie,
        httponly=True,
        samesite="strict",
    )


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
            app.state.demo_catalog = catalog
            app.state.store = SessionStore(db, clock=clock)
            app.state.recommendations = RecommendationService(
                app.state.store, PopularityFiles(popularity_directory)
            )
            app.state.conversations = ConversationService(app.state.recommendations)
            app.state.feedback = FeedbackService(app.state.store)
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
            if not _same_transport(request, configured):
                return _error(400, "Request origin mismatch")
            session_route = request.url.path == "/api/session" and request.method in {
                "GET",
                "POST",
                "DELETE",
            }
            interaction_route = (
                request.url.path in {"/api/recommendations", "/api/conversations", "/api/feedback"}
                and request.method == "POST"
            )
            recovery_route = request.url.path == "/api/session/recover" and request.method == "POST"
            creates_session = recovery_route or (session_route and request.method == "POST")
            if not (session_route or interaction_route or recovery_route):
                return await call_next(request)
            token = _cookie(request, configured.cookie_name)
            store = request.app.state.store
            session = None
            if token is not None:
                try:
                    session = await run_in_threadpool(store.authenticate, token)
                except SessionUnavailable:
                    if not recovery_route:
                        raise
                else:
                    digest = sha256(token.encode("ascii")).hexdigest()
                    if not request.app.state.limits.allow(
                        "session:" + digest, configured.requests_per_minute
                    ):
                        return _error(429, "Rate limit exceeded")
            elif not creates_session:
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
            if creates_session and session is not None:
                return _error(409, "Session already exists")
            if request.scope["query_string"]:
                return _error(422, "Query parameters are not accepted")
            if request.method == "POST":
                types = request.headers.getlist("content-type")
                if (
                    len(types) != 1
                    or types[0].split(";", 1)[0].strip().lower() != "application/json"
                ):
                    return _error(415, "application/json required")
                if creates_session:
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
    @app.post("/api/session/recover", include_in_schema=False)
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
        request.app.state.conversations.delete_session(request.state.session_token)
        response = Response(status_code=204)
        _clear_session_cookie(response, configured)
        return response

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def demo(request: Request):
        state = request.app.state
        configured = state.settings
        if not _same_transport(request, configured):
            return _error(400, "Request origin mismatch")
        catalog = state.demo_catalog
        stale_cookie = False
        try:
            token = _cookie(request, configured.cookie_name)
            if token is not None:
                catalog, _ = state.store.read_catalog_profile(token)
        except SessionUnavailable:
            stale_cookie = True
        # A late navigation response must never overwrite a newer cookie.
        return HTMLResponse(
            DEMO_TEMPLATES.get_template("index.html").render(
                areas=catalog.areas, personas=state.demo_catalog.personas, stale_cookie=stale_cookie
            ),
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                # With no-referrer, a same-origin fetch POST can send Origin: null.
                "Referrer-Policy": "same-origin",
                "Content-Security-Policy": (
                    "default-src 'none'; script-src 'self'; style-src 'self'; "
                    "connect-src 'self'; form-action 'none'; "
                    "frame-ancestors 'none'; base-uri 'none'"
                ),
            },
        )

    @app.get("/demo/app.js", include_in_schema=False)
    def demo_script():
        return FileResponse(DEMO_FILES / "app.js", media_type="text/javascript")

    @app.get("/demo/style.css", include_in_schema=False)
    def demo_styles():
        return FileResponse(DEMO_FILES / "style.css", media_type="text/css")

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
    async def post_recommendations(request: Request, response: Response):
        try:
            body = RecommendationRequest.model_validate(await _read_json(request))
        except RequestBodyTooLarge:
            return _error(413, "Request body too large")
        except (ValueError, RecursionError):
            return _error(422, "Invalid recommendation request")
        try:
            token = request.state.session_token
            data = await run_in_threadpool(request.app.state.recommendations.recommend, token, body)
            response.headers[EXPOSURE_HEADER] = await run_in_threadpool(
                request.app.state.feedback.expose, token, data, source="form"
            )
            return data
        except InvalidRecommendation:
            return _error(422, "Unknown catalog area")
        except ExposureContextChanged:
            return _error(409, "Recommendation context changed")

    @app.post(
        "/api/conversations",
        response_model=ConversationResponse,
        responses={204: {"description": "Conversation reset"}},
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {"schema": ConversationRequest.model_json_schema()}
                },
            },
        },
    )
    async def post_conversations(request: Request, response: Response):
        try:
            body = ConversationRequest.model_validate(await _read_json(request))
        except RequestBodyTooLarge:
            return _error(413, "Request body too large")
        except (ValueError, RecursionError):
            return _error(422, "Invalid conversation request")

        service = request.app.state.conversations
        token = request.state.session_token
        exposure = None

        def expose(data):
            nonlocal exposure
            exposure = request.app.state.feedback.expose(token, data, source="conversation")

        try:
            if body.action == "reset":
                await run_in_threadpool(service.reset, token, body.conversation_id, body.revision)
                return Response(status_code=204)
            data = await run_in_threadpool(
                service.send,
                token,
                body.message,
                conversation_id=body.conversation_id,
                revision=body.revision,
                before_publish=expose,
            )
            if exposure is not None:
                response.headers[EXPOSURE_HEADER] = exposure
            return data
        except ConversationUnavailable:
            return _error(404, "Conversation unavailable")
        except ConversationConflict as error:
            return _error(409, str(error))
        except ConversationCapacityExceeded:
            return _error(429, "Conversation capacity exceeded")

    @app.post("/api/feedback", response_model=FeedbackReceipt)
    async def post_feedback(request: Request):
        try:
            body = FeedbackRequest.model_validate(await _read_json(request))
        except RequestBodyTooLarge:
            return _error(413, "Request body too large")
        except (ValueError, RecursionError):
            return _error(422, "Invalid feedback request")
        try:
            return await run_in_threadpool(
                request.app.state.feedback.submit, request.state.session_token, body
            )
        except FeedbackTargetUnavailable:
            return _error(404, "Feedback target unavailable")
        except FeedbackConflict:
            return _error(409, "Feedback event conflict")

    return app


app = create_app()
