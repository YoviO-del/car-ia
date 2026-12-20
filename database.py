import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import declarative_base, sessionmaker

root = Path(__file__).resolve().parent
load_dotenv(root / ".env")
load_dotenv(root / ".venv-1" / ".env")

def database_url(value):
    url = make_url(value)
    if url.drivername in ("postgres", "postgresql"):
        url = url.set(drivername="postgresql+psycopg")
    return url


url = database_url(os.getenv("MY_SQL_URL") or os.environ["DATABASE_URL"])
options = {"poolclass": NullPool} if os.getenv("VERCEL") else {}
engine = create_engine(url, pool_pre_ping=True, hide_parameters=True, **options)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


def get_db():
    with SessionLocal() as db:
        yield db


if __name__ == "__main__":
    from models import Profile, ReviewUsage
    for model in (Profile, ReviewUsage):
        model.__table__.create(engine, checkfirst=True)
