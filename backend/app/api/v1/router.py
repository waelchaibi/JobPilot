from fastapi import APIRouter

from app.api.v1.endpoints import health, jobs, profile

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(profile.router, tags=["profile"])
api_router.include_router(jobs.router, tags=["jobs"])
