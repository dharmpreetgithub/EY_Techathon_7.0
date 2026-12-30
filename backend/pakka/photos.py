"""Checks on the photo file itself. Runs before any reader sees it, and costs nothing."""
from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 12 * 1024 * 1024
FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
# Starting values set on generated test images. Tune them on the staged photo set.
BLUR_BELOW = 60.0
DARK_BELOW = 45.0
Image.MAX_IMAGE_PIXELS = 60_000_000


class BadPhoto(ValueError):
    pass


@dataclass(frozen=True)
class PhotoCheck:
    sha256: str
    ext: str
    issues: list[str]
    sharpness: float
    brightness: float
    exif_time: datetime | None


def _exif_time(img: Image.Image, offset_minutes: int) -> datetime | None:
    exif = img.getexif()
    raw = exif.get_ifd(0x8769).get(0x9003) or exif.get(0x0132)
    try:
        local = datetime.strptime(str(raw), "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None
    return local.replace(tzinfo=timezone(timedelta(minutes=offset_minutes)))


def check(data: bytes, offset_minutes: int = 0) -> PhotoCheck:
    if len(data) > MAX_BYTES:
        raise BadPhoto("The photo is larger than 12 MB.")
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in FORMATS:
            raise BadPhoto("Use a JPG, PNG or WebP photo.")
        ext, taken = FORMATS[img.format], _exif_time(img, offset_minutes)
        grey = np.asarray(ImageOps.exif_transpose(img).convert("L"))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise BadPhoto("This file could not be opened as a photo.") from e
    scale = 1024 / max(grey.shape)
    if scale < 1:
        grey = cv2.resize(grey, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sharp, light = float(cv2.Laplacian(grey, cv2.CV_64F).var()), float(grey.mean())
    issues = []
    if light < DARK_BELOW:
        issues.append("dark")
    elif sharp < BLUR_BELOW:
        issues.append("blurred")
    return PhotoCheck(hashlib.sha256(data).hexdigest(), ext, issues, round(sharp, 1), round(light, 1), taken)
