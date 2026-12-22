from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.modules.profile import service
from app.modules.profile.schemas import (
    CollectionPage,
    EvidenceRead,
    EvidenceWrite,
    ProfilePatch,
    ProfileRead,
    ProfileReplace,
    SkillPatch,
    SkillRead,
    SkillWrite,
)

router = APIRouter()


@router.get("/profile", response_model=ProfileRead)
def get_profile(db: Session = Depends(get_db)) -> ProfileRead:
    return ProfileRead.model_validate(service.get_or_create_profile(db))


@router.put("/profile", response_model=ProfileRead)
def put_profile(payload: ProfileReplace, db: Session = Depends(get_db)) -> ProfileRead:
    return ProfileRead.model_validate(service.replace_profile(db, payload))


@router.patch("/profile", response_model=ProfileRead)
def patch_profile(payload: ProfilePatch, db: Session = Depends(get_db)) -> ProfileRead:
    return ProfileRead.model_validate(service.patch_profile(db, payload))


@router.get("/profile/skills", response_model=CollectionPage)
def get_skills(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> CollectionPage:
    items, total = service.list_skills(db, skip, limit)
    return CollectionPage(
        items=[SkillRead.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.post("/profile/skills", response_model=SkillRead, status_code=status.HTTP_201_CREATED)
def post_skill(payload: SkillWrite, db: Session = Depends(get_db)) -> SkillRead:
    return SkillRead.model_validate(service.add_skill(db, payload))


@router.patch("/profile/skills/{skill_id}", response_model=SkillRead)
def patch_skill(skill_id: UUID, payload: SkillPatch, db: Session = Depends(get_db)) -> SkillRead:
    return SkillRead.model_validate(service.update_skill(db, skill_id, payload))


@router.delete("/profile/skills/{skill_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_skill(skill_id: UUID, db: Session = Depends(get_db)) -> Response:
    service.delete_skill(db, skill_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/profile/evidence", response_model=CollectionPage)
def get_evidence(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> CollectionPage:
    items, total = service.list_evidence(db, skip, limit)
    return CollectionPage(
        items=[EvidenceRead.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.post("/profile/evidence", response_model=EvidenceRead, status_code=status.HTTP_201_CREATED)
def post_evidence(payload: EvidenceWrite, db: Session = Depends(get_db)) -> EvidenceRead:
    return EvidenceRead.model_validate(service.add_evidence(db, payload))
