"""Shared validation helpers for API input handling."""

import re

MAX_SEARCH_QUERY_LENGTH = 200
MAX_API_KEY_LENGTH = 512
MAX_FOLDER_PATH_LENGTH = 1000
MAX_IMAGE_PATH_LENGTH = 500
MAX_PIN_ID_LENGTH = 64
MAX_SERVER_ID_LENGTH = 128
MIN_YEAR = 1900
MAX_YEAR = 2100
MAX_ID = 2_147_483_647

VALID_IMAGE_SIZES = frozenset(
    {
        "w92",
        "w154",
        "w185",
        "w342",
        "w500",
        "w780",
        "original",
        "w300",
        "w1280",
        "h632",
    }
)


def is_valid_image_size(size: str) -> bool:
    """Return whether ``size`` is a supported TMDB image size."""
    return size in VALID_IMAGE_SIZES


def ensure_non_blank(value: str, field: str = "value") -> str:
    """Return ``value`` after rejecting None and blank strings."""
    if value is None or not value.strip():
        raise ValueError(f"{field} must not be blank")
    return value


def ensure_relative_path(value: str, field: str = "path") -> str:
    """Return a relative forward-slash path after rejecting unsafe values."""
    ensure_non_blank(value, field)
    if "\x00" in value:
        raise ValueError(f"{field} must not contain NUL bytes")
    if "\\" in value:
        raise ValueError(f"{field} must use forward slashes")
    if value.startswith("/"):
        raise ValueError(f"{field} must be relative")
    if ".." in value.split("/"):
        raise ValueError(f"{field} must not contain '..' segments")
    return value


def normalize_image_path(value: str) -> str:
    """Return a normalized TMDB image path after rejecting unsafe values."""
    ensure_non_blank(value, "image_path")
    if "\x00" in value:
        raise ValueError("image_path must not contain NUL bytes")
    if "\\" in value:
        raise ValueError("image_path must use forward slashes")

    normalized = value if value.startswith("/") else f"/{value}"
    if not re.fullmatch(r"/?[A-Za-z0-9._-]+", normalized):
        raise ValueError("image_path contains invalid characters")
    if ".." in normalized.split("/"):
        raise ValueError("image_path must not contain '..' segments")
    return normalized
