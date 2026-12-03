from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text

from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class PaperTemplate(Base):
    """A PDF layout. `code` is ReportLab source defining `render(data) -> bytes`."""

    __tablename__ = "paper_templates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    # Example JSON + notes that tell the LLM exactly what shape to answer in.
    output_schema = Column(Text, nullable=False)
    # Full ReportLab template source code.
    code = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
