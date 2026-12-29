from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import settings


def _database_url() -> str:
    url = settings.database_url
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


engine = create_engine(
    _database_url(),
    pool_pre_ping=True,
    pool_recycle=300,
    pool_size=2,
    max_overflow=1,
    connect_args={"connect_timeout": 10},
)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
