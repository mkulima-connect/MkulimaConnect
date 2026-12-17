"""Basic validation for every user-supplied upload path.

These checks are deliberately conservative: allowlisted extensions and MIME
types, file-size caps, image dimension caps, and simple magic-byte checks.
Product images receive the additional AI moderation checks in
``products.moderation``.
"""

from __future__ import annotations

from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext_lazy as _
from PIL import Image, UnidentifiedImageError

MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
MAX_VIDEO_BYTES = 50 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
IMAGE_CONTENT_TYPES = {"image/jpeg", "image/pjpeg", "image/png", "image/webp", "image/gif"}
DOCUMENT_EXTENSIONS = {".pdf", ".doc", ".docx", ".jpg", ".jpeg", ".png"}
DOCUMENT_CONTENT_TYPES = IMAGE_CONTENT_TYPES | {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/octet-stream",
}
VIDEO_EXTENSIONS = {".mp4", ".m4v", ".mov", ".webm"}
VIDEO_CONTENT_TYPES = {"video/mp4", "video/quicktime", "video/webm", "application/octet-stream"}


def _read_bytes(uploaded_file) -> bytes:
    position = uploaded_file.tell()
    try:
        uploaded_file.seek(0)
        return uploaded_file.read()
    finally:
        uploaded_file.seek(position)


def _extension(uploaded_file) -> str:
    return Path(getattr(uploaded_file, "name", "") or "").suffix.lower()


def _content_type(uploaded_file) -> str:
    return (getattr(uploaded_file, "content_type", "") or "").split(";")[0].strip().lower()


def _image_bytes(data: bytes) -> None:
    if len(data) > MAX_IMAGE_BYTES:
        raise ValidationError(_("Image is too large. Please upload an image smaller than 8 MB."))
    try:
        with Image.open(__import__("io").BytesIO(data)) as image:
            image.verify()
        with Image.open(__import__("io").BytesIO(data)) as image:
            width, height = image.size
            if width * height > MAX_IMAGE_PIXELS or max(width, height) > 12000:
                raise ValidationError(_("Image dimensions are too large. Please upload a smaller image."))
            if (image.format or "").upper() not in {"JPEG", "PNG", "WEBP", "GIF"}:
                raise ValidationError(_("Unsupported image format. Use JPG, PNG, WEBP, or GIF."))
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValidationError(_("Upload a valid image file.")) from None


def validate_image_upload(uploaded_file):
    """Validate a profile, notification, or product image."""
    if not uploaded_file or not isinstance(uploaded_file, UploadedFile):
        return uploaded_file

    if _extension(uploaded_file) not in IMAGE_EXTENSIONS:
        raise ValidationError(_("Unsupported image format. Use JPG, PNG, WEBP, or GIF."))
    if _content_type(uploaded_file) and _content_type(uploaded_file) not in IMAGE_CONTENT_TYPES:
        raise ValidationError(_("Unsupported image format. Use JPG, PNG, WEBP, or GIF."))

    _image_bytes(_read_bytes(uploaded_file))
    return uploaded_file


def validate_document_upload(uploaded_file):
    """Validate business verification documents."""
    if not uploaded_file or not isinstance(uploaded_file, UploadedFile):
        return uploaded_file

    data = _read_bytes(uploaded_file)
    if len(data) > MAX_DOCUMENT_BYTES:
        raise ValidationError(_("Document is too large. Please upload a file smaller than 10 MB."))

    extension = _extension(uploaded_file)
    content_type = _content_type(uploaded_file)
    if extension not in DOCUMENT_EXTENSIONS:
        raise ValidationError(_("Unsupported document. Use PDF, DOC, DOCX, JPG, or PNG."))
    if content_type and content_type not in DOCUMENT_CONTENT_TYPES:
        raise ValidationError(_("Unsupported document. Use PDF, DOC, DOCX, JPG, or PNG."))

    if extension in {".jpg", ".jpeg", ".png"}:
        _image_bytes(data)
    elif extension == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise ValidationError(_("Upload a valid document file."))
    elif extension == ".doc":
        if not data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            raise ValidationError(_("Upload a valid document file."))
    elif extension == ".docx" and not data.startswith(b"PK\x03\x04"):
        raise ValidationError(_("Upload a valid document file."))

    return uploaded_file


def validate_video_upload(uploaded_file):
    """Validate admin notification videos."""
    if not uploaded_file or not isinstance(uploaded_file, UploadedFile):
        return uploaded_file

    data = _read_bytes(uploaded_file)
    if len(data) > MAX_VIDEO_BYTES:
        raise ValidationError(_("Video is too large. Please upload a file smaller than 50 MB."))

    extension = _extension(uploaded_file)
    content_type = _content_type(uploaded_file)
    if extension not in VIDEO_EXTENSIONS:
        raise ValidationError(_("Unsupported video. Use MP4, MOV, or WEBM."))
    if content_type and content_type not in VIDEO_CONTENT_TYPES:
        raise ValidationError(_("Unsupported video. Use MP4, MOV, or WEBM."))

    is_webm = data.startswith(b"\x1a\x45\xdf\xa3")
    is_mp4 = len(data) > 12 and data[4:8] == b"ftyp"
    if not (is_webm or is_mp4):
        raise ValidationError(_("Upload a valid video file."))

    return uploaded_file
