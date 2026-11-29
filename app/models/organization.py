
from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.database import Base



class Organization(Base):
    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(255), nullable=False)

    logo_url = Column(String(500), nullable=True)

    contact_no = Column(String(20), nullable=True)

    website = Column(String(255), nullable=True)

    trial_starts_at = Column(DateTime(timezone=True), nullable=True)

    trial_ends_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )