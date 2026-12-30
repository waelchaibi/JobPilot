from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.execution import service
from app.modules.execution.schemas import (
    ExecutionAnswersWrite,
    ExecutionCollection,
    ExecutionCreate,
    ExecutionEvidenceRead,
    ExecutionListItem,
    ExecutionRunAccepted,
    ExecutionRunRead,
    PolicyRead,
    PolicyWrite,
)
from app.workers.enqueue import enqueue_execution

router = APIRouter()


@router.get("/execution/policy", response_model=PolicyRead)
def get_policy(db: Session = Depends(get_db)) -> PolicyRead:
    return PolicyRead.model_validate(service.policy_payload(db))


@router.put("/execution/policy", response_model=PolicyRead)
def put_policy(payload: PolicyWrite, db: Session = Depends(get_db)) -> PolicyRead:
    return PolicyRead.model_validate(
        service.update_policy(db, payload.model_dump(exclude_unset=True))
    )


@router.post("/preparations/{preparation_id}/executions")
def create_execution(
    preparation_id: UUID,
    payload: ExecutionCreate | None = None,
    db: Session = Depends(get_db),
) -> dict:
    destination = payload.destination_url if payload is not None else None
    execution = service.get_or_create_execution(db, preparation_id, destination)
    return service.execution_payload(db, execution)


@router.get("/executions", response_model=ExecutionCollection)
def list_executions(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    job_id: UUID | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> ExecutionCollection:
    rows, total = service.list_executions(
        db, skip=skip, limit=limit, job_id=job_id, status=status_filter
    )
    return ExecutionCollection(
        items=[
            ExecutionListItem(
                id=item.id,
                job_id=item.job_id,
                preparation_id=item.preparation_id,
                status=item.status,
                adapter_key=item.adapter_key,
                destination_url=item.destination_url,
                title=job.title if job is not None else None,
                company_name=job.company_name if job is not None else None,
                updated_at=item.updated_at,
            )
            for item, job in rows
        ],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/executions/runs/{run_id}", response_model=ExecutionRunRead)
def get_execution_run(run_id: UUID, db: Session = Depends(get_db)) -> ExecutionRunRead:
    return ExecutionRunRead.model_validate(service.get_execution_run(db, run_id))


@router.get("/executions/{execution_id}")
def get_execution(execution_id: UUID, db: Session = Depends(get_db)) -> dict:
    execution = service.get_execution(db, execution_id)
    return service.execution_payload(db, execution)


def _queue(db: Session, execution_id: UUID, action: str) -> ExecutionRunAccepted:
    run, created = service.queue_execution_run(db, execution_id, action)
    if created:
        task_id = enqueue_execution(run.id)
        if task_id:
            run.celery_task_id = task_id
            db.commit()
            db.refresh(run)
    return ExecutionRunAccepted(
        run_id=run.id,
        execution_id=run.execution_id,
        job_id=run.job_id,
        status=run.status,
        action=run.action,
    )


@router.post(
    "/executions/{execution_id}/start",
    response_model=ExecutionRunAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_execution(execution_id: UUID, db: Session = Depends(get_db)) -> ExecutionRunAccepted:
    return _queue(db, execution_id, "fill")


@router.post(
    "/executions/{execution_id}/resume",
    response_model=ExecutionRunAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def resume_execution(execution_id: UUID, db: Session = Depends(get_db)) -> ExecutionRunAccepted:
    return _queue(db, execution_id, "fill")


@router.post("/executions/{execution_id}/answers")
def save_execution_answers(
    execution_id: UUID, payload: ExecutionAnswersWrite, db: Session = Depends(get_db)
) -> dict:
    execution = service.save_answers(db, execution_id, payload.answers)
    return service.execution_payload(db, execution)


@router.post("/executions/{execution_id}/authorize")
def authorize_execution(execution_id: UUID, db: Session = Depends(get_db)) -> dict:
    execution = service.authorize_execution(db, execution_id)
    return service.execution_payload(db, execution)


@router.post(
    "/executions/{execution_id}/submit",
    response_model=ExecutionRunAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def submit_execution(execution_id: UUID, db: Session = Depends(get_db)) -> ExecutionRunAccepted:
    return _queue(db, execution_id, "submit")


@router.post("/executions/{execution_id}/pause")
def pause_execution(execution_id: UUID, db: Session = Depends(get_db)) -> dict:
    execution = service.pause_execution(db, execution_id)
    return service.execution_payload(db, execution)


@router.post("/executions/{execution_id}/cancel")
def cancel_execution(execution_id: UUID, db: Session = Depends(get_db)) -> dict:
    execution = service.cancel_execution(db, execution_id)
    return service.execution_payload(db, execution)


@router.get("/executions/{execution_id}/evidence", response_model=list[ExecutionEvidenceRead])
def list_execution_evidence(
    execution_id: UUID, db: Session = Depends(get_db)
) -> list[ExecutionEvidenceRead]:
    rows = service.list_evidence(db, execution_id)
    return [
        ExecutionEvidenceRead(
            id=row.id,
            kind=row.kind,
            confirmation_id=row.confirmation_id,
            final_url=row.final_url,
            reliable=row.reliable,
            created_at=row.created_at,
            has_screenshot=bool(row.storage_key),
        )
        for row in rows
    ]


@router.get("/executions/{execution_id}/evidence/{evidence_id}/screenshot")
def download_execution_screenshot(
    execution_id: UUID, evidence_id: UUID, db: Session = Depends(get_db)
) -> Response:
    _row, payload = service.evidence_screenshot(db, execution_id, evidence_id)
    return Response(content=payload, media_type="image/png")
