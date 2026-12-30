from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.api.phase2_routes import router as phase2_router
from app.core.config import get_settings
from app.models.schemas import APIError, ErrorResponse, HealthResponse


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0", debug=settings.debug)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex or None,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        return _error_response(request, "validation_error", "Request validation failed", {"errors": exc.errors()}, 422)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        if settings.debug:
            message = str(exc)
        else:
            message = "An unexpected error occurred"
        return _error_response(request, "internal_error", message, {}, 500)

    app.include_router(router)
    app.include_router(phase2_router)

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok", service="orbynix-backend", version="0.1.0")

    return app


def _error_response(request: Request, code: str, message: str, details: dict[str, object], status_code: int) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "unknown")
    body = ErrorResponse(error=APIError(code=code, message=message, request_id=request_id, details=details))
    return JSONResponse(status_code=status_code, content=body.model_dump())


app = create_app()
