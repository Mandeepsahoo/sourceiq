import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlmodel import Session, select

from app.config import Settings
from app.database import create_database_engine, initialize_database
from app.models import HealthRead, SourcingEvent, SourcingEventCreate, SourcingEventRead

logger = logging.getLogger("sourceiq.api")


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
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(HTTPException)
    async def handle_http_error(_: Request, exc: HTTPException):
        code = {
            404: "not_found",
            422: "validation_error",
            503: "service_unavailable",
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
    async def handle_unexpected_error(_: Request, exc: Exception):
        logger.error(
            "Unhandled API error",
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        return error_response(500, "internal_error", "An unexpected server error occurred.")

    @app.get("/api/health", response_model=HealthRead, tags=["system"])
    def health_check():
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception as exc:
            logger.error(
                "Database health check failed",
                exc_info=(type(exc), exc, exc.__traceback__),
            )
            raise HTTPException(status_code=503, detail="The database is unavailable.") from exc
        return HealthRead(status="ok", database="ok")

    @app.get("/api/events", response_model=list[SourcingEventRead], tags=["events"])
    def list_events():
        with Session(engine) as session:
            return session.exec(
                select(SourcingEvent).order_by(SourcingEvent.created_at.desc())
            ).all()

    @app.post(
        "/api/events",
        response_model=SourcingEventRead,
        status_code=201,
        tags=["events"],
    )
    def create_event(payload: SourcingEventCreate):
        title = payload.title.strip()
        if not title:
            raise HTTPException(status_code=422, detail="Enter an RFx title.")
        event = SourcingEvent(title=title)
        with Session(engine) as session:
            session.add(event)
            session.commit()
            session.refresh(event)
            return event

    return app


app = create_app()
