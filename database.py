import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

root = Path(__file__).resolve().parent
load_dotenv(root / ".env")
load_dotenv(root / ".venv-1" / ".env")

engine = create_engine(os.environ["MY_SQL_URL"], pool_pre_ping=True, hide_parameters=True)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


def get_db():
    with SessionLocal() as db:
        yield db


if __name__ == "__main__":
    from models import Profile
    Profile.__table__.create(engine, checkfirst=True)
