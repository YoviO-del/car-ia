from sqlalchemy import CHAR, JSON, VARCHAR, text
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
        server_default=text("(json_object('reports', json_array()))"),
    )