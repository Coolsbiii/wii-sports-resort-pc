#!/usr/bin/env python3
"""Reads runtime shots and says what the screen is doing, for the CI play test.

The play test photographs the game every few seconds while the opening film plays. Two
shots a few seconds apart say whether the picture is moving (the film), or has stopped on
a still screen. A still screen that is mostly pale is the title sequence: the boot notices,
the "Wii Sports Resort" logo card and the title screen ("Press A and B together") all have
a broad pale panel across the lower half.

Usage:
  screen-state.py SHOT                  -> "title" or "other"
  screen-state.py SHOT LATER-SHOT       -> "moving" (picture changed), "title" (still and
                                           pale) or "still" (still, not pale)
  ... --stats                           -> also prints pale=<share> changed=<share>
  ... --thumb                           -> prints "thumb <hex>" (a 12x9 grey thumbnail) and
                                           stops: the thumbnail the title match is built from
Reads the runtime's binary PPM (P6) and the PNG scripts/ppm2png.py writes, stdlib only.
"""
import struct
import sys
import zlib
from pathlib import Path

THUMB_W, THUMB_H = 12, 9


def read_ppm(data):
    parts = data.split(b"\n", 3)
    if len(parts) < 4 or parts[0] != b"P6":
        return None
    width, height = (int(v) for v in parts[1].split())
    pixels = parts[3]
    if len(pixels) < width * height * 3:
        return None
    return width, height, pixels


def read_png(data):
    if not data[:8] == b"\x89PNG\r\n\x1a\n":
        return None
    width = height = depth = kind = None
    idat = []
    at = 8
    while at + 8 <= len(data):
        length, tag = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + length]
        at += 12 + length
        if tag == b"IHDR":
            width, height, depth, kind = struct.unpack(">IIBB", body[:10])
        elif tag == b"IDAT":
            idat.append(body)
        elif tag == b"IEND":
            break
    if not width or depth != 8 or kind not in (2, 6):
        return None
    channels = 3 if kind == 2 else 4
    raw = zlib.decompress(b"".join(idat))
    stride = width * channels
    rows = []
    prev = bytearray(stride)
    pos = 0
    for _ in range(height):
        kind_byte = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        if kind_byte == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 255
        elif kind_byte == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif kind_byte == 3:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif kind_byte == 4:
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pick = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pick) & 255
        rows.append(line)
        prev = line
    pixels = bytearray()
    if channels == 3:
        for line in rows:
            pixels += line
    else:
        for line in rows:
            for x in range(0, stride, 4):
                pixels += line[x:x + 3]
    return width, height, bytes(pixels)


def read_shot(path):
    data = Path(path).read_bytes()
    shot = read_ppm(data) or read_png(data)
    if not shot:
        raise SystemExit(f"{path}: not a PPM or PNG shot")
    return shot


def sample(width, height, rgb, y0, y1, step=4):
    for y in range(max(0, int(height * y0)), min(height, int(height * y1)), step):
        row = y * width * 3
        for x in range(0, width, step):
            at = row + x * 3
            yield rgb[at], rgb[at + 1], rgb[at + 2]


def pale_fraction(width, height, rgb):
    """How much of the band where the title's panel sits is pale (the panel and its text)."""
    total = pale = 0
    for r, g, b in sample(width, height, rgb, 0.55, 0.88):
        low = min(r, g, b)
        luma = (299 * r + 587 * g + 114 * b) // 1000
        total += 1
        if low > 150 and luma > 175:
            pale += 1
    return pale / total if total else 0.0


def changed_fraction(a, b):
    """The share of samples that differ clearly between two shots of the same size."""
    wa, ha, ra = a
    wb, hb, rb = b
    if (wa, ha) != (wb, hb):
        return 1.0
    total = changed = 0
    step = 4
    for y in range(0, ha, step):
        row = y * wa * 3
        for x in range(0, wa, step):
            at = row + x * 3
            total += 1
            if (abs(ra[at] - rb[at]) > 24 or abs(ra[at + 1] - rb[at + 1]) > 24
                    or abs(ra[at + 2] - rb[at + 2]) > 24):
                changed += 1
    return changed / total if total else 1.0


def thumbnail(width, height, rgb):
    """A 12x9 grey thumbnail: each cell the average luma of its block of the picture."""
    out = []
    for ty in range(THUMB_H):
        y0, y1 = ty * height // THUMB_H, (ty + 1) * height // THUMB_H
        for tx in range(THUMB_W):
            x0, x1 = tx * width // THUMB_W, (tx + 1) * width // THUMB_W
            total = count = 0
            for y in range(y0, y1, 2):
                row = y * width * 3
                for x in range(x0, x1, 2):
                    at = row + x * 3
                    total += (299 * rgb[at] + 587 * rgb[at + 1] + 114 * rgb[at + 2]) // 1000
                    count += 1
            out.append(total // count if count else 0)
    return out


def main(argv):
    stats = "--stats" in argv
    files = [a for a in argv[1:] if not a.startswith("--")]
    if not files:
        raise SystemExit("usage: screen-state.py SHOT [LATER-SHOT] [--stats] [--thumb]")
    shots = [read_shot(f) for f in files[:2]]
    if "--thumb" in argv:
        print("thumb " + "".join(f"{v:02x}" for v in thumbnail(*shots[0])))
        return
    pale = pale_fraction(*shots[0])
    if len(shots) > 1:
        changed = changed_fraction(shots[0], shots[1])
        if changed > 0.12:
            verdict = "moving"
        elif pale >= 0.38:
            verdict = "title"
        else:
            verdict = "still"
    else:
        changed = 0.0
        verdict = "title" if pale >= 0.38 else "other"
    print(verdict)
    if stats:
        print(f"pale={pale:.2f} changed={changed:.2f}")


if __name__ == "__main__":
    main(sys.argv)
