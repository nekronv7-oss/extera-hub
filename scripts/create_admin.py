"""Создание/обновление админа: python scripts/create_admin.py <username> <password>

Локально запускается как есть. На Render — в Shell (Render Dashboard -> Shell).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.auth import hash_password
from app.database import Base, SessionLocal, engine
from app.models import AdminUser


def main() -> None:
    if len(sys.argv) < 3:
        print("Usage: python scripts/create_admin.py <username> <password>")
        sys.exit(1)

    username = sys.argv[1]
    password = sys.argv[2]

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        user = db.query(AdminUser).filter(AdminUser.username == username).first()
        if user:
            user.password_hash = hash_password(password)
            print(f"Admin '{username}' updated.")
        else:
            db.add(AdminUser(username=username, password_hash=hash_password(password)))
            print(f"Admin '{username}' created.")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
