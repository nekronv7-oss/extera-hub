"""Абстракция хранения файлов плагинов.

Сейчас файлы лежат в PostgreSQL (bytea) — подходит для бесплатного
тарифа Render. Для перехода на S3/R2 достаточно заменить реализацию
двух функций, не трогая роутеры.
"""

from .models import Plugin


def save_plugin_file(plugin: Plugin, filename: str, data: bytes) -> None:
    plugin.file = data
    plugin.file_name = filename
    plugin.file_size = len(data)


def save_plugin_cover(plugin: Plugin, filename: str, data: bytes) -> None:
    plugin.cover_image = data
    plugin.cover_name = filename


def clear_plugin_file(plugin: Plugin) -> None:
    plugin.file = None
    plugin.file_name = ""
    plugin.file_size = 0


def clear_plugin_cover(plugin: Plugin) -> None:
    plugin.cover_image = None
