from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from security import apply_rls_context, get_current_user_id

router = APIRouter(prefix="/api/v1/search-schedules", tags=["Search Schedules"])


class SearchScheduleCreate(BaseModel):
    query: str = Field(min_length=1)
    location: Optional[str] = "Remote"
    cron_expression: str = "0 */6 * * *"
    is_active: bool = True


class SearchScheduleUpdate(BaseModel):
    query: Optional[str] = None
    location: Optional[str] = None
    cron_expression: Optional[str] = None
    is_active: Optional[bool] = None


def _get_db():
    from main import SessionLocal
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("")
def list_search_schedules(
    active_only: bool = Query(default=False),
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    where_extra = "AND is_active = TRUE" if active_only else ""
    rows = db.execute(
        text(f"""
            SELECT *
            FROM search_schedules
            WHERE 1=1 {where_extra}
            ORDER BY created_at DESC
        """)
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_search_schedule(
    payload: SearchScheduleCreate,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    row = db.execute(
        text("""
            INSERT INTO search_schedules (user_id, query, location, cron_expression, is_active)
            VALUES (:user_id, :query, :location, :cron_expression, :is_active)
            RETURNING *
        """),
        {
            "user_id": str(user_id),
            "query": payload.query,
            "location": payload.location,
            "cron_expression": payload.cron_expression,
            "is_active": payload.is_active,
        },
    ).mappings().one()
    db.commit()
    return dict(row)


@router.patch("/{schedule_id}")
def update_search_schedule(
    schedule_id: UUID,
    payload: SearchScheduleUpdate,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    row = db.execute(
        text("""
            UPDATE search_schedules
            SET query = COALESCE(:query, query),
                location = COALESCE(:location, location),
                cron_expression = COALESCE(:cron_expression, cron_expression),
                is_active = COALESCE(:is_active, is_active),
                updated_at = now()
            WHERE id = :id
            RETURNING *
        """),
        {
            "id": str(schedule_id),
            "query": payload.query,
            "location": payload.location,
            "cron_expression": payload.cron_expression,
            "is_active": payload.is_active,
        },
    ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Search schedule not found")
    db.commit()
    return dict(row)


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_search_schedule(
    schedule_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    deleted = db.execute(
        text("DELETE FROM search_schedules WHERE id = :id RETURNING id"),
        {"id": str(schedule_id)},
    ).first()
    if not deleted:
        raise HTTPException(status_code=404, detail="Search schedule not found")
    db.commit()
