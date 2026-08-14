from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import inspect, text

from .auth import RedirectException, hash_password
from .database import Base, SessionLocal, engine
from .models import AdminUser
from .routers import admin, download, public


def _migrate() -> None:
    inspector = inspect(engine)
    if "plugins" in inspector.get_table_names():
        columns = {c["name"] for c in inspector.get_columns("plugins")}
        if "is_pinned" not in columns:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE plugins "
                        "ADD COLUMN is_pinned BOOLEAN NOT NULL DEFAULT FALSE"
                    )
                )


def _ensure_admin() -> None:
    username = os.environ.get("ADMIN_USERNAME")
    password = os.environ.get("ADMIN_PASSWORD")
    if not (username and password):
        return
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        user = (
            db.query(AdminUser)
            .filter(AdminUser.username == username)
            .first()
        )
        if user:
            user.password_hash = hash_password(password)
        else:
            db.add(
                AdminUser(
                    username=username,
                    password_hash=hash_password(password),
                )
            )
        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    try:
        _migrate()
    except Exception:
        import logging

        logging.getLogger("uvicorn.error").exception("Migration failed")
    _ensure_admin()
    yield


app = FastAPI(title="Extera Hub", lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")
app.state.templates = templates

app.include_router(public.router)
app.include_router(download.router)
app.include_router(admin.router)


@app.exception_handler(RedirectException)
async def redirect_exception_handler(
    request: Request, exc: RedirectException
):
    return RedirectResponse(exc.url, status_code=exc.status_code)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}
