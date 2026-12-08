from pathlib import Path
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import DATABASE_URL
from app.database import create_database
from app.models import Base, User
from app.security import hash_password
from app.routers import challans, reports

ROOT = Path(__file__).resolve().parent.parent


def create_app(database_url: str | None = None) -> FastAPI:
    engine, session_factory = create_database(database_url or DATABASE_URL)

    @asynccontextmanager
    async def lifespan(_application: FastAPI):
        try:
            Base.metadata.create_all(bind=engine)
            # Keep existing users and records intact. Create the demo actor only when absent.
            with session_factory() as db:
                if db.query(User).filter(User.username == "demo-inspector").first() is None:
                    db.add(User(
                        id=str(uuid4()), name="Demo Inspector", username="demo-inspector",
                        password_hash=hash_password(uuid4().hex), role="inspector", active=True,
                    ))
                    db.commit()
            yield
        finally:
            engine.dispose()

    application = FastAPI(
        title="Traffic Challan Desk",
        description="Local demonstration API; not an official government service.",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.state.engine = engine
    application.state.session_factory = session_factory

    application.include_router(challans.router)
    application.include_router(reports.router)
    application.mount("/css", StaticFiles(directory=ROOT / "css"), name="css")
    application.mount("/js", StaticFiles(directory=ROOT / "js"), name="js")

    @application.get("/", include_in_schema=False)
    def frontend():
        return FileResponse(ROOT / "index.html", media_type="text/html")

    @application.get("/api/demo/inspector")
    def demo_inspector():
        with session_factory() as db:
            user = db.query(User).filter(User.username == "demo-inspector").first()
            return {"id": user.id, "name": user.name, "username": user.username, "role": user.role}

    return application


app = create_app()
