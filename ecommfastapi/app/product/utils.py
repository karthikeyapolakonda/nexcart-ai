import os
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile
from slugify import slugify

BASE_MEDIA_DIR = Path(__file__).resolve().parent.parent.parent / "media"
TMP_MEDIA_DIR = Path("/tmp/nexcart_media")


async def save_upload_file(upload_file: UploadFile, sub_dir: str) -> str | None:
    if not upload_file or not upload_file.filename:
        return None

    ext = Path(upload_file.filename).suffix
    filename = f"{uuid4().hex}{ext}"

    target_root = TMP_MEDIA_DIR if os.getenv("VERCEL") == "1" else BASE_MEDIA_DIR
    try:
        dir_path = target_root / sub_dir
        dir_path.mkdir(parents=True, exist_ok=True)
    except OSError:
        dir_path = TMP_MEDIA_DIR / sub_dir
        dir_path.mkdir(parents=True, exist_ok=True)

    file_path = dir_path / filename
    content = await upload_file.read()
    with file_path.open("wb") as f:
        f.write(content)

    return f"media/{sub_dir}/{filename}"


def generate_slug(text: str) -> str:
    return slugify(text)
