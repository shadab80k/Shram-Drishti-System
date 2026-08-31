"""Raw object serving (storage adapter URLs) - read only, key-confined."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from app.security import User, require_permission
from app.services.storage import get_storage

router = APIRouter(prefix="/storage", tags=["storage"])


@router.get("/{key_path:path}")
def serve_object(
    key_path: str,
    user: User = Depends(require_permission("documents.read")),
) -> Response:
    storage = get_storage()
    try:
        data = storage.get(key_path)
    except (KeyError, ValueError) as exc:
        raise HTTPException(404, f"Object not found: {key_path}") from exc
    media = "image/png" if key_path.endswith(".png") else "application/octet-stream"
    return Response(content=data, media_type=media)
