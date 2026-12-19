from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from engine.runtime import Problem

IMAGES = {".png", ".jpeg", ".jpg", ".bmp", ".webp", ".tif", ".tiff", ".tga"}
VIDEOS = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".gif"}
AUDIO = {".wav", ".ogg", ".mp3", ".flac", ".m4a", ".aac", ".opus", ".aiff"}
PIXELS = 16_777_216


def natural_key(path: Path):
    return [int(s) if s.isdigit() else s.casefold() for s in re.split(r"(\d+)", path.name)]


def open_image(path: Path):
    try:
        with Image.open(path) as source:
            if source.width * source.height > PIXELS or max(source.size) > 16384:
                raise Problem("单图上限为 1677 万像素", "Image exceeds 16.77 megapixels", path.name)
            return ImageOps.exif_transpose(source).convert("RGBA")
    except (UnidentifiedImageError, Image.DecompressionBombError, ValueError, OSError) as exc:
        raise Problem("无法打开图片", "Cannot open image", path.name) from exc


def thumb(image: Image.Image, maximum=128):
    image.thumbnail((maximum,maximum),Image.Resampling.LANCZOS)
    return image
