"""Абстракция хранения файлов плагинов.

Гибридное хранение:
- файлы до MAX_DB_SIZE хранятся в PostgreSQL (bytea);
- файлы больше — на диске сервера в UPLOAD_DIR (экономим лимит
  бесплатной БД Render, отдаём потоково без загрузки в память).

Внимание: на бесплатном тарифе Render диск эфемерный — большие
файлы исчезают после передеплоя (нужно загрузить заново).
Для постоянного хранения больших файлов нужен S3/R2.
"""

import os

from fastapi import UploadFile

from .models import Plugin

UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "uploads")
MAX_DB_SIZE = int(os.environ.get("MAX_DB_SIZE", 5 * 1024 * 1024))  # 5 MB


def disk_path(plugin_id: int) -> str:
    return os.path.join(UPLOAD_DIR, str(plugin_id))


def _ensure_dir() -> None:
    os.makedirs(UPLOAD_DIR, exist_ok=True)


def save_plugin_file(
    plugin: Plugin, filename: str, source: UploadFile | bytes
) -> None:
    _ensure_dir()
    tmp = disk_path(plugin.id) + ".tmp"

    if isinstance(source, bytes):
        data = source
        size = len(data)
        if size <= MAX_DB_SIZE:
            plugin.file = data
            if os.path.exists(tmp):
                os.remove(tmp)
        else:
            plugin.file = None
            with open(tmp, "wb") as f:
                f.write(data)
    else:
        size = 0
        with open(tmp, "wb") as f:
            while True:
                chunk = source.file.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                size += len(chunk)
        if size <= MAX_DB_SIZE:
            with open(tmp, "rb") as f:
                plugin.file = f.read()
            os.remove(tmp)
        else:
            plugin.file = None

    plugin.file_name = filename
    plugin.file_size = size

    if size > MAX_DB_SIZE:
        final = disk_path(plugin.id)
        if os.path.exists(final):
            os.remove(final)
        os.replace(tmp, final)


def save_plugin_cover(plugin: Plugin, filename: str, data: bytes) -> None:
    plugin.cover_image = data
    plugin.cover_name = filename


def clear_plugin_file(plugin: Plugin) -> None:
    plugin.file = None
    plugin.file_name = ""
    plugin.file_size = 0
    path = disk_path(plugin.id)
    if os.path.exists(path):
        os.remove(path)


def clear_plugin_cover(plugin: Plugin) -> None:
    plugin.cover_image = None