from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import APP_ENV, SESSION_COOKIE_NAME, SESSION_MAX_AGE_SECONDS
from app.database import get_db
from app.models import AuditLog, User
from app.schemas import LoginRequest, UserOut
from app.security import current_ticket, hash_password, make_ticket, require_csrf, verify_password

router = APIRouter(prefix="/api/auth", tags=["authentication"])


def user_json(user: User) -> dict:
    return {"id": user.id, "name": user.name, "username": user.username, "role": user.role}


@router.get("/me")
def session_info(request: Request, db: Session = Depends(get_db)):
    ticket = current_ticket(request)
    user = db.get(User, ticket.get("sub")) if ticket else None
    if not user or not user.active:
        return {"authenticated": False, "user": None, "csrf_token": None}
    return {"authenticated": True, "user": user_json(user), "csrf_token": ticket["csrf"]}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") != str(request.base_url).rstrip("/"):
        raise HTTPException(status_code=403, detail="Cross-origin requests are not allowed.")
    user = db.scalar(select(User).where(User.username == payload.username.strip().lower()))
    if user is None or not user.active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Username or password is incorrect.")
    ticket, csrf_token = make_ticket(user.id)
    response.set_cookie(
        SESSION_COOKIE_NAME,
        ticket,
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=APP_ENV == "production",
        samesite="lax",
        path="/",
    )
    db.add(AuditLog(
        id=str(uuid4()), actor_id=user.id, action="login", record_type="user",
        record_id=user.id, summary="Inspector signed in.",
    ))
    db.commit()
    return {"authenticated": True, "user": user_json(user), "csrf_token": csrf_token}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    ticket = current_ticket(request)
    require_csrf(request, ticket)
    user = db.get(User, ticket["sub"])
    if user:
        db.add(AuditLog(
            id=str(uuid4()), actor_id=user.id, action="logout", record_type="user",
            record_id=user.id, summary="Inspector signed out.",
        ))
        db.commit()
    response.delete_cookie(SESSION_COOKIE_NAME, path="/", httponly=True, samesite="lax")
    return {"authenticated": False}
