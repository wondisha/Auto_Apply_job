from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from security import apply_rls_context, get_current_user_id

router = APIRouter(prefix="/api/v1/approvals", tags=["Approval Queue"])

QueueStatus = Literal[
    "queued", "customizing", "pending_approval", "approved", "rejected", "applied", "failed"
]


class ApprovalCreate(BaseModel):
    job_id: UUID
    resume_id: Optional[UUID] = None
    status: QueueStatus = "queued"
    tailored_notes: Optional[str] = None


class ApprovalDecision(BaseModel):
    status: QueueStatus
    tailored_notes: Optional[str] = None
    error_message: Optional[str] = None


def _get_db():
    from main import SessionLocal
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("")
def list_approvals(
    status_filter: Optional[QueueStatus] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)

    where_extra = "AND q.status = :status" if status_filter else ""
    params: dict = {"limit": limit, "offset": offset}
    if status_filter:
        params["status"] = status_filter

    rows = db.execute(
        text(f"""
            SELECT q.*, j.title AS job_title, j.company_name, j.url AS job_url
            FROM approval_queue q
            JOIN jobs j ON j.id = q.job_id
            WHERE 1=1 {where_extra}
            ORDER BY q.created_at DESC
            LIMIT :limit OFFSET :offset
        """),
        params,
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def enqueue_approval(
    payload: ApprovalCreate,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    row = db.execute(
        text("""
            INSERT INTO approval_queue (user_id, job_id, resume_id, status, tailored_notes)
            VALUES (:user_id, :job_id, :resume_id, :status, :tailored_notes)
            ON CONFLICT (user_id, job_id) DO UPDATE SET
                resume_id = COALESCE(EXCLUDED.resume_id, approval_queue.resume_id),
                status = EXCLUDED.status,
                tailored_notes = COALESCE(EXCLUDED.tailored_notes, approval_queue.tailored_notes),
                updated_at = now()
            RETURNING *
        """),
        {
            "user_id": str(user_id),
            "job_id": str(payload.job_id),
            "resume_id": str(payload.resume_id) if payload.resume_id else None,
            "status": payload.status,
            "tailored_notes": payload.tailored_notes,
        },
    ).mappings().one()
    db.commit()
    return dict(row)


@router.patch("/{approval_id}")
def decide_approval(
    approval_id: UUID,
    payload: ApprovalDecision,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    row = db.execute(
        text("""
            UPDATE approval_queue
            SET status = :status,
                tailored_notes = COALESCE(:tailored_notes, tailored_notes),
                error_message = COALESCE(:error_message, error_message),
                updated_at = now()
            WHERE id = :id
            RETURNING *
        """),
        {
            "id": str(approval_id),
            "status": payload.status,
            "tailored_notes": payload.tailored_notes,
            "error_message": payload.error_message,
        },
    ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Approval item not found")
    db.commit()
    return dict(row)
