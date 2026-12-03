import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, select

from app.config import Settings
from app.database import create_database_engine, initialize_database
from app.distribution import router as distribution_router
from app.extraction_jobs import router as extraction_router
from app.models import HealthRead, RFxConversation, RFxVersion, SourcingEvent, SourcingEventCreate, SourcingEventRead
from app.rfx_copilot import router as rfx_copilot_router
from app.sku_mapping_api import router as sku_mapping_router
from app.quote_normalization_api import router as quote_normalization_router
from app.quote_review_api import router as quote_review_router
from app.qualification_api import router as qualification_router
from app.comparison_api import router as comparison_router
from app.analyst_api import router as analyst_router
from app.award_api import router as award_router
from app.commercial_term_review_api import router as commercial_term_review_router
from app.delivery_coverage_api import router as delivery_coverage_router

logger = logging.getLogger("sourceiq.api")


def log_safe_error(message: str, request: Request, error: Exception) -> None:
    original = getattr(error, "orig", None)
    code = getattr(original, "sqlite_errorname", None) or getattr(error, "code", None)
    logger.error(
        "%s method=%s path=%s error_type=%s database_code=%s",
        message,
        request.method,
        request.url.path,
        type(error).__name__,
        str(code)[:80] if code else "unavailable",
    )


def error_response(status_code: int, code: str, message: str, details=None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details}},
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or Settings()
    engine = create_database_engine(app_settings.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        initialize_database(engine)
        yield
        engine.dispose()

    app = FastAPI(title=app_settings.app_name, lifespan=lifespan)
    app.state.engine = engine
    app.state.settings = app_settings
    app.include_router(rfx_copilot_router)
    app.include_router(distribution_router)
    app.include_router(extraction_router)
    app.include_router(sku_mapping_router)
    app.include_router(quote_normalization_router)
    app.include_router(quote_review_router)
    app.include_router(qualification_router)
    app.include_router(comparison_router)
    app.include_router(analyst_router)
    app.include_router(award_router)
    app.include_router(commercial_term_review_router)
    app.include_router(delivery_coverage_router)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "If-Match"],
    )

    @app.exception_handler(HTTPException)
    async def handle_http_error(_: Request, exc: HTTPException):
        code = {
            404: "not_found",
            412: "draft_changed",
            422: "validation_error",
            503: "service_unavailable",
            500: "internal_error",
        }.get(exc.status_code, "request_error")
        message = exc.detail if isinstance(exc.detail, str) else "The request could not be completed."
        return error_response(exc.status_code, code, message)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]}
            for error in exc.errors()
        ]
        return error_response(422, "validation_error", "Check the submitted values.", details)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception):
        log_safe_error("Unhandled API error", request, exc)
        return error_response(500, "internal_error", "An unexpected server error occurred.")

    @app.get("/api/health", response_model=HealthRead, tags=["system"])
    def health_check(request: Request):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception as exc:
            log_safe_error("Database health check failed", request, exc)
            raise HTTPException(status_code=503, detail="The database is unavailable.") from exc
        return HealthRead(status="ok", database="ok")

    @app.get("/api/events", response_model=list[SourcingEventRead], tags=["events"])
    def list_events():
        with Session(engine) as session:
            has_rfx = select(RFxConversation.id).where(RFxConversation.event_id == SourcingEvent.id).exists()
            has_published = select(RFxVersion.id).where(RFxVersion.event_id == SourcingEvent.id, RFxVersion.published_at.is_not(None)).exists()
            rows = session.exec(select(SourcingEvent, has_rfx, has_published).order_by(SourcingEvent.created_at.desc()))
            return [SourcingEventRead.model_validate(event, update={"has_rfx": linked, "has_published_rfx": published})
                    for event, linked, published in rows]

    @app.post(
        "/api/events",
        response_model=SourcingEventRead,
        status_code=201,
        tags=["events"],
    )
    def create_event(payload: SourcingEventCreate, request: Request):
        title = payload.title.strip()
        if not title:
            raise HTTPException(status_code=422, detail="Enter an RFx title.")
        event = SourcingEvent(title=title)
        with Session(engine) as session:
            session.add(event)
            try:
                session.commit()
            except SQLAlchemyError as error:
                session.rollback()
                log_safe_error("Event persistence failed", request, error)
                raise HTTPException(
                    status_code=500, detail="The event could not be saved. Please retry."
                ) from error
            session.refresh(event)
            return event

    return app


app = create_app()
