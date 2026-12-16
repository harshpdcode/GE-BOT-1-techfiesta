"""Upload validation and EXIF location privacy stripping."""

from __future__ import annotations

import io
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from PIL import Image

from apps.api.config import get_settings

ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


async def save_validated_upload(file: UploadFile, keep_exif_consent: bool = False) -> tuple[Path, bool]:
    """Validate image type/size, re-encode to strip EXIF metadata unless consented, and save locally."""
    settings = get_settings()
    suffix = Path(file.filename or "leaf.jpg").suffix.lower()
    if suffix not in ALLOWED_EXTS:
        raise HTTPException(status_code=400, detail=f"Unsupported image format '{suffix}'. Use JPG, PNG, or WebP.")

    raw = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty.")
    if len(raw) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Image exceeds {settings.max_upload_mb} MB limit.")

    try:
        with Image.open(io.BytesIO(raw)) as im:
            rgb = im.convert("RGB")
            if max(rgb.size) > 1600:
                rgb.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            out_name = f"scan_{uuid.uuid4().hex[:12]}.jpg"
            out_path = settings.uploads_dir / out_name
            save_kwargs = {"format": "JPEG", "quality": 90}
            exif_bytes = im.info.get("exif")
            if keep_exif_consent and exif_bytes:
                save_kwargs["exif"] = exif_bytes
                exif_stripped = False
            else:
                exif_stripped = True
            rgb.save(out_path, **save_kwargs)
            return out_path, exif_stripped
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid or unreadable image file: {exc}") from exc
