from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import inspect, text

from .auth import RedirectException, hash_password
from .database import Base, SessionLocal, engine
from .models import AdminUser, FaqItem
from .routers import admin, download, public

DEFAULT_FAQ = [
    {
        "question_ru": "Как установить плагин?",
        "question_en": "How do I install a plugin?",
        "answer_ru": "Скачайте файл плагина (.plugin) с этой страницы, откройте ExteraGram, зайдите в настройки → Плагины и импортируйте скачанный файл. После этого включите плагин — он начнёт работать сразу.",
        "answer_en": "Download the plugin file (.plugin) from this page, open ExteraGram, go to Settings → Plugins and import the downloaded file. Then enable the plugin — it starts working immediately.",
    },
    {
        "question_ru": "Плагин платный. Как получить ключ доступа?",
        "question_en": "The plugin is paid. How do I get an access key?",
        "answer_ru": "Напишите нам в Telegram, оплатите плагин и получите ключ доступа. Ключ вводится на странице плагина в поле «У меня есть ключ». Один ключ рассчитан на ограниченное число активаций — не передавайте его другим.",
        "answer_en": "Message us on Telegram, pay for the plugin and receive an access key. Enter the key on the plugin page in the \"I have a key\" field. A key is limited to a set number of activations — do not share it.",
    },
    {
        "question_ru": "Плагин не работает после обновления ExteraGram. Что делать?",
        "question_en": "The plugin stopped working after an ExteraGram update. What should I do?",
        "answer_ru": "После обновления клиента некоторые плагины могут требовать обновления от автора. Проверьте раздел «Новые плагины» — обычно авторы выпускают совместимую версию. Если плагин перестал работать, отключите его в настройках и напишите нам.",
        "answer_en": "After a client update some plugins may need an update from the author. Check the \"Latest plugins\" section — authors usually release a compatible version. If the plugin stopped working, disable it in settings and message us.",
    },
    {
        "question_ru": "Можно ли вернуть деньги за плагин?",
        "question_en": "Can I get a refund for a plugin?",
        "answer_ru": "Да, если плагин не работает на вашем устройстве и мы не смогли решить проблему, вернём деньги в течение 7 дней с момента покупки. Напишите нам в Telegram с номером ключа.",
        "answer_en": "Yes — if the plugin doesn't work on your device and we couldn't resolve the issue, we'll refund within 7 days of purchase. Message us on Telegram with your key number.",
    },
]


def _seed_faq() -> None:
    db = SessionLocal()
    try:
        for item in DEFAULT_FAQ:
            exists = (
                db.query(FaqItem)
                .filter(FaqItem.question_ru == item["question_ru"])
                .first()
            )
            if exists is None:
                db.add(FaqItem(**item))
        db.commit()
    finally:
        db.close()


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
    _seed_faq()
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
