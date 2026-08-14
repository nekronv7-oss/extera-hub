from fastapi import Request
from sqlalchemy.orm import Session

from .i18n import TRANSLATIONS
from .models import Category, SiteSettings

LANG_COOKIE = "lang"
THEME_COOKIE = "theme"


def get_settings(db: Session) -> SiteSettings:
    s = db.get(SiteSettings, 1)
    if s is None:
        s = SiteSettings(id=1)
        db.add(s)
        db.commit()
    return s


def build_context(
    request: Request, db: Session, settings: SiteSettings, **extra
) -> dict:
    lang = request.cookies.get(LANG_COOKIE, settings.default_language)
    if lang not in TRANSLATIONS:
        lang = "ru"
    theme = request.cookies.get(THEME_COOKIE, settings.default_theme)
    if theme not in ("dark", "light"):
        theme = "dark"

    translations = TRANSLATIONS.get(lang, TRANSLATIONS["ru"])

    def t(key: str) -> str:
        return translations.get(key, key)

    ctx = {
        "t": t,
        "lang": lang,
        "theme": theme,
        "settings": settings,
        "site_name": (
            settings.site_name_ru if lang == "ru" else settings.site_name_en
        ),
        "categories": (
            db.query(Category)
            .order_by(Category.sort_order.asc(), Category.id.asc())
            .all()
        ),
        "request": request,
    }
    ctx.update(extra)
    return ctx
