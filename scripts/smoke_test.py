"""End-to-end smoke test: full admin workflow against a real (sqlite) DB."""

import os

if os.path.exists("smoke.db"):
    os.remove("smoke.db")

os.environ["DATABASE_URL"] = "sqlite:///./smoke.db"
os.environ["SECRET_KEY"] = "smoke-secret"

import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Plugin

Base.metadata.create_all(bind=engine)

with TestClient(app) as client:
    # login as admin (create via direct db)
    from app.auth import hash_password
    from app.models import AdminUser

    db = SessionLocal()
    db.add(AdminUser(username="admin", password_hash=hash_password("secret")))
    db.commit()
    db.close()

    r = client.post("/admin/login", data={"username": "admin", "password": "secret"}, follow_redirects=False)
    assert r.status_code == 303 and "/admin" in r.headers["location"], "login failed"

    r = client.get("/admin", follow_redirects=False)
    assert r.status_code == 200, "session not working"

    # create category
    r = client.post("/admin/categories/create", data={"name_ru": "Темы", "name_en": "Themes", "slug": "", "sort_order": 1}, follow_redirects=False)
    assert r.status_code == 303, "category create failed"

    # create plugin with file upload
    files = {
        "file": ("theme.zip", b"ZIPDATA", "application/zip"),
        "cover": ("cover.png", b"PNGDATA", "image/png"),
    }
    data = {
        "title_ru": "Тёмная тема", "title_en": "Dark Theme",
        "description_ru": "Описание", "description_en": "Description",
        "category_id": "1", "price": "150", "version": "2.1", "author": "Me",
        "is_protected": "true", "visible": "true",
    }
    r = client.post("/admin/plugins/create", data=data, files=files, follow_redirects=False)
    assert r.status_code == 303, "plugin create failed"

    # plugin page visible with price
    r = client.get("/plugin/1")
    assert r.status_code == 200 and "Тёмная тема" in r.text, "plugin page failed"

    # create a key
    r = client.post("/admin/plugins/1/keys/create", follow_redirects=False)
    assert r.status_code == 303 and "new_key=" in r.headers["location"], "key create failed"
    new_key = r.headers["location"].split("new_key=")[-1]

    # download without key -> 403
    assert client.get("/dl/1").status_code == 403
    # download with key -> 200
    r = client.get(f"/dl/1?key={new_key}")
    assert r.status_code == 200 and r.content == b"ZIPDATA", "protected download failed"

    # make free -> download works without key
    client.post("/admin/plugins/1/free", follow_redirects=False)
    r = client.get("/dl/1")
    assert r.status_code == 200, "free download failed"

    # counter grew
    db = SessionLocal()
    p = db.get(Plugin, 1)
    assert p.download_count >= 2, "counter wrong"
    db.close()

    # faq + settings
    r = client.post("/admin/faq/create", data={"question_ru": "Как установить?", "question_en": "How to install?", "answer_ru": "Ответ", "answer_en": "Answer", "sort_order": 0}, follow_redirects=False)
    assert r.status_code == 303
    r = client.get("/support")
    assert "Как установить?" in r.text, "support page failed"

    r = client.post("/admin/settings", data={"site_name_ru": "Плагинмаркет", "site_name_en": "Plugin Market", "telegram_link": "https://t.me/me", "email": "a@b.c", "default_language": "ru", "default_theme": "dark"}, follow_redirects=False)
    assert r.status_code == 303

    # homepage shows settings + plugin
    r = client.get("/")
    assert "Плагинмаркет" in r.text and "Тёмная тема" in r.text, "home failed"

engine.dispose()
print("SMOKE OK")
