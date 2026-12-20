from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from security import apply_rls_context, get_current_user_id

router = APIRouter(prefix="/api/v1/applications", tags=["Applications"])


class ApplicationCreate(BaseModel):
    job_id: UUID
    status: str = "saved"
    notes: Optional[str] = None


class ApplicationUpdate(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None


def _get_db():
    from main import SessionLocal
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("")
def list_applications(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)

    where_extra = "AND a.status = :status" if status_filter else ""
    params: dict = {"limit": limit, "offset": offset}
    if status_filter:
        params["status"] = status_filter

    rows = db.execute(
        text(f"""
            SELECT a.*, j.title AS job_title, j.company_name, j.location, j.url AS job_url
            FROM applications a
            JOIN jobs j ON j.id = a.job_id
            WHERE 1=1 {where_extra}
            ORDER BY a.updated_at DESC
            LIMIT :limit OFFSET :offset
        """),
        params,
    ).mappings().all()
    return [dict(r) for r in rows]


@router.get("/{application_id}")
def get_application(
    application_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    row = db.execute(
        text("""
            SELECT a.*, j.title AS job_title, j.company_name, j.location, j.url AS job_url
            FROM applications a
            JOIN jobs j ON j.id = a.job_id
            WHERE a.id = :id
        """),
        {"id": str(application_id)},
    ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Application not found")
    return dict(row)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreate,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)

    job_exists = db.execute(
        text("SELECT id FROM jobs WHERE id = :id"),
        {"id": str(payload.job_id)},
    ).first()
    if not job_exists:
        raise HTTPException(status_code=404, detail="Referenced job not found")

    try:
        row = db.execute(
            text("""
                INSERT INTO applications (user_id, job_id, status, notes)
                VALUES (:user_id, :job_id, :status, :notes)
                RETURNING *
            """),
            {
                "user_id": str(user_id),
                "job_id": str(payload.job_id),
                "status": payload.status,
                "notes": payload.notes,
            },
        ).mappings().one()
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Application for this job is already saved.",
        )

    return dict(row)


@router.patch("/{application_id}")
def update_application(
    application_id: UUID,
    payload: ApplicationUpdate,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    row = db.execute(
        text("""
            UPDATE applications
            SET status = COALESCE(:status, status),
                notes = COALESCE(:notes, notes),
                updated_at = now()
            WHERE id = :id
            RETURNING *
        """),
        {
            "id": str(application_id),
            "status": payload.status,
            "notes": payload.notes,
        },
    ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Application not found")
    db.commit()
    return dict(row)


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(
    application_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    deleted = db.execute(
        text("DELETE FROM applications WHERE id = :id RETURNING id"),
        {"id": str(application_id)},
    ).first()
    if not deleted:
        raise HTTPException(status_code=404, detail="Application not found")
    db.commit()
