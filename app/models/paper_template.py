from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text

from app.database import Base
from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import Column, Text, String


def utcnow():
    return datetime.now(timezone.utc)


class PaperTemplate(Base):
    """A PDF layout. `code` is ReportLab source defining `render(data) -> bytes`."""

    __tablename__ = "paper_templates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    output_schema = Column(Text, nullable=False)
    # Full ReportLab template source code.
    code = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    sample_data = Column(JSONB, nullable=True)
    # app/models/paper_template.py

    template_url = Column(Text, nullable=True)
