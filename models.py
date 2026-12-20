from sqlalchemy import CHAR, Date, Integer, JSON, VARCHAR
from sqlalchemy.orm import mapped_column
from database import Base


class Profile(Base):
    __tablename__ = "profile_information"

    id = mapped_column(CHAR(36), primary_key=True, autoincrement=False)

    profile_name = mapped_column(VARCHAR(255), nullable=True)


    report_JSON = mapped_column(
        JSON,
        nullable=False,
        default=lambda: {"reports": []},
    )


class ReviewUsage(Base):
    __tablename__ = "review_usage"
    day = mapped_column(Date, primary_key=True)
    attempts = mapped_column(Integer, nullable=False, default=0)
