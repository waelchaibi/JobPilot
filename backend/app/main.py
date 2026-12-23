from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_router
from app.config import get_settings
from app.core.db import SessionLocal
from app.core.errors import (
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.modules.jobs import models as _job_models  # noqa: F401
from app.modules.jobs.analysis import fail_interrupted_runs
from app.modules.matching import models as _matching_models  # noqa: F401
from app.modules.matching.service import fail_interrupted_runs as fail_interrupted_match_runs
from app.modules.profile.service import get_or_create_profile
from app.modules.sources import models as _source_models  # noqa: F401
from app.modules.sources.service import get_or_create_manual_source


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db = SessionLocal()
    try:
        get_or_create_profile(db)
        get_or_create_manual_source(db)
        fail_interrupted_runs(db)
        fail_interrupted_match_runs(db)
    except Exception:
        db.rollback()
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(title=settings.app_name, lifespan=lifespan)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )
    application.add_exception_handler(StarletteHTTPException, http_exception_handler)
    application.add_exception_handler(RequestValidationError, validation_exception_handler)
    application.add_exception_handler(Exception, unhandled_exception_handler)
    application.include_router(api_router, prefix="/api/v1")
    return application


app = create_app()
