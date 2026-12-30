from fastapi import APIRouter

from app.api.v1.endpoints import (
    analytics,
    applications,
    auth,
    browser,
    cv,
    documents,
    evaluation,
    execution,
    health,
    jobs,
    matches,
    notifications,
    preparations,
    profile,
    searches,
    sources,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router, tags=["auth"])
api_router.include_router(profile.router, tags=["profile"])
api_router.include_router(cv.router, tags=["profile"])
api_router.include_router(searches.router, tags=["searches"])
api_router.include_router(jobs.router, tags=["jobs"])
api_router.include_router(matches.router, tags=["matches"])
api_router.include_router(sources.router, tags=["sources"])
api_router.include_router(documents.router, tags=["documents"])
api_router.include_router(preparations.router, tags=["preparations"])
api_router.include_router(execution.router, tags=["execution"])
api_router.include_router(browser.router, tags=["browser"])
api_router.include_router(applications.router, tags=["applications"])
api_router.include_router(notifications.router, tags=["notifications"])
api_router.include_router(analytics.router, tags=["analytics"])
api_router.include_router(evaluation.router, tags=["evaluation"])
