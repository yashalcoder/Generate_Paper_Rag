from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

load_dotenv()

from app.database import close_db, get_db, init_db
from app.routes.paper import router as paper_router
from app.services.rag import close_rag_clients, init_rag_clients


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    init_rag_clients()
    yield
    close_rag_clients()
    close_db()


app = FastAPI(
    title="RAG Question Paper Generator",
    description="Generate textbook-grounded question papers using Groq and PostgreSQL",
    lifespan=lifespan,
)

app.include_router(paper_router)


@app.get("/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)):
    """Verify API and database connectivity."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
