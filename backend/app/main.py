"""FastAPI application. Run from backend/:  python -m uvicorn app.main:app --reload"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import OperationalError

from app.api.v1 import api_router
from app.api.v2 import api_router_v2
from app.api.v2.errors import (
    ApiError,
    ErrorCode,
    api_error_handler,
    catalog_error_handler,
    course_error_handler,
    database_down_handler,
    error,
    usage_limit_handler,
)
from app.auth import csrf
from app.catalog import CatalogError
from app.core.config import get_settings
from app.core.deploy_checks import deployment_warnings
from app.core.services import build_services
from app.platform import metrics
from app.platform.access import DbCourseDirectory
from app.platform.courses import CourseError
from app.platform.usage import UsageLimitExceeded

DEV_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]  # Vite dev server


@asynccontextmanager
async def lifespan(app: FastAPI):
    services = build_services()
    for warning in deployment_warnings(services.settings):
        logging.getLogger("app").warning("deployment: %s", warning)
    services.accounts.bootstrap_instructor()
    from app.learner.course_views import invalidate_acknowledgements_while_off

    invalidate_acknowledgements_while_off(  # V1: none counts when the switch goes on
        services.engine, services.settings.learner.instructor_individual_view)
    app.state.services = services
    app.state.course_directory = DbCourseDirectory(services.engine)  # require_course_role (Z9)
    services.component_manager.sync()  # heartbeat; finishes a change that was applying when it started
    services.component_manager.start()  # live component switch (course-structure.md section 6.5)
    logging.getLogger("app").info("pipeline: %s", " -> ".join(services.components.runner.step_names))
    yield
    services.component_manager.stop()
    services.engine.dispose()


async def _csrf(request: Request, call_next):
    services = getattr(request.app.state, "services", None)
    cookie_name = services.settings.auth.cookie_name if services else "tutor_session"
    if not csrf.check(request, cookie_name):
        return error(403, ErrorCode.csrf_failed,
                     "Missing or invalid CSRF token. Get one from /api/v2/auth/csrf.")
    return await call_next(request)


async def _v1_gate(request: Request, call_next):
    """API v1 can be switched off (api.v1_enabled, security review M2); its health check always answers."""
    path = request.url.path
    if path.startswith("/api/v1/") and path != "/api/v1/health":
        services = getattr(request.app.state, "services", None)
        settings = services.settings if services else get_settings()
        if not settings.api.v1_enabled:
            return error(404, ErrorCode.not_found, "API v1 is switched off on this server.")
    return await call_next(request)


async def _no_store(request: Request, call_next):
    """API responses carry personal data: shared computers must not keep them in the HTTP cache (audit S3).
    A response that sets its own Cache-Control (the answer streams, the export) keeps it."""
    response = await call_next(request)
    if request.url.path.startswith("/api/") and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
    return response


def create_app() -> FastAPI:
    app = FastAPI(
        title="ScholarMind AI: a privacy-aware course tutor",
        version="0.1.0",
        description=("Course tutor that keeps student data private: a local model the course controls, "
                     "a cloud model only for de-identified text, and a local learner model. "
                     "Design: docs/v4-implementation-guide.md"),
        lifespan=lifespan,
    )
    # innermost first: CSRF (API v2 only, app.auth.csrf), then Cache-Control (S3), then the metrics (Z13;
    # requests refused by CSRF are counted too, streamed answers until their last byte), then CORS around all
    app.middleware("http")(_csrf)
    app.middleware("http")(_v1_gate)
    app.middleware("http")(_no_store)
    app.add_middleware(metrics.MetricsMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=DEV_ORIGINS, allow_credentials=True,  # session cookie
                       allow_methods=["*"], allow_headers=["*"])
    app.include_router(api_router)
    app.include_router(api_router_v2)  # docs/design/api-v2.md; /api/v1 is frozen
    # Prometheus (task Z13): not under /api, so the web proxy never serves it (only the stack reaches it)
    app.add_api_route("/metrics", metrics.metrics, methods=["GET"], include_in_schema=False)
    app.add_exception_handler(UsageLimitExceeded, usage_limit_handler)
    app.add_exception_handler(CourseError, course_error_handler)
    app.add_exception_handler(CatalogError, catalog_error_handler)
    app.add_exception_handler(ApiError, api_error_handler)
    app.add_exception_handler(OperationalError, database_down_handler)
    return app


app = create_app()
