import os
import re
from urllib.parse import parse_qsl, unquote, urlencode, urlparse, urlunparse

from dotenv import load_dotenv
import pg8000.dbapi
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

RAW_DATABASE_URL = os.getenv("DATABASE_URL")
if not RAW_DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing from environment variables")


def _build_sqlalchemy_url(raw_url: str) -> str:
    """Normalize PostgreSQL URL to use the pure-Python pg8000 driver."""
    if raw_url.startswith("postgres://"):
        url = "postgresql+pg8000://" + raw_url[len("postgres://"):]
    elif raw_url.startswith("postgresql://"):
        url = "postgresql+pg8000://" + raw_url[len("postgresql://"):]
    else:
        url = raw_url

    parsed = urlparse(url)
    if parsed.query:
        filtered = [
            (k, v) for k, v in parse_qsl(parsed.query)
            if k.lower() != "sslmode"
        ]
        url = urlunparse(parsed._replace(query=urlencode(filtered)))
    return url


SQLALCHEMY_DATABASE_URL = _build_sqlalchemy_url(RAW_DATABASE_URL)

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"ssl_context": True},
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db():
    """FastAPI dependency that yields a SQLAlchemy database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class PgConn:
    """Thin DBAPI wrapper supporting %s tuples and %(name)s dict params."""

    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, params=None):
        cur = self.raw.cursor()
        if isinstance(params, dict):
            names = re.findall(r"%\((\w+)\)s", sql)
            sql = re.sub(r"%\(\w+\)s", "%s", sql)
            params = [params[n] for n in names]
        cur.execute(sql, params or ())
        return cur

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.raw.close()


def get_conn() -> PgConn:
    """Open a raw pg8000 connection for pgvector RAG queries."""
    u = urlparse(RAW_DATABASE_URL)
    raw = pg8000.dbapi.connect(
        user=unquote(u.username or ""),
        password=unquote(u.password or ""),
        host=u.hostname,
        port=u.port or 5432,
        database=(u.path or "/postgres").lstrip("/") or "postgres",
        ssl_context=True,
        timeout=15,
    )
    return PgConn(raw)


def init_db():
    """Verify database connectivity and create registered ORM tables."""
    # Import ORM models so they register with Base.metadata before create_all
    import app.models.organization  # noqa: F401
    import app.models.paper_template  # noqa: F401

    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))

    Base.metadata.create_all(bind=engine)


def close_db():
    """Dispose SQLAlchemy connection pool on application shutdown."""
    engine.dispose()
