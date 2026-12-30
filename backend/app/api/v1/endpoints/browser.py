from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.dependencies import get_db
from app.modules.execution import browser_service
from app.workers.enqueue import enqueue_browser_command

router = APIRouter()


class BrowserOpen(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


def _dispatch(db: Session, action: str, url: str | None = None) -> dict:
    if get_settings().celery_task_always_eager:
        if action == "start":
            return browser_service.start_browser(db)
        if action == "stop":
            return browser_service.stop_browser(db)
        if action == "restart":
            return browser_service.restart_browser(db)
        if action == "open":
            return browser_service.open_browser_url(db, url or "")
        return browser_service.confirm_browser_login(db)
    if action in {"start", "restart"}:
        browser_service.mark_browser_starting(db)
    enqueue_browser_command(action, url)
    return browser_service.browser_payload(db)


@router.get("/browser")
def get_browser(db: Session = Depends(get_db)) -> dict:
    return browser_service.browser_payload(db)


@router.post("/browser/start")
def start_browser(db: Session = Depends(get_db)) -> dict:
    return _dispatch(db, "start")


@router.post("/browser/stop")
def stop_browser(db: Session = Depends(get_db)) -> dict:
    return _dispatch(db, "stop")


@router.post("/browser/restart")
def restart_browser(db: Session = Depends(get_db)) -> dict:
    return _dispatch(db, "restart")


@router.post("/browser/open")
def open_browser(payload: BrowserOpen, db: Session = Depends(get_db)) -> dict:
    return _dispatch(db, "open", payload.url)


@router.post("/browser/confirm-login")
def confirm_login(db: Session = Depends(get_db)) -> dict:
    return _dispatch(db, "confirm_login")
