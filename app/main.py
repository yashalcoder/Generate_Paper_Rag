from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

load_dotenv()

from app.database import close_db, get_db, init_db
from app.routes.paper import router as paper_router
from app.services.rag import close_rag_clients, init_rag_clients
from app.routes.auth import router as auth_router   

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
app.include_router(auth_router)   

@app.get("/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)):
    """Verify API and database connectivity."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
# once atatched with frontend 
# from app.middleware.auth import get_current_user, require_role

# @router.post("/generate")
# def generate(user = Depends(require_role("organization", "admin"))):
#     ...

# @router.get("/all-orgs")
# def all_orgs(user = Depends(require_role("admin"))):   # admin only
#     ...