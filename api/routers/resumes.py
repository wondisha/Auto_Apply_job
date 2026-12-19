from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from security import apply_rls_context, get_current_user_id

router = APIRouter(prefix="/api/v1/resumes", tags=["Resumes"])


class ResumeCreate(BaseModel):
    filename: str = Field(min_length=1)
    storage_key: str = Field(min_length=1)
    content_type: str = "application/pdf"
    extracted_text: Optional[str] = None


class ResumeUpdate(BaseModel):
    filename: Optional[str] = None
    storage_key: Optional[str] = None
    content_type: Optional[str] = None
    extracted_text: Optional[str] = None


def _get_db():
    from main import SessionLocal
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("")
def list_resumes(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    rows = db.execute(
        text("""
            SELECT *
            FROM resumes
            ORDER BY created_at DESC
            LIMIT :limit OFFSET :offset
        """),
        {"limit": limit, "offset": offset},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_resume(
    payload: ResumeCreate,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    row = db.execute(
        text("""
            INSERT INTO resumes (user_id, filename, storage_key, content_type, extracted_text)
            VALUES (:user_id, :filename, :storage_key, :content_type, :extracted_text)
            ON CONFLICT (user_id, storage_key) DO UPDATE SET
                filename = EXCLUDED.filename,
                content_type = EXCLUDED.content_type,
                extracted_text = COALESCE(EXCLUDED.extracted_text, resumes.extracted_text),
                updated_at = now()
            RETURNING *
        """),
        {
            "user_id": str(user_id),
            "filename": payload.filename,
            "storage_key": payload.storage_key,
            "content_type": payload.content_type,
            "extracted_text": payload.extracted_text,
        },
    ).mappings().one()
    db.commit()
    return dict(row)


@router.patch("/{resume_id}")
def update_resume(
    resume_id: UUID,
    payload: ResumeUpdate,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    row = db.execute(
        text("""
            UPDATE resumes
            SET filename = COALESCE(:filename, filename),
                storage_key = COALESCE(:storage_key, storage_key),
                content_type = COALESCE(:content_type, content_type),
                extracted_text = COALESCE(:extracted_text, extracted_text),
                updated_at = now()
            WHERE id = :id
            RETURNING *
        """),
        {
            "id": str(resume_id),
            "filename": payload.filename,
            "storage_key": payload.storage_key,
            "content_type": payload.content_type,
            "extracted_text": payload.extracted_text,
        },
    ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Resume not found")
    db.commit()
    return dict(row)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(
    resume_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    deleted = db.execute(
        text("DELETE FROM resumes WHERE id = :id RETURNING id"),
        {"id": str(resume_id)},
    ).first()
    if not deleted:
        raise HTTPException(status_code=404, detail="Resume not found")
    db.commit()
