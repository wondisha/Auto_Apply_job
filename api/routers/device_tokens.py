from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from security import apply_rls_context, get_current_user_id

router = APIRouter(prefix="/api/v1/device-tokens", tags=["Device Tokens"])


class DeviceTokenCreate(BaseModel):
    token: str = Field(min_length=1)
    platform: Literal["ios", "android", "web"] = "ios"
    device_name: Optional[str] = None


def _get_db():
    from main import SessionLocal
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("")
def list_device_tokens(
    active_only: bool = Query(default=True),
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    where_extra = "AND is_active = TRUE" if active_only else ""
    rows = db.execute(
        text(f"""
            SELECT *
            FROM device_tokens
            WHERE 1=1 {where_extra}
            ORDER BY updated_at DESC
        """)
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def register_device_token(
    payload: DeviceTokenCreate,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    row = db.execute(
        text("""
            INSERT INTO device_tokens (user_id, token, platform, device_name, is_active)
            VALUES (:user_id, :token, :platform, :device_name, TRUE)
            ON CONFLICT (token) DO UPDATE SET
                user_id = EXCLUDED.user_id,
                platform = EXCLUDED.platform,
                device_name = COALESCE(EXCLUDED.device_name, device_tokens.device_name),
                is_active = TRUE,
                updated_at = now()
            RETURNING *
        """),
        {
            "user_id": str(user_id),
            "token": payload.token,
            "platform": payload.platform,
            "device_name": payload.device_name,
        },
    ).mappings().one()
    db.commit()
    return dict(row)


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_device_token(
    token_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(_get_db),
):
    apply_rls_context(db, user_id)
    updated = db.execute(
        text("""
            UPDATE device_tokens
            SET is_active = FALSE, updated_at = now()
            WHERE id = :id
            RETURNING id
        """),
        {"id": str(token_id)},
    ).first()
    if not updated:
        raise HTTPException(status_code=404, detail="Device token not found")
    db.commit()
