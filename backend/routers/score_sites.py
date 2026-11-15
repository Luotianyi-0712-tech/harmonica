"""``/api/score-sites/*`` router — online 简谱/吉他谱 search + image proxy.

Mounted by ``backend/main.py``. Keep this module free of imports from ``main`` so
tests can mount it on a bare FastAPI app::

    app = FastAPI()
    install_error_handlers(app)
    app.include_router(router)

All upstream/validation failures are converted to the project's unified
``ApiError`` JSON (``{code, message, detail, retryable, stage}``) instead of
leaking a 500/traceback. The origin site is treated as an untrusted external
service: the library module enforces HTTPS, host allow-lists, public-IP checks,
size caps and timeouts.
"""
from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import Response

from ..errors import ApiError
from ..library import score_sites as sites

router = APIRouter(prefix="/api/score-sites", tags=["score-sites"])

_ALLOWED_KINDS = "^(jianpu|jitapu|all)$"


def _api_error(exc: sites.ScoreSiteError) -> ApiError:
    return ApiError(exc.code, exc.status, exc.message, detail=exc.detail,
                    retryable=exc.retryable, stage="score-sites")


@router.get("/providers")
def api_providers():
    """List the configured score sites (currently jianpujia only)."""
    return {
        "schema": sites.SCHEMA,
        "providers": sites.providers(),
        "license_note": sites.LICENSE_NOTE,
        "store_note": sites.NO_STORE_NOTE,
    }


@router.get("/search")
def api_search(
        q: str = Query("", max_length=80),
        source: str = Query("jianpujia", max_length=40),
        kind: str = Query("jianpu", pattern=_ALLOWED_KINDS),
        limit: int = Query(12, ge=1, le=24)):
    """Search a provider server-side and parse the result page.

    ``items[].detail_url`` is the origin page (always safe to open in a new tab);
    the first few items also carry ``image_urls`` from a detail prefetch. The
    response never includes raw upstream HTML.
    """
    try:
        return sites.search(q, source=source, kind=kind, limit=limit)
    except sites.ScoreSiteError as exc:
        raise _api_error(exc) from exc


@router.get("/detail")
def api_detail(
        url: str = Query(..., min_length=1, max_length=600),
        source: str = Query("jianpujia", max_length=40)):
    """Return the image list for one jianpujia detail page."""
    try:
        item = sites.detail(url, source=source)
    except sites.ScoreSiteError as exc:
        raise _api_error(exc) from exc
    return {
        "schema": sites.SCHEMA,
        "item": item,
        "license_note": sites.LICENSE_NOTE,
        "store_note": sites.NO_STORE_NOTE,
    }


@router.get("/image")
def api_image(
        url: str = Query(..., min_length=1, max_length=600),
        source: str = Query("jianpujia", max_length=40)):
    """Proxy one allow-listed score image (SSRF-safe, 15 MB cap).

    Only hosts in the provider's image allow-list are accepted; the response is
    re-served with a whitelisted ``Content-Type`` and ``nosniff``. Nothing is
    written to disk.
    """
    try:
        image = sites.fetch_image(url, source=source)
    except sites.ScoreSiteError as exc:
        raise _api_error(exc) from exc
    filename = sites.image_filename(image["url"], image.get("content_type", ""))
    headers = {
        "Cache-Control": "private, max-age=600",
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'inline; filename="{filename}"',
        "X-Score-Site-Source": source,
    }
    return Response(content=image["content"],
                    media_type=image.get("content_type") or "application/octet-stream",
                    headers=headers)
