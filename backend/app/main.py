import logging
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
from app.modules.analytics import models as _analytics_models  # noqa: F401
from app.modules.applications import models as _application_models  # noqa: F401
from app.modules.auth.middleware import AuthenticationMiddleware
from app.modules.auth.service import validate_auth_configuration
from app.modules.documents import models as _document_models  # noqa: F401
from app.modules.documents.storage import storage_root
from app.modules.execution import models as _execution_models  # noqa: F401
from app.modules.execution.browser_service import recover_interrupted_work
from app.modules.execution.portal import mount_synthetic_portal
from app.modules.jobs import models as _job_models  # noqa: F401
from app.modules.matching import models as _matching_models  # noqa: F401
from app.modules.notifications import models as _notification_models  # noqa: F401
from app.modules.preparation import models as _preparation_models  # noqa: F401
from app.modules.profile.service import get_or_create_profile
from app.modules.search import models as _search_models  # noqa: F401
from app.modules.sources import models as _source_models  # noqa: F401
from app.modules.sources.service import ensure_default_sources
from app.workers.celery_app import celery_app as _celery_app  # noqa: F401

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_auth_configuration()
    storage_root()
    db = SessionLocal()
    try:
        get_or_create_profile(db)
        ensure_default_sources(db)
        if get_settings().celery_task_always_eager:
            recover_interrupted_work(db)
    except Exception:
        db.rollback()
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(title=settings.app_name, lifespan=lifespan)
    application.add_middleware(AuthenticationMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )
    application.add_exception_handler(StarletteHTTPException, http_exception_handler)
    application.add_exception_handler(RequestValidationError, validation_exception_handler)
    application.add_exception_handler(Exception, unhandled_exception_handler)
    application.include_router(api_router, prefix="/api/v1")
    mount_synthetic_portal(application)
    return application


app = create_app()
