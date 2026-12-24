import os
import re
import tempfile
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from slugify import slugify

BASE_MEDIA_DIR = Path(__file__).resolve().parent.parent.parent / "media"
TMP_MEDIA_DIR = Path(tempfile.gettempdir()) / "nexcart_media"
ALLOWED_UPLOAD_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
_SUBDIR_RE = re.compile(r"^[a-zA-Z0-9_-]+$")


async def save_upload_file(upload_file: UploadFile, sub_dir: str) -> str | None:
    if not upload_file or not upload_file.filename:
        return None
    if not _SUBDIR_RE.match(sub_dir):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid upload directory")

    ext = Path(upload_file.filename).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported image format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}",
        )

    content = await upload_file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Uploaded image exceeds the 5 MB limit",
        )

    filename = f"{uuid4().hex}{ext}"

    target_root = TMP_MEDIA_DIR if os.getenv("VERCEL") == "1" else BASE_MEDIA_DIR
    try:
        dir_path = target_root / sub_dir
        dir_path.mkdir(parents=True, exist_ok=True)
    except OSError:
        dir_path = TMP_MEDIA_DIR / sub_dir
        dir_path.mkdir(parents=True, exist_ok=True)

    file_path = dir_path / filename
    with file_path.open("wb") as f:
        f.write(content)

    return f"media/{sub_dir}/{filename}"


def generate_slug(text: str) -> str:
    return slugify(text)
