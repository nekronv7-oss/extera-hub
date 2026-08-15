import io
import os
import shutil

from starlette.datastructures import UploadFile

from app.auth import hash_password
from app.database import SessionLocal
from app.models import Category, DownloadKey, Plugin
from app import storage


def make_plugin(
    *, title="Test Plugin", protected=False, free=True, price=0
):
    db = SessionLocal()
    plugin = Plugin(
        title_ru=title,
        title_en=title,
        description_ru="desc ru",
        description_en="desc en",
        price=price,
        version="1.0",
        author="Tester",
        is_protected=protected,
        visible=True,
        file=b"PLUGIN-BYTES",
        file_name="plugin.zip",
        file_size=12,
    )
    db.add(plugin)
    db.commit()
    db.refresh(plugin)
    plugin_id = plugin.id
    db.close()
    return plugin_id


def test_home_returns_200(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "ExteraGram" in r.text


def test_catalog_returns_200(client):
    r = client.get("/catalog")
    assert r.status_code == 200


def test_admin_requires_auth(client):
    r = client.get("/admin", follow_redirects=False)
    assert r.status_code == 303
    assert "/admin/login" in r.headers["location"]


def test_free_download_increments_counter(client):
    db = SessionLocal()
    plugin_id = make_plugin()
    r = client.get(f"/dl/{plugin_id}")
    assert r.status_code == 200
    assert r.content == b"PLUGIN-BYTES"
    plugin = db.get(Plugin, plugin_id)
    assert plugin.download_count == 1
    db.close()


def test_protected_invalid_key_returns_403(client):
    db = SessionLocal()
    plugin_id = make_plugin(protected=True, price=100)
    db.close()
    r = client.get(f"/dl/{plugin_id}?key=WRONG")
    assert r.status_code == 403


def test_protected_valid_key_downloads(client):
    db = SessionLocal()
    plugin_id = make_plugin(protected=True, price=100)
    plain = "EXG-VALID-KEY"
    db.add(DownloadKey(plugin_id=plugin_id, key_hash=hash_password(plain)))
    db.commit()
    r = client.get(f"/dl/{plugin_id}?key={plain}")
    assert r.status_code == 200
    assert r.content == b"PLUGIN-BYTES"
    plugin = db.get(Plugin, plugin_id)
    assert plugin.download_count == 1
    key = db.query(DownloadKey).filter(DownloadKey.plugin_id == plugin_id).first()
    assert key.used_count == 1
    db.close()


def test_protected_no_key_returns_403(client):
    db = SessionLocal()
    plugin_id = make_plugin(protected=True, price=100)
    db.close()
    r = client.get(f"/dl/{plugin_id}")
    assert r.status_code == 403


def test_missing_plugin_returns_404(client):
    r = client.get("/dl/999999")
    assert r.status_code == 404


def test_admin_login_with_password(client):
    r = client.post(
        "/admin/login",
        data={"username": "admin", "password": "secret"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "admin_session" in r.headers.get("set-cookie", "")


def test_admin_login_wrong_password(client):
    r = client.post(
        "/admin/login",
        data={"username": "admin", "password": "nope"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "/admin/login" in r.headers["location"]


def test_plugin_page_visible(client):
    db = SessionLocal()
    pid = make_plugin(title="Cool Plugin", free=True)
    db.close()
    r = client.get(f"/plugin/{pid}")
    assert r.status_code == 200
    assert "Cool Plugin" in r.text


def test_large_file_stored_on_disk(client, monkeypatch):
    monkeypatch.setattr(storage, "MAX_DB_SIZE", 5)
    db = SessionLocal()
    pid = make_plugin(title="Big Plugin", free=True)
    db.close()

    data = b"BIG-PLUGIN-DATA" * 10
    upload = UploadFile(file=io.BytesIO(data), filename="big.plugin")

    db = SessionLocal()
    plugin = db.get(Plugin, pid)
    plugin.file = None
    plugin.file_size = 0
    storage.save_plugin_file(plugin, "big.plugin", upload)
    db.commit()
    in_db = plugin.file is not None
    db.close()

    assert in_db is False
    path = storage.disk_path(pid)
    assert os.path.exists(path)

    r = client.get(f"/dl/{pid}")
    assert r.status_code == 200
    assert r.content == data

    db = SessionLocal()
    plugin = db.get(Plugin, pid)
    storage.clear_plugin_file(plugin)
    db.commit()
    db.close()
    assert not os.path.exists(path)
    shutil.rmtree(storage.UPLOAD_DIR, ignore_errors=True)


def test_pinned_plugins_sort_first(client):
    db = SessionLocal()
    older = make_plugin(title="Pinned Plugin", free=True)
    newer = make_plugin(title="Fresh Plugin", free=True)
    plugin = db.get(Plugin, older)
    plugin.is_pinned = True
    db.commit()
    db.close()

    r = client.get("/catalog")
    assert r.status_code == 200
    assert r.text.index("Pinned Plugin") < r.text.index("Fresh Plugin")

    r = client.get("/")
    assert r.status_code == 200
    assert r.text.index("Pinned Plugin") < r.text.index("Fresh Plugin")
