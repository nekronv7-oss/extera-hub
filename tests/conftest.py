import os

os.environ["DATABASE_URL"] = "sqlite:///./test_shop.db"
os.environ["SECRET_KEY"] = "test-secret-key"

import pytest
from fastapi.testclient import TestClient

from app.auth import hash_password
from app.database import Base, engine, SessionLocal
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    from app.models import AdminUser

    if db.query(AdminUser).count() == 0:
        db.add(AdminUser(username="admin", password_hash=hash_password("secret")))
        db.commit()
    db.close()
    yield
    db = SessionLocal()
    db.query(AdminUser).delete()
    db.commit()
    db.close()
    engine.dispose()
    Base.metadata.drop_all(bind=engine)
    if os.path.exists("test_shop.db"):
        try:
            os.remove("test_shop.db")
        except PermissionError:
            pass


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db():
    session = SessionLocal()
    yield session
    session.close()
