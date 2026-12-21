from sqlalchemy import CHAR, Date, Integer, VARCHAR
from sqlalchemy.orm import mapped_column
from database import Base
from privacy import PrivateProfile


class Profile(Base):
    __tablename__ = "profile_information"

    # LinkedIn subjects can be shorter than 36 characters. PostgreSQL pads
    # CHAR readings with spaces, which breaks the exact owner check in storage.
    id = mapped_column(CHAR(36).with_variant(VARCHAR(36), "postgresql"),
                       primary_key=True, autoincrement=False)

    profile_name = mapped_column(VARCHAR(255), nullable=True)


    report_JSON = mapped_column(
        PrivateProfile,
        nullable=False,
        default=lambda: {"reports": []},
    )


class ReviewUsage(Base):
    __tablename__ = "review_usage"
    day = mapped_column(Date, primary_key=True)
    attempts = mapped_column(Integer, nullable=False, default=0)
