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


VI_INCLUDES_ANCHOR = '#include <stdint.h>\n#include <stdio.h>\n'
VI_INCLUDES_FIX = '#include <stdint.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n'
VI_LIMIT_ANCHOR = 'static uint64_t done_through;  // Half-lines since origin already passed, plus 1.'
VI_LIMIT_FIX = VI_LIMIT_ANCHOR + '''

// WII_RECOMP_FPS_LIMIT: the fields a second the screen's timing is held to. 60 keeps the
// game's own timing, 30 halves it, and 0 unlocks the frame rate: a field comes for each
// picture the game finishes, as fast as the computer draws, and every so many checks when
// no picture comes (a load). Any other number caps at that many fields a second.
unsigned gx_screen_copies_for_rate(void);  // gx_fifo.c: pictures copied to the screen.
static int fps_limit = -2;
static unsigned unlocked_pictures, unlocked_idle_polls;
static int fps_limit_read(void) {
  if (fps_limit == -2) {
    const char *asked = getenv("WII_RECOMP_FPS_LIMIT");
    fps_limit = 60;
    if (asked && *asked) {
      if (!strcmp(asked, "unlimited") || !strcmp(asked, "off")) fps_limit = 0;
      else {
        int value = atoi(asked);
        if (value >= 0 && value <= 1000) fps_limit = value;
      }
    }
  }
  return fps_limit;
}
static int unlocked_field_due(void) {
  if (!done_through) return 1;  // The first field starts the game.
  if (gx_screen_copies_for_rate() != unlocked_pictures) return 1;
  return unlocked_idle_polls >= 256;  // No picture for a while (a load): keep the fields coming.
}'''
VI_TIMING_ANCHOR = ('  if (field_rate > 59.0 && field_rate < 61.0) timing.half_line_ticks = TIME_BASE_HZ / DISPLAY_HZ / odd_lines;\n'
                    '  timing.known = 1;')
VI_TIMING_FIX = ('  if (field_rate > 59.0 && field_rate < 61.0) timing.half_line_ticks = TIME_BASE_HZ / DISPLAY_HZ / odd_lines;\n'
                 '  int limit = fps_limit_read();\n'
                 '  if (limit > 0 && limit != 60) timing.half_line_ticks = TIME_BASE_HZ / limit / odd_lines;\n'
                 '  timing.known = 1;')
VI_PRINT_ANCHOR = ('    fprintf(stderr, "vi: %u and %u half-lines a field, %u samples each, %.3f fields a second%s\\n", odd_lines, even_lines, width, rate,\n'
                   '            reg16(VI_CONTROL) & CONTROL_PROGRESSIVE ? ", progressive" : "");\n'
                   '  }\n'
                   '}')
VI_PRINT_FIX = ('    fprintf(stderr, "vi: %u and %u half-lines a field, %u samples each, %.3f fields a second%s\\n", odd_lines, even_lines, width, rate,\n'
                '            reg16(VI_CONTROL) & CONTROL_PROGRESSIVE ? ", progressive" : "");\n'
                '  }\n'
                '  if (limit != 60) {\n'
                '    if (limit == 0) fprintf(stderr, "vi: frame rate unlocked (WII_RECOMP_FPS_LIMIT=0), fields as fast as the computer draws\\n");\n'
                '    else fprintf(stderr, "vi: frame rate limited to %d fields a second (WII_RECOMP_FPS_LIMIT)\\n", limit);\n'
                '  }\n'
                '}')
VI_FIELD_RATE_ANCHOR = ('double vi_field_rate(void) {\n'
                        '  ensure_timing();\n'
                        '  return TIME_BASE_HZ / (timing.half_line_ticks * timing.odd_half_lines);\n'
                        '}')
VI_FIELD_RATE_FIX = ('double vi_field_rate(void) {\n'
                     '  ensure_timing();\n'
                     '  if (fps_limit_read() == 0) return 1000000.0;  // Unlocked: the graphics pacing follows the pictures, not fields.\n'
                     '  return TIME_BASE_HZ / (timing.half_line_ticks * timing.odd_half_lines);\n'
                     '}')
VI_UPDATE_ANCHOR = ('void vi_update(uint64_t now) {\n'
                    '  ensure_timing();\n'
                    "  uint64_t passed = half_lines_at(now) + 1;  // Half-lines up to and including now's.")
VI_UPDATE_FIX = ('void vi_update(uint64_t now) {\n'
                 '  ensure_timing();\n'
                 '  if (fps_limit_read() == 0) {\n'
                 '    // Unlocked: a field for each picture the game finishes, so the frame loop runs as\n'
                 '    // fast as it draws, and one every so many checks when no picture comes.\n'
                 '    if (!unlocked_field_due()) { unlocked_idle_polls++; return; }\n'
                 '    unlocked_pictures = gx_screen_copies_for_rate();\n'
                 '    unlocked_idle_polls = 0;\n'
                 '    uint32_t frame = timing.frame_half_lines;\n'
                 '    uint64_t from = done_through;\n'
                 '    done_through += timing.odd_half_lines;\n'
                 '    graphics_retrace(vi_field_rate());\n'
                 '    check_shown_picture();\n'
                 '    si_poll();\n'
                 '    for (int i = 0; i < INTERRUPT_COUNT; i++) {\n'
                 '      uint32_t value = reg32(VI_INTERRUPTS + (uint32_t)i * 4);\n'
                 '      if ((value & INTERRUPT_ENABLE) && from + ((interrupt_half_line(value) + frame - from % frame) % frame) < done_through) vi_display_interrupt(i);\n'
                 '    }\n'
                 '    return;\n'
                 '  }\n'
                 "  uint64_t passed = half_lines_at(now) + 1;  // Half-lines up to and including now's.")
VI_NEXT_DUE_ANCHOR = ('uint64_t vi_next_due(uint64_t now) {\n'
                      '  ensure_timing();\n'
                      '  if (!origin) return now;')
VI_NEXT_DUE_FIX = ('uint64_t vi_next_due(uint64_t now) {\n'
                   '  ensure_timing();\n'
                   '  if (fps_limit_read() == 0) return now + 1;  // Unlocked: a field is due at once.\n'
                   '  if (!origin) return now;')

GFX_COPIES_ANCHOR = 'int gx_screen_copy_went_to(uint32_t address) {'
GFX_COPIES_FIX = ('// Pictures copied to the screen so far, for the frame-rate unlock (vi.c): one field is\n'
                  "// given for each, so the game's frame loop runs as fast as it draws.\n"
                  'static _Atomic unsigned screen_copies_made;\n'
                  'unsigned gx_screen_copies_for_rate(void) { return atomic_load(&screen_copies_made); }\n\n'
                  + GFX_COPIES_ANCHOR)
GFX_COUNT_ANCHOR = ('    // The chip copies the picture out first, then clears for the next frame.\n'
                    '    if (data & (1u << COPY_TO_SCREEN_BIT)) {\n'
                    '      hold_for_field(gx.bp[BP_COPY_ADDRESS] << 5);')
GFX_COUNT_FIX = ('    // The chip copies the picture out first, then clears for the next frame.\n'
                 '    if (data & (1u << COPY_TO_SCREEN_BIT)) {\n'
                 '      atomic_fetch_add(&screen_copies_made, 1);\n'
                 '      hold_for_field(gx.bp[BP_COPY_ADDRESS] << 5);')

GXD_READOUT_ANCHOR = '''// With WII_RECOMP_FPS_LOG set, the frames shown in each second of real time.
static void log_frame_rate(void) {
  static int wanted = -1;
  static struct timespec second_began;
  static unsigned shown;
  if (wanted < 0) wanted = getenv("WII_RECOMP_FPS_LOG") != 0;
  if (!wanted) return;
  struct timespec now;
  clock_gettime(CLOCK_MONOTONIC, &now);
  if (!second_began.tv_sec) second_began = now;
  shown++;
  double seconds = (double)(now.tv_sec - second_began.tv_sec) + (now.tv_nsec - second_began.tv_nsec) / 1e9;
  if (seconds < 1) return;
  fprintf(stderr, "fps %.1f\\n", shown / seconds);
  shown = 0;
  second_began = now;
}'''
GXD_READOUT_FIX = '''// Each second, the frames shown: WII_RECOMP_FPS_LOG prints "fps N" to the log, and when
// WII_RECOMP_FPS_LIMIT is set (the launcher's Frame rate setting) the window's title shows
// the fps and the frame time in ms, so the number is seen to climb.
void (*gx_rate_sink)(double fps, double ms);  // window.c fills this in when it makes the window
static void log_frame_rate(void) {
  static int wanted = -1, readout = -1;
  static struct timespec second_began;
  static unsigned shown;
  if (wanted < 0) {
    wanted = getenv("WII_RECOMP_FPS_LOG") != 0;
    readout = getenv("WII_RECOMP_FPS_LIMIT") != 0;
  }
  if (!wanted && !readout) return;
  struct timespec now;
  clock_gettime(CLOCK_MONOTONIC, &now);
  if (!second_began.tv_sec) second_began = now;
  shown++;
  double seconds = (double)(now.tv_sec - second_began.tv_sec) + (now.tv_nsec - second_began.tv_nsec) / 1e9;
  if (seconds < 1) return;
  double fps = shown / seconds, ms = 1000.0 / (fps > 0 ? fps : 1);
  if (wanted) fprintf(stderr, "fps %.1f\\n", fps);
  if (readout && gx_rate_sink) gx_rate_sink(fps, ms);
  shown = 0;
  second_began = now;
}'''

WIN_INCLUDES_ANCHOR = '#include <signal.h>\n#include <stdio.h>\n#include <stdlib.h>'
WIN_INCLUDES_FIX = '#include <signal.h>\n#include <stdatomic.h>\n#include <stdio.h>\n#include <stdlib.h>'
WIN_STATE_ANCHOR = 'static GLFWwindow *window;\nstatic int frame_width, frame_height;'
WIN_STATE_FIX = WIN_STATE_ANCHOR + '''
// The frame-rate readout in the title, written from the drawing thread into the buffer
// not shown, and put on the window here by the thread that owns it. gx_rate_sink (defined
// in gx_draw.c) takes window_show_rate once this file has it, so the replay tool, which
// has no window.c, still links.
static char title_text[2][80];
static _Atomic int title_showing = -1;
extern void (*gx_rate_sink)(double fps, double ms);  // gx_draw.c
void window_show_rate(double fps, double ms);'''
WIN_FUNC_ANCHOR = 'struct GLFWwindow *window_handle(void) { return window; }'
WIN_FUNC_FIX = WIN_FUNC_ANCHOR + '''

// The frame rate and frame time for the window's title (gx_draw.c), when the Frame rate
// setting asks for the readout. Called from the drawing thread; window_run sets it.
void window_show_rate(double fps, double ms) {
  if (!window) return;
  int next = atomic_load(&title_showing) == 1 ? 0 : 1;
  snprintf(title_text[next], sizeof title_text[next], "Wii Recomp - %.1f fps, %.2f ms", fps, ms);
  atomic_store(&title_showing, next);
}'''
WIN_SINK_ANCHOR = '  gx_backend->window_ready(window);'
WIN_SINK_FIX = '  gx_rate_sink = window_show_rate;\n  gx_backend->window_ready(window);'
WIN_LOOP_ANCHOR = ('  while (!glfwWindowShouldClose(window) && !stop_signal) {\n'
                   '    glfwWaitEventsTimeout(pads_wait_seconds());\n'
                   '    pads_poll();\n'
                   '  }')
WIN_LOOP_FIX = ('  int title_shown = -1;\n'
                '  while (!glfwWindowShouldClose(window) && !stop_signal) {\n'
                '    int title = atomic_load(&title_showing);\n'
                '    if (title >= 0 && title != title_shown) { title_shown = title; glfwSetWindowTitle(window, title_text[title]); }\n'
                '    glfwWaitEventsTimeout(pads_wait_seconds());\n'
                '    pads_poll();\n'
                '  }')


ANISO_ANCHOR = ('  if (sampling->anisotropy && vk.max_anisotropy > 1 && !nearest_only) {\n'
                '    float wanted = (float)(1 << sampling->anisotropy);\n'
                '    info.anisotropyEnable = VK_TRUE;\n'
                '    info.maxAnisotropy = wanted < vk.max_anisotropy ? wanted : vk.max_anisotropy;\n'
                '  }')
ANISO_FIX = ('  // The Wii\'s chip tops out at 4x anisotropy; a PC does 16x. Every linearly filtered\n'
             '  // texture gets the device\'s full anisotropy, whatever the game asked for.\n'
             '  // WII_RECOMP_ANISO=off goes back to the game\'s own setting.\n'
             '  const char *aniso_asked = getenv("WII_RECOMP_ANISO");\n'
             '  int aniso_free = !(aniso_asked && !strcmp(aniso_asked, "off"));\n'
             '  if (!nearest_only && vk.max_anisotropy > 1 &&\n'
             '      (aniso_free ? (sampling->magnify_linear && sampling->minify_linear) : sampling->anisotropy)) {\n'
             '    float wanted = aniso_free ? vk.max_anisotropy : (float)(1 << sampling->anisotropy);\n'
             '    info.anisotropyEnable = VK_TRUE;\n'
             '    info.maxAnisotropy = wanted < vk.max_anisotropy ? wanted : vk.max_anisotropy;\n'
             '  }')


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

    # Frame-rate unlock, ported from the Mario Sports Mix port (same pinned runtime).
    vi = Path(runtime_dir) / "recomp/runtime/vi.c"
    text = vi.read_text()
    if "fps_limit_read" in text:
        notes.append("already patched vi.c frame-rate limit")
    elif (VI_INCLUDES_ANCHOR not in text or VI_LIMIT_ANCHOR not in text or VI_TIMING_ANCHOR not in text
          or VI_PRINT_ANCHOR not in text or VI_FIELD_RATE_ANCHOR not in text or VI_UPDATE_ANCHOR not in text
          or VI_NEXT_DUE_ANCHOR not in text):
        raise SystemExit(f"patch-runtime: vi.c anchors missing in {vi} (runtime checkout changed?)")
    else:
        for anchor, fix in ((VI_INCLUDES_ANCHOR, VI_INCLUDES_FIX), (VI_LIMIT_ANCHOR, VI_LIMIT_FIX), (VI_TIMING_ANCHOR, VI_TIMING_FIX),
                            (VI_PRINT_ANCHOR, VI_PRINT_FIX), (VI_FIELD_RATE_ANCHOR, VI_FIELD_RATE_FIX), (VI_UPDATE_ANCHOR, VI_UPDATE_FIX),
                            (VI_NEXT_DUE_ANCHOR, VI_NEXT_DUE_FIX)):
            text = text.replace(anchor, fix, 1)
        vi.write_text(text)
        notes.append("patched vi.c frame-rate limit (WII_RECOMP_FPS_LIMIT)")

    fifo = Path(runtime_dir) / "recomp/runtime/gx_fifo.c"
    text = fifo.read_text()
    if "gx_screen_copies_for_rate" in text:
        notes.append("already patched gx_fifo.c screen picture count")
    elif GFX_COPIES_ANCHOR not in text or GFX_COUNT_ANCHOR not in text:
        raise SystemExit(f"patch-runtime: gx_fifo.c anchors missing in {fifo} (runtime checkout changed?)")
    else:
        text = text.replace(GFX_COPIES_ANCHOR, GFX_COPIES_FIX, 1)
        text = text.replace(GFX_COUNT_ANCHOR, GFX_COUNT_FIX, 1)
        fifo.write_text(text)
        notes.append("patched gx_fifo.c screen picture count")

    draw = Path(runtime_dir) / "recomp/runtime/gx_draw.c"
    text = draw.read_text()
    if "gx_rate_sink" in text:
        notes.append("already patched gx_draw.c frame-rate readout")
    elif GXD_READOUT_ANCHOR not in text:
        raise SystemExit(f"patch-runtime: gx_draw.c anchors missing in {draw} (runtime checkout changed?)")
    else:
        draw.write_text(text.replace(GXD_READOUT_ANCHOR, GXD_READOUT_FIX, 1))
        notes.append("patched gx_draw.c frame-rate readout")

    win = Path(runtime_dir) / "recomp/runtime/window.c"
    text = win.read_text()
    if "window_show_rate" in text:
        notes.append("already patched window.c frame-rate readout")
    elif (WIN_INCLUDES_ANCHOR not in text or WIN_STATE_ANCHOR not in text or WIN_FUNC_ANCHOR not in text
          or WIN_LOOP_ANCHOR not in text or WIN_SINK_ANCHOR not in text):
        raise SystemExit(f"patch-runtime: window.c anchors missing in {win} (runtime checkout changed?)")
    else:
        for anchor, fix in ((WIN_INCLUDES_ANCHOR, WIN_INCLUDES_FIX), (WIN_STATE_ANCHOR, WIN_STATE_FIX), (WIN_FUNC_ANCHOR, WIN_FUNC_FIX),
                            (WIN_LOOP_ANCHOR, WIN_LOOP_FIX), (WIN_SINK_ANCHOR, WIN_SINK_FIX)):
            text = text.replace(anchor, fix, 1)
        win.write_text(text)
        notes.append("patched window.c frame-rate readout")
    vkpipe = Path(runtime_dir) / "recomp/runtime/gx_vulkan_pipeline.c"
    text = vkpipe.read_text()
    if "WII_RECOMP_ANISO" in text:
        notes.append("already patched gx_vulkan_pipeline.c anisotropy")
    elif ANISO_ANCHOR not in text:
        raise SystemExit(f"patch-runtime: gx_vulkan_pipeline.c anchor missing in {vkpipe} (runtime checkout changed?)")
    else:
        vkpipe.write_text(text.replace(ANISO_ANCHOR, ANISO_FIX, 1))
        notes.append("patched gx_vulkan_pipeline.c anisotropy (full 16x on filtered textures)")

    return "; ".join(notes)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-runtime.py <runtime folder>")
    print("patch-runtime:", patch(sys.argv[1]))
