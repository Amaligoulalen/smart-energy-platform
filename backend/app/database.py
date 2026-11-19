"""SQLAlchemy engine, session factory and FastAPI dependency."""
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.app.config import settings

# The engine does not connect until the first query is executed.
engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Shortcut used in the routers:  def endpoint(db: DbSession): ...
DbSession = Annotated[Session, Depends(get_db)]
