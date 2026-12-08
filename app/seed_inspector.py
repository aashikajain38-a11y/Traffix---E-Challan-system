from getpass import getpass
from uuid import uuid4

from sqlalchemy import select

from app.config import DATABASE_URL
from app.database import create_database
from app.models import Base, User
from app.security import hash_password


def main() -> None:
    engine, factory = create_database(DATABASE_URL)
    Base.metadata.create_all(bind=engine)
    username = input("Inspector username: ").strip().lower()
    name = input("Inspector display name: ").strip()
    password = getpass("Password (at least 12 characters): ")
    confirmation = getpass("Confirm password: ")
    if not username or not name or len(password) < 12 or password != confirmation:
        raise SystemExit("Enter a username/name, use 12+ characters, and confirm the same password.")
    with factory() as db:
        if db.scalar(select(User).where(User.username == username)):
            raise SystemExit("That username already exists.")
        db.add(User(
            id=str(uuid4()), username=username, name=name, password_hash=hash_password(password),
            role="inspector", active=True,
        ))
        db.commit()
    engine.dispose()
    print(f"Inspector account '{username}' created.")


if __name__ == "__main__":
    main()
