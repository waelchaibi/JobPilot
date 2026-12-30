from __future__ import annotations

import json
import logging
import os
import queue
import sys
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from playwright.sync_api import BrowserContext, Page, Playwright, sync_playwright
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.errors import AppError
from app.modules.execution.adapters.allowlist import assert_safe_destination, destination_allowed
from app.modules.execution.adapters.protocol import AdapterError
from app.modules.execution.forms import detect_challenge, login_required, signed_in
from app.modules.execution.models import ApplicationBrowserSession
from app.modules.profile.service import get_or_create_profile

logger = logging.getLogger(__name__)

BROWSER_STATUSES = (
    "stopped",
    "starting",
    "awaiting_login",
    "ready",
    "busy",
    "blocked_challenge",
    "locked",
    "failed",
)
LOGIN_STATES = ("unknown", "awaiting_login", "signed_in", "signed_out")
_PLAYWRIGHT_TIMEOUT_SECONDS = 120
_STORAGE_STATE_NAME = "jobpilot-storage-state.json"


def _now() -> datetime:
    return datetime.now(UTC)


def worker_id() -> str:
    return f"{os.getpid()}"


def profile_root() -> Path:
    configured = Path(get_settings().browser_profile_dir).expanduser()
    if configured.is_absolute():
        root = configured
    else:
        repo_root = Path(__file__).resolve().parents[4]
        root = repo_root / configured
    root.mkdir(parents=True, exist_ok=True)
    try:
        root.chmod(0o700)
    except OSError:
        pass
    return root.resolve()


def profile_dir_for(candidate_id: UUID) -> Path:
    path = profile_root() / str(candidate_id)
    path.mkdir(parents=True, exist_ok=True)
    try:
        path.chmod(0o700)
    except OSError:
        pass
    return path


def public_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.hostname:
        return None
    path = parsed.path or "/"
    host = parsed.hostname
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{host}{port}{path}"


class _PlaywrightThread:
    """Own Playwright sync objects on one thread with no running asyncio loop."""

    def __init__(self) -> None:
        self._jobs: queue.Queue[Any] = queue.Queue()
        self._pump = None
        self._thread = threading.Thread(
            target=self._run,
            name="jobpilot-playwright",
            daemon=True,
        )
        self._thread.start()

    def set_pump(self, pump) -> None:
        self._pump = pump

    def _run(self) -> None:
        while True:
            try:
                item = self._jobs.get(timeout=0.1)
            except queue.Empty:
                pump = self._pump
                if pump is not None:
                    try:
                        pump()
                    except Exception:
                        logger.info("Browser event pump skipped")
                continue
            if item is None:
                return
            fn, args, kwargs, done = item
            try:
                done.put((True, fn(*args, **kwargs)))
            except BaseException as exc:
                done.put((False, exc))

    def is_alive(self) -> bool:
        return self._thread.is_alive()

    def call(self, fn, *args: Any, **kwargs: Any) -> Any:
        if threading.current_thread() is self._thread:
            return fn(*args, **kwargs)
        if not self._thread.is_alive():
            raise AppError(
                500,
                "BROWSER_START_FAILED",
                "The JobPilot browser thread is not running in this worker.",
            )
        done: queue.Queue[Any] = queue.Queue()
        self._jobs.put((fn, args, kwargs, done))
        try:
            ok, value = done.get(timeout=_PLAYWRIGHT_TIMEOUT_SECONDS)
        except queue.Empty as exc:
            raise AppError(
                500,
                "BROWSER_START_FAILED",
                "The JobPilot browser stopped responding.",
            ) from exc
        if ok:
            return value
        raise value


_PLAYWRIGHT_THREAD: _PlaywrightThread | None = None
_PLAYWRIGHT_PID = 0
_PLAYWRIGHT_GUARD = threading.Lock()


def _reset_playwright_after_fork() -> None:
    global _PLAYWRIGHT_THREAD, _PLAYWRIGHT_PID
    _PLAYWRIGHT_THREAD = None
    _PLAYWRIGHT_PID = 0


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_reset_playwright_after_fork)


def playwright_thread() -> _PlaywrightThread:
    """Return the Playwright thread for this process, starting it after a fork."""
    global _PLAYWRIGHT_THREAD, _PLAYWRIGHT_PID
    pid = os.getpid()
    thread = _PLAYWRIGHT_THREAD
    if thread is not None and _PLAYWRIGHT_PID == pid and thread.is_alive():
        return thread
    with _PLAYWRIGHT_GUARD:
        thread = _PLAYWRIGHT_THREAD
        if thread is None or _PLAYWRIGHT_PID != pid or not thread.is_alive():
            _PLAYWRIGHT_THREAD = _PlaywrightThread()
            _PLAYWRIGHT_PID = pid
            logger.info("Started Playwright runtime in process %s", pid)
        runtime = _PLAYWRIGHT_THREAD
        if runtime is None:
            raise AppError(
                500,
                "BROWSER_START_FAILED",
                "The JobPilot browser thread did not start.",
            )
        return runtime


def prepare_browser_runtime() -> None:
    """Start Playwright in the current worker process. Safe to call after fork."""
    playwright_thread()
    get_browser_manager().adopt_process()


def browser_runs_headless() -> bool:
    if get_settings().browser_headless:
        return True
    if sys.platform.startswith("linux") and not (
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    ):
        logger.info("Starting JobPilot browser headless because no display is available")
        return True
    return False


def _start_error_summary(exc: BaseException) -> str:
    if isinstance(exc, AppError):
        detail = exc.detail
        if isinstance(detail, dict) and detail.get("message"):
            return str(detail["message"])
    text = str(exc).strip() or exc.__class__.__name__
    return text[:500]


def _is_playwright_object(value: Any) -> bool:
    module = getattr(type(value), "__module__", "") or ""
    return module.startswith("playwright.")


def _unwrap(value: Any) -> Any:
    if isinstance(value, PlaywrightProxy):
        return object.__getattribute__(value, "_target")
    if isinstance(value, list):
        return [_unwrap(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_unwrap(item) for item in value)
    if isinstance(value, dict):
        return {key: _unwrap(item) for key, item in value.items()}
    return value


def _wrap_playwright(value: Any) -> Any:
    if value is None or isinstance(value, str | int | float | bool | bytes):
        return value
    if isinstance(value, list):
        return [_wrap_playwright(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_wrap_playwright(item) for item in value)
    if isinstance(value, dict):
        return {key: _wrap_playwright(item) for key, item in value.items()}
    if _is_playwright_object(value):
        return PlaywrightProxy(value)
    return value


class PlaywrightProxy:
    """Forward Playwright calls onto the dedicated browser thread."""

    def __init__(self, target: Any) -> None:
        object.__setattr__(self, "_target", target)

    def __getattr__(self, name: str) -> Any:
        target = object.__getattribute__(self, "_target")

        def getter() -> Any:
            return getattr(target, name)

        attr = playwright_thread().call(getter)
        if callable(attr):

            def method(*args: Any, **kwargs: Any) -> Any:
                raw_args = tuple(_unwrap(item) for item in args)
                raw_kwargs = {key: _unwrap(item) for key, item in kwargs.items()}

                def invoke() -> Any:
                    return attr(*raw_args, **raw_kwargs)

                return _wrap_playwright(playwright_thread().call(invoke))

            return method
        return _wrap_playwright(attr)

    def __setattr__(self, name: str, value: Any) -> None:
        target = object.__getattribute__(self, "_target")
        raw = _unwrap(value)

        def setter() -> None:
            setattr(target, name, raw)

        playwright_thread().call(setter)


class PersistentBrowserManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._playwright: Playwright | None = None
        self._context: BrowserContext | None = None
        self._page_raw: Page | None = None
        self.page: PlaywrightProxy | None = None
        self._candidate_id: UUID | None = None
        self._user_dir: Path | None = None
        self._owner = worker_id()
        self._pid = os.getpid()

    def adopt_process(self) -> None:
        pid = os.getpid()
        if self._pid == pid and self._owner == worker_id():
            return
        self._pid = pid
        self._owner = worker_id()
        self._lock = threading.RLock()
        self._playwright = None
        self._context = None
        self._page_raw = None
        self.page = None
        self._candidate_id = None
        self._user_dir = None

    @property
    def running(self) -> bool:
        return self._context is not None and self._page_raw is not None

    def start(self, db: Session) -> ApplicationBrowserSession:
        self.adopt_process()
        prepare_browser_runtime()
        with self._lock:
            profile = get_or_create_profile(db)
            row = get_or_create_session(db, profile.id)
            self._acquire_lock(db, row)
            if self.running and self._candidate_id == profile.id:
                self._observe(db, row)
                return row
            self._close_runtime()
            row.status = "starting"
            row.last_error_code = None
            row.last_error_summary = None
            row.updated_at = _now()
            db.commit()
            try:
                user_dir = profile_dir_for(profile.id)
                headless = browser_runs_headless()

                def launch() -> tuple[Playwright, BrowserContext, Page]:
                    playwright = sync_playwright().start()
                    context = playwright.chromium.launch_persistent_context(
                        user_data_dir=str(user_dir),
                        headless=headless,
                        accept_downloads=False,
                    )
                    _restore_storage_state(context, user_dir)
                    context.route("**/*", self._guard_route)
                    pages = context.pages
                    page = pages[0] if pages else context.new_page()
                    page.set_default_timeout(15000)
                    return playwright, context, page

                playwright, context, page = playwright_thread().call(launch)
                self._playwright = playwright
                self._context = context
                self._page_raw = page
                self.page = PlaywrightProxy(page)
                playwright_thread().set_pump(self._pump_events)
                self._candidate_id = profile.id
                self._user_dir = user_dir
                row.profile_dir_key = str(profile.id)
                row.status = "ready"
                row.login_state = "unknown"
                self._heartbeat(row)
                db.commit()
                logger.info(
                    "Started persistent JobPilot browser headless=%s",
                    headless,
                )
                return row
            except Exception as exc:
                summary = _start_error_summary(exc)
                try:
                    self._close_runtime()
                except Exception:
                    logger.info("Browser runtime cleanup after a failed start skipped")
                row.status = "failed"
                row.last_error_code = "BROWSER_START_FAILED"
                row.last_error_summary = summary
                self._release_lock(row)
                db.commit()
                raise AppError(500, "BROWSER_START_FAILED", summary) from exc

    def stop(self, db: Session) -> ApplicationBrowserSession:
        with self._lock:
            profile = get_or_create_profile(db)
            row = get_or_create_session(db, profile.id)
            self._close_runtime()
            row.status = "stopped"
            row.current_url = None
            row.current_host = None
            self._release_lock(row)
            row.updated_at = _now()
            db.commit()
            logger.info("Stopped persistent JobPilot browser")
            return row

    def restart(self, db: Session) -> ApplicationBrowserSession:
        self.stop(db)
        return self.start(db)

    def ensure_started(self, db: Session) -> ApplicationBrowserSession:
        row = self.start(db)
        if not self.running:
            raise AppError(409, "BROWSER_UNAVAILABLE", "The JobPilot browser is not open.")
        return row

    def goto(self, db: Session, url: str) -> str:
        with self._lock:
            row = self.ensure_started(db)
            try:
                assert_safe_destination(url)
            except ValueError as exc:
                raise AdapterError("DESTINATION_NOT_ALLOWED", str(exc)) from exc
            page = self.page
            if page is None:
                raise AdapterError("BROWSER_UNAVAILABLE", "The JobPilot browser is not open.")
            row.status = "busy"
            db.commit()
            try:
                page.goto(url, wait_until="domcontentloaded")
            except Exception as exc:
                try:
                    page.goto("about:blank")
                except Exception:
                    logger.info("Browser stayed off the refused destination")
                self._fail_navigation(db, row, exc)
                raise AdapterError(
                    "DESTINATION_NOT_ALLOWED",
                    "The browser refused a redirect or navigation outside the allowlist.",
                ) from exc
            final_url = page.url
            try:
                assert_safe_destination(final_url)
            except ValueError as exc:
                page.goto("about:blank")
                row.status = "ready"
                row.last_error_code = "DESTINATION_NOT_ALLOWED"
                row.last_error_summary = "The browser left the synthetic local portal."
                db.commit()
                raise AdapterError(
                    "DESTINATION_NOT_ALLOWED",
                    "The browser refused a redirect outside the allowlist.",
                ) from exc
            self._observe(db, row)
            return final_url

    def confirm_login(self, db: Session) -> ApplicationBrowserSession:
        with self._lock:
            row = self.ensure_started(db)
            page = self.page
            if page is None:
                raise AppError(409, "BROWSER_UNAVAILABLE", "The JobPilot browser is not open.")
            if detect_challenge(page) is not None:
                row.status = "blocked_challenge"
                row.login_state = "awaiting_login"
                db.commit()
                raise AppError(
                    409,
                    "CHALLENGE_PRESENT",
                    "Complete the CAPTCHA or MFA challenge yourself. JobPilot will not bypass it.",
                )
            if login_required(page) and not signed_in(page):
                row.status = "awaiting_login"
                row.login_state = "awaiting_login"
                db.commit()
                raise AppError(
                    409,
                    "LOGIN_REQUIRED",
                    "Sign in yourself in the JobPilot browser, then confirm.",
                )
            row.login_state = "signed_in"
            row.status = "ready"
            self._heartbeat(row)
            db.commit()
            return row

    def refresh(self, db: Session) -> ApplicationBrowserSession:
        profile = get_or_create_profile(db)
        row = get_or_create_session(db, profile.id)
        if self.running and self._candidate_id == profile.id:
            self._observe(db, row)
        return row

    def observe_login(self, db: Session) -> ApplicationBrowserSession:
        row = self.ensure_started(db)
        self._observe(db, row)
        return row

    def _guard_route(self, route) -> None:
        request = route.request
        url = request.url
        if url.startswith("about:") or url.startswith("data:") or url.startswith("blob:"):
            route.continue_()
            return
        if request.is_navigation_request() or request.resource_type == "document":
            if not destination_allowed(url):
                route.abort()
                return
            try:
                assert_safe_destination(url)
            except ValueError:
                route.abort()
                return
        elif not destination_allowed(url) and urlparse(url).scheme in {"http", "https"}:
            route.abort()
            return
        route.continue_()

    def _observe(self, db: Session, row: ApplicationBrowserSession) -> None:
        page = self.page
        if page is None:
            return
        try:
            current_page_url = page.url
            allowed = destination_allowed(current_page_url)
            current = public_url(current_page_url) if allowed else None
            row.current_url = current
            row.current_host = urlparse(current_page_url).hostname if current else None
            challenge = detect_challenge(page)
            if challenge is not None:
                row.status = "blocked_challenge"
            elif login_required(page):
                row.status = "awaiting_login"
                row.login_state = "awaiting_login"
            elif signed_in(page):
                row.status = "ready"
                row.login_state = "signed_in"
            elif row.status not in {"stopped", "failed", "locked"}:
                row.status = "ready"
        except Exception:
            logger.info("Browser observation skipped while the page was changing")
        self._heartbeat(row)
        db.commit()

    def _acquire_lock(self, db: Session, row: ApplicationBrowserSession) -> None:
        now = _now()
        if (
            row.lock_owner
            and row.lock_owner != self._owner
            and row.lock_expires_at is not None
            and row.lock_expires_at > now
        ):
            row.status = "locked"
            row.last_error_code = "BROWSER_LOCKED"
            row.last_error_summary = "Another worker holds the JobPilot browser profile."
            db.commit()
            raise AppError(
                409,
                "BROWSER_LOCKED",
                "Another worker holds the JobPilot browser profile.",
            )
        row.lock_owner = self._owner
        row.lock_acquired_at = now
        row.lock_expires_at = now + timedelta(seconds=get_settings().browser_lock_seconds)
        row.last_heartbeat_at = now
        db.commit()

    def _heartbeat(self, row: ApplicationBrowserSession) -> None:
        now = _now()
        row.lock_owner = self._owner
        row.last_heartbeat_at = now
        row.lock_expires_at = now + timedelta(seconds=get_settings().browser_lock_seconds)
        row.updated_at = now

    def _release_lock(self, row: ApplicationBrowserSession) -> None:
        row.lock_owner = None
        row.lock_acquired_at = None
        row.lock_expires_at = None

    def _fail_navigation(
        self, db: Session, row: ApplicationBrowserSession, _exc: Exception
    ) -> None:
        row.status = "ready"
        row.last_error_code = "DESTINATION_NOT_ALLOWED"
        row.last_error_summary = (
            "The browser refused a redirect or navigation outside the allowlist."
        )
        db.commit()

    def _pump_events(self) -> None:
        page = self._page_raw
        if page is None:
            return
        page.wait_for_timeout(50)

    def _close_runtime(self) -> None:
        context = self._context
        playwright = self._playwright
        user_dir = self._user_dir

        def closer() -> None:
            if context is not None:
                if user_dir is not None:
                    _save_storage_state(context, user_dir)
                try:
                    context.close()
                except Exception:
                    logger.info("Persistent browser context already closed")
            if playwright is not None:
                try:
                    playwright.stop()
                except Exception:
                    logger.info("Playwright runtime already stopped")

        playwright_thread().set_pump(None)
        if context is not None or playwright is not None:
            playwright_thread().call(closer)
        self._context = None
        self._playwright = None
        self._page_raw = None
        self.page = None
        self._candidate_id = None
        self._user_dir = None


_MANAGER = PersistentBrowserManager()


def get_browser_manager() -> PersistentBrowserManager:
    return _MANAGER


def _storage_state_path(user_dir: Path) -> Path:
    return user_dir / _STORAGE_STATE_NAME


def _save_storage_state(context: BrowserContext, user_dir: Path) -> None:
    path = _storage_state_path(user_dir)
    try:
        state = context.storage_state()
        path.write_text(json.dumps(state), encoding="utf-8")
        path.chmod(0o600)
    except Exception:
        logger.info("Could not persist browser storage state")


def _restore_storage_state(context: BrowserContext, user_dir: Path) -> None:
    path = _storage_state_path(user_dir)
    if not path.exists():
        return
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.info("Could not read persisted browser storage state")
        return
    cookies = payload.get("cookies") if isinstance(payload, dict) else None
    if cookies:
        context.add_cookies(cookies)


def reset_browser_manager() -> None:
    with _MANAGER._lock:
        _MANAGER._close_runtime()


def get_or_create_session(db: Session, candidate_id: UUID) -> ApplicationBrowserSession:
    row = db.scalar(
        select(ApplicationBrowserSession).where(
            ApplicationBrowserSession.candidate_id == candidate_id
        )
    )
    if row is not None:
        return row
    row = ApplicationBrowserSession(
        candidate_id=candidate_id,
        status="stopped",
        login_state="unknown",
        profile_dir_key=str(candidate_id),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


class BrowserSession:
    """Borrow a page from the persistent JobPilot browser. Does not close the profile."""

    def __init__(self, db: Session | None = None) -> None:
        self._db = db
        self.page: PlaywrightProxy | None = None
        self._owned_db = False

    def __enter__(self) -> BrowserSession:
        from app.core.db import SessionLocal

        if self._db is None:
            self._db = SessionLocal()
            self._owned_db = True
        manager = get_browser_manager()
        manager.ensure_started(self._db)
        self.page = manager.page
        return self

    def __exit__(self, *_exc: object) -> None:
        self.page = None
        if self._owned_db and self._db is not None:
            self._db.close()
            self._db = None
