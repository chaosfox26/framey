"""Says whether some bytes are a small, plain picture. Reads the first bytes only; draws nothing.

PNG, JPEG and WebP hold points and nothing else. SVG is refused, because it can hold scripts
and links to other places. The content decides, never a file's name.
"""

import re

NAME = re.compile(r"(?:[\w-][\w .@+-]{0,99}/){0,6}[\w-][\w .@+-]{0,99}\.(?:png|jpe?g|webp)", re.I)
MIME = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
ICON_BYTES, ICON_SIDE = 256 * 1024, 1024
# A JPEG may be drawn in passes, usually about ten. Thousands fit in a small file and take minutes.
JPEG_PASSES = 100
NOT_ONE = "it is not a PNG, JPEG or WebP picture"
DAMAGED = "the picture is damaged"


class ImageError(ValueError):
    pass


def icon_name(manifest):
    """The picture file that a plugin.json names, or "". A 1.0 plugin may use the field for anything."""
    name = manifest.get("icon") if isinstance(manifest, dict) else None
    return name if isinstance(name, str) and NAME.fullmatch(name) else ""


def _jpeg(data):
    """The size, found as real readers find it. What they would guess at is refused instead."""
    at = 2
    while data[at : at + 1] == b"\xff":
        while data[at + 1 : at + 2] == b"\xff":
            at += 1
        if at + 9 > len(data):
            break
        kind, size = data[at + 1], int.from_bytes(data[at + 2 : at + 4], "big")
        if kind < 0xC0 or 0xD0 <= kind <= 0xDA or size < 2:
            break  # Nothing with a length, or the picture itself, comes before the size.
        if kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):
            if data.count(b"\xff\xda") > JPEG_PASSES:
                raise ImageError("it is drawn in too many passes")
            high, wide = data[at + 5 : at + 7], data[at + 7 : at + 9]
            return int.from_bytes(wide, "big"), int.from_bytes(high, "big")
        at += 2 + size
    raise ImageError(DAMAGED)


def _webp(data):
    kind, body = data[12:16], data[20:30]
    if len(body) < 10:
        raise ImageError(DAMAGED)
    if kind == b"VP8X":
        return tuple(int.from_bytes(body[at : at + 3], "little") + 1 for at in (4, 7))
    if kind == b"VP8L":
        both = int.from_bytes(body[1:5], "little")
        return (both & 0x3FFF) + 1, (both >> 14 & 0x3FFF) + 1
    return tuple(int.from_bytes(body[at : at + 2], "little") & 0x3FFF for at in (6, 8))


def _measure(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        if len(data) < 33 or data[12:16] != b"IHDR":
            raise ImageError(DAMAGED)
        return "png", int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg", *_jpeg(data)
    if data[:4] == b"RIFF" and data[8:15] == b"WEBPVP8" and data[15:16] in (b"X", b"L", b" "):
        return "webp", *_webp(data)
    raise ImageError(NOT_ONE)


def check(data, most=ICON_BYTES, side=0, points=0):
    """The kind, width and height of a picture. Raises ImageError with a reason for people."""
    if len(data) > most:
        raise ImageError("it must be smaller than %d KB" % max(1, most // 1024))
    kind, width, height = _measure(data)
    if not width or not height:
        raise ImageError(DAMAGED)
    if side and max(width, height) > side:
        raise ImageError("it may be at most %d points wide and high" % side)
    if points and width * height > points:
        raise ImageError("it has too many points")
    return kind, width, height
