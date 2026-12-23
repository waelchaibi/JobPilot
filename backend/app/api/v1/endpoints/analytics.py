from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.analytics import service
from app.modules.analytics.schemas import (
    DashboardActivity,
    DashboardActivityItem,
    DashboardSummary,
    WeeklyReportRead,
)

router = APIRouter()


@router.get("/analytics/weekly", response_model=WeeklyReportRead)
def get_weekly_report(
    week_start: date | None = None, db: Session = Depends(get_db)
) -> WeeklyReportRead:
    report = service.get_weekly_report(db, week_start)
    payload = WeeklyReportRead.model_validate(report)
    return payload.model_copy(
        update={"score_is_hiring_probability": False, "submitted_externally": False}
    )


@router.get("/dashboard/summary", response_model=DashboardSummary)
def get_dashboard_summary(db: Session = Depends(get_db)) -> DashboardSummary:
    return DashboardSummary.model_validate(service.dashboard_summary(db))


@router.get("/dashboard/activity", response_model=DashboardActivity)
def get_dashboard_activity(
    limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)
) -> DashboardActivity:
    items = [
        DashboardActivityItem.model_validate(item)
        for item in service.dashboard_activity(db, limit)
    ]
    return DashboardActivity(items=items)
