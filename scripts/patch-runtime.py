#!/usr/bin/env python3
"""Patches the pinned wii-recomp checkout for fixes it predates.

1. -D_FILE_OFFSET_BITS=64 on Windows. mingw-w64 keeps off_t and struct stat at 32 bits,
   so a .wrd disc image over 2 GB fails stat() with EOVERFLOW ("Value too large for
   defined data type") and the game never starts. Same two-line fix as upstream commit
   718e4636 on the windows-large-discs branch.
2. A connected controller passed its pointer to the player on every poll, even when its
   gyro and stick had not moved it. A pad's pointer sits at (0, 0), the middle, so that
   erased the mouse's pointer every few milliseconds and the game's cursor stayed in the
   middle. Now the pad's pointer is passed on only when the pad itself moved it.
3. gx_texture.c calls the HD texture loader (runtime-extra/hd_textures.c) after it decodes
   a texture, so a PNG in mods/textures named for that texture replaces it.

The REACH_X cursor-reach patch is NOT carried here: 177 was Mario Sports Mix's number
(its menus move the cursor 1.415 times pointer x). Wii Sports Resort's reach is unmeasured
— see runtime-extra/WSR-NOTES.md and GATE 3's pointer-only smoke.

Idempotent: running it twice changes nothing. Usage: patch-runtime.py <runtime folder>
"""
import sys
from pathlib import Path

ANCHOR = 'if sys.platform == "linux" and os.uname().machine == "aarch64":'
FIX = ('if WINDOWS:\n'
       '    # Without this, off_t and struct stat are 32 bits in mingw-w64: a .wrd over\n'
       '    # 2 GB fails stat() with EOVERFLOW and fseeko() past 2 GB fails silently.\n'
       '    FLAGS += " -D_FILE_OFFSET_BITS=64"\n')

PAD_FIELDS_ANCHOR = ('  PadPointer pointer;\n'
                     '  float accel[3], nunchuk_accel[3], gyro[3];')
PAD_FIELDS_FIX = ('  PadPointer pointer;\n'
                  '  float sent_x, sent_y;  // The pointer last passed on, so a pad at rest leaves the mouse alone.\n'
                  '  float accel[3], nunchuk_accel[3], gyro[3];')
PAD_CALL_ANCHOR = '  if (settings->pointer & (POINTER_GYRO | POINTER_STICK)) input_pointer(player, pad->pointer.x, pad->pointer.y);'
PAD_CALL_FIX = ('  // Only when the controller itself moved its pointer: a pad at rest sits at 0, 0\n'
                '  // (the middle), and writing that on every poll erased the mouse pointer.\n'
                '  if ((settings->pointer & (POINTER_GYRO | POINTER_STICK)) &&\n'
                '      (pad->pointer.x != pad->sent_x || pad->pointer.y != pad->sent_y)) {\n'
                '    pad->sent_x = pad->pointer.x;\n'
                '    pad->sent_y = pad->pointer.y;\n'
                '    input_pointer(player, pad->pointer.x, pad->pointer.y);\n'
                '  }')

GX_INCLUDE_ANCHOR = '#include "memory_watch.h"'
GX_INCLUDE_FIX = '#include "hd_textures.h"\n#include "memory_watch.h"'

EXTRACT_ANCHOR = '    subprocess.run([nodtool, "extract", "--validate", str(disc), str(unfinished)], check=True)'
SWING_INCLUDE_ANCHOR = '#include "cpu.h"\n#include "input.h"'
SWING_INCLUDE_FIX = '#include "cpu.h"\n#include "input.h"\n#include "wsr_swing.h"'
SWING_CALL_ANCHOR = ('  if (now < p->shake_until) out->accel[1] += (now / (SHAKE_SWING_MS * TICKS_PER_MS)) % 2 ? SHAKE_G : -SHAKE_G;\n'
                     '  pthread_mutex_unlock(&lock);')
SWING_CALL_FIX = ('  if (now < p->shake_until) out->accel[1] += (now / (SHAKE_SWING_MS * TICKS_PER_MS)) % 2 ? SHAKE_G : -SHAKE_G;\n'
                  '  // Button swings for Wii Sports Resort (runtime-extra/wsr_swing.c): the game reads every hit\n'
                  '  // from the MotionPlus gyro and the remote\'s accel, so a keyboard or a pad with no motion\n'
                  '  // gets the gesture added to the report here.\n'
                  '  wsr_swing_apply(player, out, now);\n'
                  '  pthread_mutex_unlock(&lock);')
EXTRACT_FIX = ('    try:\n'
               '        subprocess.run([nodtool, "extract", "--validate", str(disc), str(unfinished)], check=True)\n'
               '    except subprocess.CalledProcessError:\n'
               '        # A scrubbed WBFS (its junk blocks zeroed) fails nodtool\'s hash check even though the\n'
               '        # data the game reads is there. Extract it again without the check and say so.\n'
               '        print("Hash check failed; extracting again without --validate.")\n'
               '        shutil.rmtree(unfinished, ignore_errors=True)\n'
               '        subprocess.run([nodtool, "extract", str(disc), str(unfinished)], check=True)')
GX_HASH_ANCHOR = ('  if (memo && memo->key == identity) return texture;\n'
                  '  if (memo) memo->key = identity;')
GX_HASH_FIX = ('  if (memo && memo->key == identity) return texture;\n'
               '  if (memo) memo->key = identity;\n'
               '  const uint8_t *hd_source = source;\n'
               '  uint32_t hd_bytes = bytes;')
GX_RETURN_ANCHOR = ('  texture.width = width;\n'
                    '  texture.height = height;\n'
                    '  texture.levels = levels;\n'
                    '  texture.rgba = pixels;\n'
                    '  return texture;')
GX_RETURN_FIX = ('  HdTexture hd = hd_texture_apply(width, height, levels, format, pixels, hd_source, hd_bytes);\n'
                 '  if (hd.rgba) {\n'
                 '    texture.width = hd.width;\n'
                 '    texture.height = hd.height;\n'
                 '    texture.levels = hd.levels;\n'
                 '    texture.rgba = hd.rgba;\n'
                 '    return texture;\n'
                 '  }\n'
                 + GX_RETURN_ANCHOR)


def patch(runtime_dir):
    notes = []
    path = Path(runtime_dir) / "recomp/translate/build_file.py"
    text = path.read_text()
    if "FILE_OFFSET_BITS" in text:
        notes.append("already patched -D_FILE_OFFSET_BITS=64")
    elif ANCHOR not in text:
        raise SystemExit(f"patch-runtime: anchor missing in {path} (runtime checkout changed?)")
    else:
        path.write_text(text.replace(ANCHOR, FIX + ANCHOR, 1))
        notes.append("patched -D_FILE_OFFSET_BITS=64")

    pads = Path(runtime_dir) / "recomp/runtime/pads.c"
    text = pads.read_text()
    if "sent_x" in text:
        notes.append("already patched pads.c pointer")
    elif PAD_FIELDS_ANCHOR not in text or PAD_CALL_ANCHOR not in text:
        raise SystemExit(f"patch-runtime: pads.c anchors missing in {pads} (runtime checkout changed?)")
    else:
        text = text.replace(PAD_FIELDS_ANCHOR, PAD_FIELDS_FIX, 1)
        text = text.replace(PAD_CALL_ANCHOR, PAD_CALL_FIX, 1)
        pads.write_text(text)
        notes.append("patched pads.c pointer (a resting pad no longer erases the mouse)")

    gx = Path(runtime_dir) / "recomp/runtime/gx_texture.c"
    text = gx.read_text()
    if "hd_textures.h" in text:
        notes.append("already patched gx_texture.c HD textures")
    elif GX_INCLUDE_ANCHOR not in text or GX_HASH_ANCHOR not in text or GX_RETURN_ANCHOR not in text:
        raise SystemExit(f"patch-runtime: gx_texture.c anchors missing in {gx} (runtime checkout changed?)")
    else:
        text = text.replace(GX_INCLUDE_ANCHOR, GX_INCLUDE_FIX, 1)
        text = text.replace(GX_HASH_ANCHOR, GX_HASH_FIX, 1)
        text = text.replace(GX_RETURN_ANCHOR, GX_RETURN_FIX, 1)
        gx.write_text(text)
        notes.append("patched gx_texture.c HD textures")

    input_c = Path(runtime_dir) / "recomp/runtime/input.c"
    text = input_c.read_text()
    if "wsr_swing.h" in text:
        notes.append("already patched input.c button swings")
    elif SWING_INCLUDE_ANCHOR not in text or SWING_CALL_ANCHOR not in text:
        raise SystemExit(f"patch-runtime: input.c anchors missing in {input_c} (runtime checkout changed?)")
    else:
        text = text.replace(SWING_INCLUDE_ANCHOR, SWING_INCLUDE_FIX, 1)
        text = text.replace(SWING_CALL_ANCHOR, SWING_CALL_FIX, 1)
        input_c.write_text(text)
        notes.append("patched input.c button swings (runtime-extra/wsr_swing.c)")

    extract = Path(runtime_dir) / "recomp/tools/extract_disc.py"
    text = extract.read_text()
    if "extracting again without --validate" in text:
        notes.append("already patched extract_disc.py scrub fallback")
    elif EXTRACT_ANCHOR not in text:
        raise SystemExit(f"patch-runtime: extract_disc.py anchor missing in {extract} (runtime checkout changed?)")
    else:
        extract.write_text(text.replace(EXTRACT_ANCHOR, EXTRACT_FIX, 1))
        notes.append("patched extract_disc.py (a scrubbed disc extracts without --validate)")
    return "; ".join(notes)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-runtime.py <runtime folder>")
    print("patch-runtime:", patch(sys.argv[1]))
