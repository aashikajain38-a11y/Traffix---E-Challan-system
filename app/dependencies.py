from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User

DEMO_INSPECTOR_USERNAME = "demo-inspector"


def current_user(db: Session = Depends(get_db)) -> User:
    user = db.query(User).filter(User.username == DEMO_INSPECTOR_USERNAME).first()
    if user is None or not user.active:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="The demo Inspector identity is unavailable.")
    return user


def inspector_user(user: User = Depends(current_user)) -> User:
    if user.role != "inspector":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inspector access is required.")
    return user
