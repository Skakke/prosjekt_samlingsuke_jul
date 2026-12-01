from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from avvik_banenor.config import STATIC_DIR
from avvik_banenor.db import DbSession
from avvik_banenor.routers import pages

app = FastAPI(title="Avvik Bane NOR")

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(pages.router)


@app.get("/health", tags=["meta"])
def health(db: DbSession) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
