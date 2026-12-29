"""Image moderation for farmer product uploads.

Blocks images that are unsafe, non-agricultural, or cannot be reviewed when
strict moderation is enabled. Uses OpenAI-compatible moderation/classification
endpoints when an API key is configured; otherwise falls back to local image
validation.
"""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass

import requests
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from PIL import Image, UnidentifiedImageError

from common.upload_validation import validate_image_upload

logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "MPO"}

# Categories treated as disallowed for this marketplace.
BLOCKED_CATEGORY_PREFIXES = (
    "sexual",
    "hate",
    "harassment",
    "illicit",
    "self-harm",
    "violence",
)

AGRICULTURE_REVIEW_PROMPT = (
    "You review images uploaded to a Tanzania agricultural marketplace. "
    "Answer with exactly one word: AGRICULTURE or BLOCKED. "
    "Return AGRICULTURE only for crops, livestock, farm produce, farm inputs, "
    "farm tools, harvesting, storage, or clearly farm-related business images. "
    "Return BLOCKED for pornography or sexual content, political affairs or "
    "campaigns, religious affairs or worship/political-religious content, "
    "weapons, drugs, hate, scams, people-focused non-farm selfies, or any "
    "content unrelated to agriculture or that may violate Tanzania social media laws."
)


@dataclass
class ModerationDecision:
    allowed: bool
    reason: str = ""


def _setting(name: str, default):
    return getattr(settings, name, default)


def _read_image_bytes(uploaded_file) -> bytes:
    pos = uploaded_file.tell()
    try:
        uploaded_file.seek(0)
        data = uploaded_file.read()
    finally:
        uploaded_file.seek(pos)
    return data


def _validate_image_bytes(data: bytes) -> Image.Image:
    if not data:
        raise ValidationError(_("Please upload a product image."))
    if len(data) > MAX_IMAGE_BYTES:
        raise ValidationError(_("Image is too large. Please upload an image smaller than 8 MB."))
    try:
        image = Image.open(__import__("io").BytesIO(data))
        image.verify()
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValidationError(_("Upload a valid image file.")) from None

    image = Image.open(__import__("io").BytesIO(data))
    image_format = (image.format or "").upper()
    if image_format not in ALLOWED_FORMATS:
        raise ValidationError(_("Unsupported image format. Use JPG, PNG, WEBP, or GIF."))
    return image


def _data_url(uploaded_file, data: bytes) -> str:
    content_type = (getattr(uploaded_file, "content_type", "") or "image/jpeg").split(";")[0]
    encoded = base64.b64encode(data).decode("ascii")
    return f"data:{content_type};base64,{encoded}"


def _request_json(url: str, api_key: str, payload: dict) -> dict:
    timeout = float(_setting("IMAGE_MODERATION_TIMEOUT", 20))
    response = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=timeout,
    )
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict):
        raise ValueError("invalid moderation response")
    return body


def _moderation_flagged(data: bytes, uploaded_file) -> ModerationDecision:
    api_key = _setting("OPENAI_API_KEY", "") or _setting("IMAGE_MODERATION_API_KEY", "")
    if not api_key:
        return ModerationDecision(True)

    base_url = (_setting("OPENAI_BASE_URL", "https://api.openai.com/v1") or "https://api.openai.com/v1").rstrip("/")
    model = _setting("IMAGE_MODERATION_MODEL", "omni-moderation-latest")
    image_url = _data_url(uploaded_file, data)

    body = _request_json(
        f"{base_url}/moderations",
        api_key,
        {
            "model": model,
            "input": [
                {
                    "type": "image_url",
                    "image_url": {"url": image_url},
                }
            ],
        },
    )

    results = body.get("results") or []
    result = results[0] if results else {}
    categories = result.get("categories") or {}
    if result.get("flagged"):
        for name, flagged in categories.items():
            lowered = str(name).lower()
            if flagged and any(lowered.startswith(prefix) for prefix in BLOCKED_CATEGORY_PREFIXES):
                return ModerationDecision(False, "unsafe")
        return ModerationDecision(False, "unsafe")
    return ModerationDecision(True)


def _agriculture_review(data: bytes, uploaded_file) -> ModerationDecision:
    api_key = _setting("OPENAI_API_KEY", "") or _setting("IMAGE_MODERATION_API_KEY", "")
    if not api_key:
        return ModerationDecision(True)

    base_url = (_setting("OPENAI_BASE_URL", "https://api.openai.com/v1") or "https://api.openai.com/v1").rstrip("/")
    model = _setting("IMAGE_CLASSIFICATION_MODEL", "gpt-6-luna")
    image_url = _data_url(uploaded_file, data)
    url = f"{base_url}/chat/completions"
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": AGRICULTURE_REVIEW_PROMPT},
                {"type": "image_url", "image_url": {"url": image_url}},
            ],
        }
    ]

    # Modern OpenAI chat models (GPT-5/6 and newer) require max_completion_tokens
    # and reject a custom temperature unless reasoning effort is "none". Disabling
    # reasoning keeps responses fast and prevents reasoning tokens from consuming
    # the entire completion budget on a one-word classification.
    payload = {
        "model": model,
        "reasoning_effort": "none",
        "max_completion_tokens": 64,
        "messages": messages,
    }
    try:
        body = _request_json(url, api_key, payload)
    except requests.HTTPError as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status != 400:
            raise
        # Endpoints that reject reasoning_effort still get max_completion_tokens
        # with enough headroom for reasoning tokens.
        try:
            body = _request_json(
                url,
                api_key,
                {
                    "model": model,
                    "max_completion_tokens": 1024,
                    "messages": messages,
                },
            )
        except requests.HTTPError as exc2:
            status2 = getattr(getattr(exc2, "response", None), "status_code", None)
            if status2 != 400:
                raise
            # Legacy or self-hosted OpenAI-compatible endpoints expect max_tokens.
            body = _request_json(
                url,
                api_key,
                {
                    "model": model,
                    "temperature": 0,
                    "max_tokens": 16,
                    "messages": messages,
                },
            )

    choices = body.get("choices") or []
    message = ((choices[0] or {}).get("message") or {}) if choices else {}
    raw_content = message.get("content")
    if isinstance(raw_content, list):
        content_text = " ".join(
            str(part.get("text", "")) for part in raw_content if isinstance(part, dict)
        )
    else:
        content_text = str(raw_content or "")
    content = content_text.strip().upper()
    normalized = content.strip("\"'`.,:; \n\r\t")
    if "BLOCKED" in normalized:
        return ModerationDecision(False, "not_agriculture")
    if normalized == "AGRICULTURE":
        return ModerationDecision(True)
    # Unclear response: fail closed only in strict mode.
    return ModerationDecision(not bool(_setting("IMAGE_MODERATION_REQUIRED", False)), "unclear")


def moderate_product_image(uploaded_file) -> None:
    """Raise ValidationError when an uploaded product image is not allowed."""
    if not uploaded_file:
        return

    validate_image_upload(uploaded_file)
    data = _read_image_bytes(uploaded_file)
    _validate_image_bytes(data)

    api_key = _setting("OPENAI_API_KEY", "") or _setting("IMAGE_MODERATION_API_KEY", "")
    required = bool(_setting("IMAGE_MODERATION_REQUIRED", False))

    if not api_key:
        if required:
            raise ValidationError(
                _("Image review is temporarily unavailable. Please try again later.")
            )
        return

    try:
        safety = _moderation_flagged(data, uploaded_file)
        if not safety.allowed:
            raise ValidationError(
                _(
                    "This image cannot be posted. Upload an agriculture-related image that follows "
                    "Tanzania social media laws and does not contain sexual, political, religious, "
                    "violent, or other harmful content."
                )
            )

        relevance = _agriculture_review(data, uploaded_file)
        if not relevance.allowed:
            if relevance.reason == "unclear" and not required:
                return
            raise ValidationError(
                _(
                    "This image cannot be posted because it is not clearly related to agriculture. "
                    "Please upload a photo of farm produce, crops, livestock, or farm inputs."
                )
            )
    except ValidationError:
        raise
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as exc:
        logger.warning("Product image moderation failed: %s", exc)
        if required:
            raise ValidationError(
                _("Image review could not be completed. Please try a different image or try again later.")
            ) from None
