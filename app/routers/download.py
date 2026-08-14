import bcrypt
from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..context import build_context, get_settings
from ..database import get_db
from ..models import Plugin

router = APIRouter()


@router.get("/dl/{plugin_id}")
def download(
    plugin_id: int,
    request: Request,
    key: str | None = None,
    db: Session = Depends(get_db),
):
    plugin = db.get(Plugin, plugin_id)
    if plugin is None or not plugin.visible or not plugin.file:
        return Response(status_code=404)

    if plugin.is_protected:
        valid = False
        if key:
            for k in plugin.keys:
                if (
                    k.active
                    and (k.max_uses == 0 or k.used_count < k.max_uses)
                    and bcrypt.checkpw(
                        key.encode("utf-8"), k.key_hash.encode("utf-8")
                    )
                ):
                    valid = True
                    k.used_count += 1
                    break
        if not valid:
            settings = get_settings(db)
            ctx = build_context(
                request, db, settings, plugin=plugin, key_error=True
            )
            return request.app.state.templates.TemplateResponse(
                request, "plugin.html", ctx, status_code=403
            )

    plugin.download_count += 1
    db.commit()

    return Response(
        content=plugin.file,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{plugin.file_name}"',
            "Content-Length": str(plugin.file_size),
        },
    )
