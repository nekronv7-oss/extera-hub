from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from ..context import build_context, get_settings
from ..database import get_db
from ..models import Category, FaqItem, Plugin, SiteSettings

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def index(request: Request, db: Session = Depends(get_db)):
    settings = get_settings(db)
    latest = (
        db.query(Plugin)
        .filter(Plugin.visible.is_(True))
        .order_by(Plugin.is_pinned.desc(), Plugin.created_at.desc())
        .limit(6)
        .all()
    )
    ctx = build_context(request, db, settings, latest=latest)
    return request.app.state.templates.TemplateResponse(
        request, "index.html", ctx
    )


@router.get("/catalog", response_class=HTMLResponse)
def catalog(request: Request, db: Session = Depends(get_db)):
    settings = get_settings(db)
    plugins = (
        db.query(Plugin)
        .filter(Plugin.visible.is_(True))
        .order_by(Plugin.is_pinned.desc(), Plugin.created_at.desc())
        .all()
    )
    ctx = build_context(request, db, settings, plugins=plugins, active_cat=None)
    return request.app.state.templates.TemplateResponse(
        request, "catalog.html", ctx
    )


@router.get("/catalog/{slug}", response_class=HTMLResponse)
def catalog_by_category(
    slug: str, request: Request, db: Session = Depends(get_db)
):
    settings = get_settings(db)
    cat = db.query(Category).filter(Category.slug == slug).first()
    if cat is None:
        return request.app.state.templates.TemplateResponse(
            request, "404.html", build_context(request, db, settings),
            status_code=404,
        )
    plugins = (
        db.query(Plugin)
        .filter(Plugin.visible.is_(True), Plugin.category_id == cat.id)
        .order_by(Plugin.is_pinned.desc(), Plugin.created_at.desc())
        .all()
    )
    ctx = build_context(
        request, db, settings, plugins=plugins, active_cat=cat
    )
    return request.app.state.templates.TemplateResponse(
        request, "catalog.html", ctx
    )


@router.get("/plugin/{plugin_id}", response_class=HTMLResponse)
def plugin_page(
    plugin_id: int, request: Request, db: Session = Depends(get_db)
):
    settings = get_settings(db)
    plugin = db.get(Plugin, plugin_id)
    if plugin is None or not plugin.visible:
        return request.app.state.templates.TemplateResponse(
            request, "404.html", build_context(request, db, settings),
            status_code=404,
        )
    ctx = build_context(request, db, settings, plugin=plugin, key_error=False)
    return request.app.state.templates.TemplateResponse(
        request, "plugin.html", ctx
    )


@router.get("/cover/{plugin_id}")
def cover(plugin_id: int, db: Session = Depends(get_db)):
    plugin = db.get(Plugin, plugin_id)
    if plugin is None or not plugin.cover_image:
        return RedirectResponse("/static/img/placeholder.svg")
    from fastapi.responses import Response

    return Response(content=plugin.cover_image, media_type="image/png")


@router.get("/support", response_class=HTMLResponse)
def support(request: Request, db: Session = Depends(get_db)):
    settings = get_settings(db)
    faq = db.query(FaqItem).order_by(FaqItem.sort_order.asc(), FaqItem.id.asc()).all()
    ctx = build_context(request, db, settings, faq=faq)
    return request.app.state.templates.TemplateResponse(
        request, "support.html", ctx
    )


@router.get("/set-lang/{lang}")
def set_lang(lang: str, request: Request):
    if lang not in ("ru", "en"):
        lang = "ru"
    response = RedirectResponse(request.headers.get("referer", "/"), status_code=303)
    response.set_cookie(
        "lang", lang, max_age=60 * 60 * 24 * 365,
        path="/", httponly=True, samesite="lax",
    )
    return response
