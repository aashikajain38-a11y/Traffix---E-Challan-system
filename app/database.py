from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool
from fastapi import Request
from sqlalchemy.orm import sessionmaker


def create_database(database_url: str):
    options = {"check_same_thread": False, "timeout": 30} if database_url.startswith("sqlite") else {}
    engine_options = {"poolclass": StaticPool} if database_url in ("sqlite://", "sqlite:///:memory:") else {}
    engine = create_engine(database_url, connect_args=options, future=True, **engine_options)
    if database_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def enable_sqlite_constraints(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine, sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db(request: Request):
    factory = request.app.state.session_factory
    with factory() as db:
        yield db
