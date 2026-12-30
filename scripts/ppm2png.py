#!/usr/bin/env python3
"""Converts the runtime's shot files (binary PPM, P6) into PNG, stdlib only.

Usage: ppm2png.py shot-1.ppm [shot-2.ppm ...]  -> writes .png beside each.
"""
import struct
import sys
import zlib
from pathlib import Path


def read_ppm(path):
    """(width, height, rgb bytes) from a P6 file written by gx_shot.c."""
    data = path.read_bytes()
    parts = data.split(b"\n", 3)
    if len(parts) < 4 or parts[0] != b"P6":
        raise SystemExit(f"{path}: not a binary PPM")
    width, height = (int(v) for v in parts[1].split())
    pixels = parts[3]
    if len(pixels) < width * height * 3:
        raise SystemExit(f"{path}: truncated ({len(pixels)} bytes for {width}x{height})")
    return width, height, pixels


def png_chunk(kind, body):
    return (struct.pack(">I", len(body)) + kind + body
            + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF))


def png_bytes(width, height, rgb):
    stride = width * 3
    raw = b"".join(b"\x00" + rgb[y * stride:(y + 1) * stride] for y in range(height))
    return (b"\x89PNG\r\n\x1a\n"
            + png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + png_chunk(b"IDAT", zlib.compress(raw, 9))
            + png_chunk(b"IEND", b""))


if __name__ == "__main__":
    for name in sys.argv[1:]:
        source = Path(name)
        width, height, rgb = read_ppm(source)
        target = source.with_suffix(".png")
        target.write_bytes(png_bytes(width, height, rgb))
        print(f"{target}: {width}x{height}")
