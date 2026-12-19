from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from security import (
    create_access_token,
    get_current_user_id,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str


def _get_db():
    # Late import avoids circular dependency with main.py
    from main import SessionLocal
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(_get_db)):
    existing = db.execute(
        text("SELECT id FROM users WHERE email = :email"),
        {"email": payload.email.lower()},
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")

    row = db.execute(
        text("""
            INSERT INTO users (email, password_hash)
            VALUES (:email, :password_hash)
            RETURNING id, email
        """),
        {"email": payload.email.lower(), "password_hash": hash_password(payload.password)},
    ).mappings().one()
    db.commit()

    token = create_access_token(str(row["id"]), row["email"])
    return TokenResponse(access_token=token, user_id=str(row["id"]), email=row["email"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(_get_db)):
    row = db.execute(
        text("SELECT id, email, password_hash, is_active FROM users WHERE email = :email"),
        {"email": payload.email.lower()},
    ).mappings().first()

    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not row["is_active"]:
        raise HTTPException(status_code=403, detail="Account disabled")

    token = create_access_token(str(row["id"]), row["email"])
    return TokenResponse(access_token=token, user_id=str(row["id"]), email=row["email"])


@router.get("/me")
def me(user_id=Depends(get_current_user_id), db: Session = Depends(_get_db)):
    row = db.execute(
        text("SELECT id, email, is_active, created_at FROM users WHERE id = :id"),
        {"id": str(user_id)},
    ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    return dict(row)
