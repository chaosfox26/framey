"""Made-up pictures for tests: real PNG files, and the first bytes of JPEG and WebP files."""

import struct
import zlib


def png(width=64, height=64, colour=(80, 120, 230), extra=b""):
    """A whole PNG in one colour. extra goes in a chunk that every reader skips."""

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = (b"\0" + bytes(colour) * width) * height
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + (chunk(b"teSt", extra) if extra else b"")
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def _comment(data):
    return b"\xff\xfe" + struct.pack(">H", len(data) + 2) + data


def _frame(width, height):
    return b"\xff\xc2" + struct.pack(">HBHHB", 11, 8, height, width, 1) + b"\x01\x11\x00"


def jpeg(width, height, before=b"", after=b"", passes=1):
    """A JPEG without real content. before and after go around the size."""
    scan = b"\xff\xda" + struct.pack(">H", 8) + b"\x01\x01\x00\x00\x00\x00" + b"\x12\x34"
    start = b"\xff\xd8" + _comment(b"test") + before
    return start + _frame(width, height) + after + scan * passes + b"\xff\xd9"


def lying_jpeg(width, height):
    """Real readers skip a doubled FF. Whoever takes it for a marker reads C2 00 as a length and lands on 64 x 64."""
    start = 2 + len(_comment(b"test"))
    room = start + 2 + 0xC200 - (start + 1 + len(_frame(1, 1)) + 4)
    return jpeg(width, height, b"\xff", _comment(bytes(room) + _frame(64, 64) + bytes(40)))


def webp(width, height, kind=b"VP8X"):
    if kind == b"VP8X":
        body = bytes(4) + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    elif kind == b"VP8L":
        body = b"\x2f" + ((width - 1) | (height - 1) << 14).to_bytes(4, "little") + bytes(5)
    else:
        body = bytes(3) + b"\x9d\x01\x2a" + struct.pack("<HH", width, height)
    data = b"WEBP" + kind + struct.pack("<I", len(body)) + body
    return b"RIFF" + struct.pack("<I", len(data)) + data
