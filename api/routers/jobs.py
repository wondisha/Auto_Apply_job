from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from security import get_current_user_id

router = APIRouter(prefix="/api/v1/jobs", tags=["Jobs"])


class JobCreate(BaseModel):
    external_id: Optional[str] = None
    source: str = Field(default="manual", min_length=1)
    url: str = Field(min_length=1)
    company_name: str = Field(min_length=1)
    title: str = Field(min_length=1)
    location: Optional[str] = None
    description: Optional[str] = None


class JobResponse(BaseModel):
    id: UUID
    external_id: Optional[str] = None
    source: str
    url: str
    company_name: str
    title: str
    location: Optional[str] = None
    description: Optional[str] = None
    discovered_at: datetime
    created_at: datetime
    updated_at: datetime


def _get_db():
    from main import SessionLocal
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("", response_model=list[JobResponse])
def list_jobs(
    q: Optional[str] = Query(default=None, description="Search title or company"),
    source: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    conditions = []
    params: dict = {"limit": limit, "offset": offset}

    if q:
        conditions.append("(title ILIKE :q OR company_name ILIKE :q)")
        params["q"] = f"%{q}%"
    if source:
        conditions.append("source = :source")
        params["source"] = source

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    rows = db.execute(
        text(f"""
            SELECT id, external_id, source, url, company_name, title,
                   location, description, discovered_at, created_at, updated_at
            FROM jobs
            {where_clause}
            ORDER BY discovered_at DESC
            LIMIT :limit OFFSET :offset
        """),
        params,
    ).mappings().all()
    return [dict(r) for r in rows]


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: UUID,
    _user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    row = db.execute(
        text("""
            SELECT id, external_id, source, url, company_name, title,
                   location, description, discovered_at, created_at, updated_at
            FROM jobs
            WHERE id = :id
        """),
        {"id": str(job_id)},
    ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Job not found")
    return dict(row)


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
def create_or_upsert_job(
    payload: JobCreate,
    _user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    row = db.execute(
        text("""
            INSERT INTO jobs (external_id, source, url, company_name, title, location, description)
            VALUES (:external_id, :source, :url, :company_name, :title, :location, :description)
            ON CONFLICT (source, url) DO UPDATE SET
                title = EXCLUDED.title,
                company_name = EXCLUDED.company_name,
                location = COALESCE(EXCLUDED.location, jobs.location),
                description = COALESCE(EXCLUDED.description, jobs.description),
                updated_at = now()
            RETURNING id, external_id, source, url, company_name, title,
                      location, description, discovered_at, created_at, updated_at
        """),
        payload.model_dump(),
    ).mappings().one()
    db.commit()
    return dict(row)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(
    job_id: UUID,
    _user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    deleted = db.execute(
        text("DELETE FROM jobs WHERE id = :id RETURNING id"),
        {"id": str(job_id)},
    ).first()
    if not deleted:
        raise HTTPException(status_code=404, detail="Job not found")
    db.commit()
