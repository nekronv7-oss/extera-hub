import re
import secrets

from fastapi import APIRouter, Depends, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from ..auth import (
    create_session_cookie,
    google_auth_url,
    google_exchange_code,
    hash_password,
    require_admin,
    verify_password,
)
from ..context import build_context, get_settings
from ..database import get_db
from ..models import AdminUser, Category, DownloadKey, FaqItem, Plugin, SiteSettings
from ..storage import (
    clear_plugin_cover,
    clear_plugin_file,
    save_plugin_cover,
    save_plugin_file,
)

router = APIRouter(prefix="/admin")


def _optional_int(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def admin_context(request: Request, db: Session, **extra) -> dict:
    from ..i18n import ADMIN_MSGS, ADMIN_UI

    msg = request.query_params.get("msg", "")
    err = request.query_params.get("err", "")
    theme_cookie = request.cookies.get("theme", "")
    ctx = {
        "request": request,
        "msg": ADMIN_MSGS.get(msg, msg),
        "err": ADMIN_MSGS.get(err, err),
        "ui": ADMIN_UI,
        "theme_cookie": theme_cookie,
        "theme": theme_cookie or "dark",
    }
    ctx.update(extra)
    return ctx


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    text = re.sub(r"[\s_]+", "-", text)
    return re.sub(r"-+", "-", text).strip("-")


def redirect(msg: str = "", err: str = "", url: str = "/admin") -> RedirectResponse:
    target = url
    if msg:
        target += ("&" if "?" in target else "?") + "msg=" + msg.replace(" ", "+")
    if err:
        target += ("&" if "?" in target else "?") + "err=" + err.replace(" ", "+")
    return RedirectResponse(target, status_code=303)


# ---------- Auth ----------


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db)):
    ctx = admin_context(
        request,
        db,
        google_url=google_auth_url(),
        err=request.query_params.get("err", ""),
    )
    return request.app.state.templates.TemplateResponse(
        request, "admin/login.html", ctx
    )


@router.post("/login")
def login(
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = db.query(AdminUser).filter(AdminUser.username == username).first()
    if user is None or not user.password_hash or not verify_password(password, user.password_hash):
        return redirect(err="invalid_credentials", url="/admin/login")
    response = RedirectResponse("/admin", status_code=303)
    response.set_cookie(
        "admin_session", create_session_cookie(user.id),
        max_age=60 * 60 * 24 * 14, path="/", httponly=True, samesite="lax",
    )
    return response


@router.get("/login/google")
def login_google():
    url = google_auth_url()
    if not url:
        return redirect(err="google_not_configured", url="/admin/login")
    return RedirectResponse(url)


@router.get("/login/google/callback")
async def login_google_callback(code: str, db: Session = Depends(get_db)):
    info = await google_exchange_code(code)
    if info is None or not info.get("sub"):
        return redirect(err="google_failed", url="/admin/login")
    user = db.query(AdminUser).filter(AdminUser.google_sub == info["sub"]).first()
    if user is None:
        return redirect(err="google_not_linked", url="/admin/login")
    response = RedirectResponse("/admin", status_code=303)
    response.set_cookie(
        "admin_session", create_session_cookie(user.id),
        max_age=60 * 60 * 24 * 14, path="/", httponly=True, samesite="lax",
    )
    return response


@router.post("/logout")
def logout():
    response = RedirectResponse("/admin/login", status_code=303)
    response.delete_cookie("admin_session")
    return response


# ---------- Dashboard ----------


@router.get("", response_class=HTMLResponse)
def dashboard(
    request: Request, db: Session = Depends(get_db), _=Depends(require_admin)
):
    total_downloads = sum(
        p[0] for p in db.query(Plugin.download_count).all()
    )
    counts = {
        "plugins": db.query(Plugin).count(),
        "categories": db.query(Category).count(),
        "faq": db.query(FaqItem).count(),
        "downloads": total_downloads,
    }
    return request.app.state.templates.TemplateResponse(
        request,
        "admin/dashboard.html",
        admin_context(request, db, counts=counts),
    )


# ---------- Categories ----------


@router.get("/categories", response_class=HTMLResponse)
def categories(
    request: Request, db: Session = Depends(get_db), _=Depends(require_admin)
):
    cats = db.query(Category).order_by(Category.sort_order.asc(), Category.id.asc()).all()
    return request.app.state.templates.TemplateResponse(
        request, "admin/categories.html", admin_context(request, db, cats=cats)
    )


@router.post("/categories/create")
def category_create(
    name_ru: str = Form(...),
    name_en: str = Form(...),
    slug: str = Form(""),
    sort_order: int = Form(0),
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    if not slug:
        slug = slugify(name_en) or slugify(name_ru) or "cat"
    if db.query(Category).filter(Category.slug == slug).first():
        return redirect(err="slug_exists", url="/admin/categories")
    db.add(Category(name_ru=name_ru, name_en=name_en, slug=slug, sort_order=sort_order))
    db.commit()
    return redirect(msg="category_created", url="/admin/categories")


@router.post("/categories/{cat_id}/update")
def category_update(
    cat_id: int,
    name_ru: str = Form(...),
    name_en: str = Form(...),
    slug: str = Form(""),
    sort_order: int = Form(0),
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    cat = db.get(Category, cat_id)
    if cat is None:
        return redirect(err="not_found", url="/admin/categories")
    if slug and slug != cat.slug:
        if db.query(Category).filter(Category.slug == slug).first():
            return redirect(err="slug_exists", url="/admin/categories")
        cat.slug = slug
    cat.name_ru, cat.name_en, cat.sort_order = name_ru, name_en, sort_order
    db.commit()
    return redirect(msg="category_updated", url="/admin/categories")


@router.post("/categories/{cat_id}/delete")
def category_delete(
    cat_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    cat = db.get(Category, cat_id)
    if cat is None:
        return redirect(err="not_found", url="/admin/categories")
    if db.query(Plugin).filter(Plugin.category_id == cat.id).count():
        return redirect(err="category_not_empty", url="/admin/categories")
    db.delete(cat)
    db.commit()
    return redirect(msg="category_deleted", url="/admin/categories")


# ---------- Plugins ----------


@router.get("/plugins", response_class=HTMLResponse)
def plugins(
    request: Request, db: Session = Depends(get_db), _=Depends(require_admin)
):
    rows = (
        db.query(Plugin)
        .order_by(Plugin.is_pinned.desc(), Plugin.created_at.desc())
        .all()
    )
    return request.app.state.templates.TemplateResponse(
        request, "admin/plugins.html", admin_context(request, db, plugins=rows)
    )


@router.get("/plugins/new", response_class=HTMLResponse)
def plugin_new(
    request: Request, db: Session = Depends(get_db), _=Depends(require_admin)
):
    cats = db.query(Category).order_by(Category.sort_order.asc()).all()
    return request.app.state.templates.TemplateResponse(
        request,
        "admin/plugin_form.html",
        admin_context(request, db, cats=cats, plugin=None, is_new=True),
    )


@router.post("/plugins/create")
async def plugin_create(
    request: Request,
    title_ru: str = Form(...),
    title_en: str = Form(...),
    description_ru: str = Form(""),
    description_en: str = Form(""),
    category_id: str | None = Form(None),
    price: int = Form(0),
    version: str = Form("1.0"),
    author: str = Form(""),
    is_protected: bool = Form(False),
    visible: bool = Form(False),
    cover: UploadFile | None = None,
    file: UploadFile | None = None,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    plugin = Plugin(
        title_ru=title_ru,
        title_en=title_en,
        description_ru=description_ru,
        description_en=description_en,
        category_id=_optional_int(category_id),
        price=price,
        version=version,
        author=author,
        is_protected=is_protected,
        visible=visible,
    )
    db.add(plugin)
    db.flush()

    if cover is not None and cover.filename:
        save_plugin_cover(plugin, cover.filename, await cover.read())
    if file is not None and file.filename:
        save_plugin_file(plugin, file.filename, await file.read())

    db.commit()
    return redirect(msg="plugin_created", url=f"/admin/plugins/{plugin.id}/edit")


@router.get("/plugins/{plugin_id}/edit", response_class=HTMLResponse)
def plugin_edit(
    plugin_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    plugin = db.get(Plugin, plugin_id)
    if plugin is None:
        return redirect(err="not_found", url="/admin/plugins")
    cats = db.query(Category).order_by(Category.sort_order.asc()).all()
    return request.app.state.templates.TemplateResponse(
        request,
        "admin/plugin_form.html",
        admin_context(request, db, cats=cats, plugin=plugin, is_new=False),
    )


@router.post("/plugins/{plugin_id}/update")
async def plugin_update(
    plugin_id: int,
    title_ru: str = Form(...),
    title_en: str = Form(...),
    description_ru: str = Form(""),
    description_en: str = Form(""),
    category_id: str | None = Form(None),
    price: int = Form(0),
    version: str = Form("1.0"),
    author: str = Form(""),
    is_protected: bool = Form(False),
    visible: bool = Form(False),
    remove_cover: bool = Form(False),
    remove_file: bool = Form(False),
    cover: UploadFile | None = None,
    file: UploadFile | None = None,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    plugin = db.get(Plugin, plugin_id)
    if plugin is None:
        return redirect(err="not_found", url="/admin/plugins")

    plugin.title_ru = title_ru
    plugin.title_en = title_en
    plugin.description_ru = description_ru
    plugin.description_en = description_en
    plugin.category_id = _optional_int(category_id)
    plugin.price = price
    plugin.version = version
    plugin.author = author
    plugin.is_protected = is_protected
    plugin.visible = visible

    if remove_cover:
        clear_plugin_cover(plugin)
    elif cover is not None and cover.filename:
        save_plugin_cover(plugin, cover.filename, await cover.read())

    if remove_file:
        clear_plugin_file(plugin)
    elif file is not None and file.filename:
        save_plugin_file(plugin, file.filename, await file.read())

    db.commit()
    return redirect(
        msg="plugin_updated", url=f"/admin/plugins/{plugin.id}/edit"
    )


@router.post("/plugins/{plugin_id}/delete")
def plugin_delete(
    plugin_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    plugin = db.get(Plugin, plugin_id)
    if plugin is None:
        return redirect(err="not_found", url="/admin/plugins")
    db.delete(plugin)
    db.commit()
    return redirect(msg="plugin_deleted", url="/admin/plugins")


@router.post("/plugins/{plugin_id}/free")
def plugin_free(
    plugin_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    plugin = db.get(Plugin, plugin_id)
    if plugin is None:
        return redirect(err="not_found", url="/admin/plugins")
    plugin.price = 0
    plugin.is_protected = False
    db.commit()
    return redirect(msg="plugin_made_free", url="/admin/plugins")


@router.post("/plugins/{plugin_id}/toggle")
def plugin_toggle(
    plugin_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    plugin = db.get(Plugin, plugin_id)
    if plugin is None:
        return redirect(err="not_found", url="/admin/plugins")
    plugin.visible = not plugin.visible
    db.commit()
    return redirect(msg="plugin_updated", url="/admin/plugins")


@router.post("/plugins/{plugin_id}/pin")
def plugin_pin(
    plugin_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    plugin = db.get(Plugin, plugin_id)
    if plugin is None:
        return redirect(err="not_found", url="/admin/plugins")
    plugin.is_pinned = not plugin.is_pinned
    db.commit()
    return redirect(msg="plugin_updated", url="/admin/plugins")


# ---------- Keys ----------


@router.get("/plugins/{plugin_id}/keys", response_class=HTMLResponse)
def keys_page(
    plugin_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    plugin = db.get(Plugin, plugin_id)
    if plugin is None:
        return redirect(err="not_found", url="/admin/plugins")
    keys = (
        db.query(DownloadKey)
        .filter(DownloadKey.plugin_id == plugin.id)
        .order_by(DownloadKey.created_at.desc())
        .all()
    )
    return request.app.state.templates.TemplateResponse(
        request,
        "admin/keys.html",
        admin_context(request, db, plugin=plugin, keys=keys, new_key=request.query_params.get("new_key", "")),
    )


@router.post("/plugins/{plugin_id}/keys/create")
def key_create(
    plugin_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
    max_uses: int = Form(0),
):
    plugin = db.get(Plugin, plugin_id)
    if plugin is None:
        return redirect(err="not_found", url="/admin/plugins")
    plain = "EXG-" + secrets.token_urlsafe(10).upper()
    db.add(
        DownloadKey(
            plugin_id=plugin.id,
            key_hash=hash_password(plain),
            max_uses=max(max_uses, 0),
        )
    )
    db.commit()
    return redirect(
        url=f"/admin/plugins/{plugin.id}/keys?new_key={plain}"
    )


@router.post("/keys/{key_id}/toggle")
def key_toggle(
    key_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    k = db.get(DownloadKey, key_id)
    if k is None:
        return redirect(err="not_found", url="/admin/plugins")
    k.active = not k.active
    db.commit()
    return redirect(url=f"/admin/plugins/{k.plugin_id}/keys")


@router.post("/keys/{key_id}/delete")
def key_delete(
    key_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    k = db.get(DownloadKey, key_id)
    if k is None:
        return redirect(err="not_found", url="/admin/plugins")
    plugin_id = k.plugin_id
    db.delete(k)
    db.commit()
    return redirect(url=f"/admin/plugins/{plugin_id}/keys")


# ---------- FAQ ----------


@router.get("/faq", response_class=HTMLResponse)
def faq(
    request: Request, db: Session = Depends(get_db), _=Depends(require_admin)
):
    items = db.query(FaqItem).order_by(FaqItem.sort_order.asc(), FaqItem.id.asc()).all()
    return request.app.state.templates.TemplateResponse(
        request, "admin/faq.html", admin_context(request, db, items=items)
    )


@router.post("/faq/create")
def faq_create(
    question_ru: str = Form(...),
    question_en: str = Form(...),
    answer_ru: str = Form(""),
    answer_en: str = Form(""),
    sort_order: int = Form(0),
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    db.add(
        FaqItem(
            question_ru=question_ru,
            question_en=question_en,
            answer_ru=answer_ru,
            answer_en=answer_en,
            sort_order=sort_order,
        )
    )
    db.commit()
    return redirect(msg="faq_created", url="/admin/faq")


@router.post("/faq/{item_id}/update")
def faq_update(
    item_id: int,
    question_ru: str = Form(...),
    question_en: str = Form(...),
    answer_ru: str = Form(""),
    answer_en: str = Form(""),
    sort_order: int = Form(0),
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    item = db.get(FaqItem, item_id)
    if item is None:
        return redirect(err="not_found", url="/admin/faq")
    item.question_ru, item.question_en = question_ru, question_en
    item.answer_ru, item.answer_en = answer_ru, answer_en
    item.sort_order = sort_order
    db.commit()
    return redirect(msg="faq_updated", url="/admin/faq")


@router.post("/faq/{item_id}/delete")
def faq_delete(
    item_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    item = db.get(FaqItem, item_id)
    if item is None:
        return redirect(err="not_found", url="/admin/faq")
    db.delete(item)
    db.commit()
    return redirect(msg="faq_deleted", url="/admin/faq")


# ---------- Settings ----------


@router.get("/settings", response_class=HTMLResponse)
def settings_page(
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
):
    settings = get_settings(db)
    return request.app.state.templates.TemplateResponse(
        request,
        "admin/settings.html",
        admin_context(request, db, settings=settings, admin=admin,
                       google_url=google_auth_url(),
                       google_linked=bool(admin.google_sub)),
    )


@router.post("/settings")
def settings_update(
    site_name_ru: str = Form(...),
    site_name_en: str = Form(...),
    telegram_link: str = Form(""),
    email: str = Form(""),
    default_language: str = Form("ru"),
    default_theme: str = Form("dark"),
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    settings = get_settings(db)
    settings.site_name_ru = site_name_ru
    settings.site_name_en = site_name_en
    settings.telegram_link = telegram_link
    settings.email = email
    settings.default_language = default_language
    settings.default_theme = default_theme
    db.commit()
    return redirect(msg="settings_saved", url="/admin/settings")


@router.post("/settings/password")
def settings_password(
    current_password: str = Form(...),
    new_password: str = Form(...),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
):
    if not admin.password_hash or not verify_password(current_password, admin.password_hash):
        return redirect(err="invalid_credentials", url="/admin/settings")
    admin.password_hash = hash_password(new_password)
    db.commit()
    return redirect(msg="password_changed", url="/admin/settings")


@router.get("/settings/link-google")
async def settings_link_google(
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
):
    url = google_auth_url("/admin/settings/link-google/callback")
    if not url:
        return redirect(err="google_not_configured", url="/admin/settings")
    return RedirectResponse(url)


@router.get("/settings/link-google/callback")
async def settings_link_google_callback(
    code: str,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
):
    info = await google_exchange_code(code, "/admin/settings/link-google/callback")
    if info is None or not info.get("sub"):
        return redirect(err="google_failed", url="/admin/settings")
    if db.query(AdminUser).filter(AdminUser.google_sub == info["sub"]).first():
        return redirect(err="google_already_linked", url="/admin/settings")
    admin.google_sub = info["sub"]
    admin.google_email = info.get("email", "")
    db.commit()
    return redirect(msg="google_linked", url="/admin/settings")
