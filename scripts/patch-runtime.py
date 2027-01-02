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
4. The picture filter (WII_RECOMP_FILTER: fxaa, sharp, fxaa+sharp) and a mip LOD bias
   (WII_RECOMP_MIP_BIAS), both in the Vulkan backend, plus full anisotropy on filtered
   textures and the frame-rate limit (WII_RECOMP_FPS_LIMIT), ported from the Mario Sports
   Mix port on the same runtime.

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


MIP_ANCHOR = ('    .maxLod = sampling->mip_mode == GX_MIP_NONE ? NO_MIPMAP_MAX_LOD : (float)sampling->max_level / LEVEL_STEPS,\n'
              '  };')
MIP_FIX = MIP_ANCHOR + r"""
  // WII_RECOMP_MIP_BIAS: negative keeps more of the bigger mip levels (sharper), positive
  // smooths. A sampler's bias is left at 0 on the Mac, where Metal has none.
#ifndef __APPLE__
  static float mip_bias = -100;
  if (mip_bias == -100) {
    const char *asked = getenv("WII_RECOMP_MIP_BIAS");
    mip_bias = asked && *asked ? (float)atof(asked) : 0.0f;
    if (mip_bias < -3) mip_bias = -3;
    if (mip_bias > 3) mip_bias = 3;
    if (mip_bias != 0) fprintf(stderr, "vulkan: mip LOD bias %.2f (WII_RECOMP_MIP_BIAS)\n", mip_bias);
  }
  info.mipLodBias = mip_bias;
#endif"""

POST_ANCHOR = ('  samplers[slot].key = key;\n'
               '  samplers[slot].sampler = create_sampler(sampling, nearest_only);\n'
               '  if (!sampler_count++) first_sampler = samplers[slot].sampler;\n'
               '  return samplers[slot].sampler;\n'
               '}')
POST_FIX = POST_ANCHOR + r"""

// The picture filter (gx_vulkan.c: WII_RECOMP_FILTER): one full-screen triangle drawn
// over the finished picture through a sampler of its own. Its shaders compile like the
// game's, but its pipeline is its own: no vertex input, no blend, no depth. The fragment
// shader does FXAA (blending along the edge where luma jumps) and/or an unsharp mask.
static const char *const post_vertex_source =
  "layout(location = 0) out vec2 uv;\n"
  "void main() {\n"
  "  vec2 corner = vec2(float((gl_VertexIndex << 1) & 2), float(gl_VertexIndex & 2));\n"
  "  gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0);\n"
  "  uv = corner;\n"
  "}\n";
static const char *const post_fragment_source =
  "layout(push_constant) uniform Filter { vec4 texel; vec4 params; } f;\n"
  "layout(set = 0, binding = 0) uniform sampler2D u_source;\n"
  "layout(location = 0) in vec2 uv;\n"
  "layout(location = 0) out vec4 out_color;\n"
  "float luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }\n"
  "vec3 rgb_at(vec2 p) { return texture(u_source, p).rgb; }\n"
  "void main() {\n"
  "  vec2 t = f.texel.xy;\n"
  "  vec3 c = rgb_at(uv);\n"
  "  vec3 result = c;\n"
  "  if (f.params.x > 0.5) {\n"
  "    float lm = luma(c);\n"
  "    float l_n = luma(rgb_at(uv + vec2(0.0, -t.y))), l_s = luma(rgb_at(uv + vec2(0.0, t.y)));\n"
  "    float l_w = luma(rgb_at(uv + vec2(-t.x, 0.0))), l_e = luma(rgb_at(uv + vec2(t.x, 0.0)));\n"
  "    float l_min = min(lm, min(min(l_n, l_s), min(l_w, l_e)));\n"
  "    float l_max = max(lm, max(max(l_n, l_s), max(l_w, l_e)));\n"
  "    float range = l_max - l_min;\n"
  "    if (range > max(0.03125, l_max * 0.125)) {\n"
  "      vec2 grad = vec2(l_e - l_w, l_s - l_n);\n"
  "      float glen = length(grad);\n"
  "      if (glen > 1e-5) {\n"
  "        vec2 dir = vec2(-grad.y, grad.x) / glen;\n"
  "        vec3 acc = c * 2.0;\n"
  "        float wsum = 2.0, w = 1.0;\n"
  "        for (int i = 1; i <= 4; i++) {\n"
  "          vec2 o = dir * (t * (float(i) * 0.5));\n"
  "          acc += (rgb_at(uv + o) + rgb_at(uv - o)) * w;\n"
  "          wsum += 2.0 * w;\n"
  "          w *= 0.75;\n"
  "        }\n"
  "        result = mix(c, acc / wsum, clamp(0.85 - range * 0.5, 0.25, 0.8));\n"
  "      }\n"
  "    }\n"
  "  }\n"
  "  if (f.params.y > 0.5) {\n"
  "    vec3 blur = (rgb_at(uv + vec2(-t.x, 0.0)) + rgb_at(uv + vec2(t.x, 0.0)) + rgb_at(uv + vec2(0.0, -t.y)) + rgb_at(uv + vec2(0.0, t.y))) * 0.25;\n"
  "    result = clamp(result + (result - blur) * f.params.y, 0.0, 1.0);\n"
  "  }\n"
  "  out_color = vec4(result, 1.0);\n"
  "}\n";

// Compiles one of the filter's shaders to a module of its own: a failure is reported and
// leaves the picture unfiltered, never stops the game.
static VkShaderModule post_stage_module(int kind, const char *text) {
  static char source[TEXT_BYTES];
  size_t bytes = full_text(source, sizeof source, text);
  shaderc_shader_kind shaderc_kind = kind == GX_STAGE_VERTEX ? shaderc_vertex_shader : shaderc_fragment_shader;
  shaderc_compilation_result_t result = shaderc_compile_into_spv(compiler, source, bytes, shaderc_kind, "wii-recomp", "main", options);
  if (shaderc_result_get_compilation_status(result) != shaderc_compilation_status_success) {
    fprintf(stderr, "vulkan: picture filter shader failed: %s\n", shaderc_result_get_error_message(result));
    shaderc_result_release(result);
    return VK_NULL_HANDLE;
  }
  const uint32_t *code = (const uint32_t *)shaderc_result_get_bytes(result);
  uint32_t code_bytes = (uint32_t)shaderc_result_get_length(result);
  VkShaderModuleCreateInfo info = {.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = code_bytes, .pCode = code};
  VkShaderModule module = VK_NULL_HANDLE;
  VkResult made = vkCreateShaderModule(vk.device, &info, 0, &module);
  shaderc_result_release(result);
  if (made != VK_SUCCESS) {
    fprintf(stderr, "vulkan: picture filter shader module failed: %d\n", (int)made);
    return VK_NULL_HANDLE;
  }
  return module;
}

VkPipeline vk_post_pipeline(VkRenderPass render_pass, VkPipelineLayout layout) {
  static VkPipeline made;
  static VkRenderPass made_for_pass;
  static VkPipelineLayout made_for_layout;
  static int failed;
  if (made && made_for_pass == render_pass && made_for_layout == layout) return made;
  if (failed) return VK_NULL_HANDLE;
  VkShaderModule vertex = post_stage_module(GX_STAGE_VERTEX, post_vertex_source);
  VkShaderModule fragment = vertex ? post_stage_module(GX_STAGE_FRAGMENT, post_fragment_source) : VK_NULL_HANDLE;
  if (!fragment) {
    if (vertex) vkDestroyShaderModule(vk.device, vertex, 0);
    failed = 1;
    return VK_NULL_HANDLE;
  }
  VkPipelineShaderStageCreateInfo stage_info[2] = {
    {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_VERTEX_BIT, .module = vertex, .pName = "main"},
    {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_FRAGMENT_BIT, .module = fragment, .pName = "main"},
  };
  VkPipelineVertexInputStateCreateInfo input = {.sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
  VkPipelineInputAssemblyStateCreateInfo assembly = {.sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,
                                                     .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST};
  VkPipelineViewportStateCreateInfo viewport = {.sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, .viewportCount = 1, .scissorCount = 1};
  VkPipelineRasterizationStateCreateInfo raster = {.sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, .polygonMode = VK_POLYGON_MODE_FILL,
                                                   .cullMode = VK_CULL_MODE_NONE, .frontFace = VK_FRONT_FACE_COUNTER_CLOCKWISE, .lineWidth = 1};
  VkPipelineMultisampleStateCreateInfo multisample = {.sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, .rasterizationSamples = VK_SAMPLE_COUNT_1_BIT};
  VkPipelineDepthStencilStateCreateInfo depth = {.sType = VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO};
  VkPipelineColorBlendAttachmentState blend = {.colorWriteMask = VK_COLOR_COMPONENT_R_BIT | VK_COLOR_COMPONENT_G_BIT | VK_COLOR_COMPONENT_B_BIT | VK_COLOR_COMPONENT_A_BIT};
  VkPipelineColorBlendStateCreateInfo blending = {.sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO, .attachmentCount = 1, .pAttachments = &blend};
  static const VkDynamicState dynamics[] = {VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR};
  VkPipelineDynamicStateCreateInfo dynamic = {.sType = VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO, .dynamicStateCount = 2, .pDynamicStates = dynamics};
  VkGraphicsPipelineCreateInfo info = {
    .sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, .stageCount = 2, .pStages = stage_info, .pVertexInputState = &input,
    .pInputAssemblyState = &assembly, .pViewportState = &viewport, .pRasterizationState = &raster, .pMultisampleState = &multisample,
    .pDepthStencilState = &depth, .pColorBlendState = &blending, .pDynamicState = &dynamic, .layout = layout, .renderPass = render_pass,
  };
  VkResult created = vkCreateGraphicsPipelines(vk.device, VK_NULL_HANDLE, 1, &info, 0, &made);
  vkDestroyShaderModule(vk.device, vertex, 0);
  vkDestroyShaderModule(vk.device, fragment, 0);
  if (created != VK_SUCCESS) {
    fprintf(stderr, "vulkan: picture filter pipeline failed: %d\n", (int)created);
    made = VK_NULL_HANDLE;
    failed = 1;
    return VK_NULL_HANDLE;
  }
  made_for_pass = render_pass;
  made_for_layout = layout;
  return made;
}"""

VKH_DECL_ANCHOR = 'VkSampler vk_sampler_find(const GxSampling *sampling, int depth);'
VKH_DECL_FIX = VKH_DECL_ANCHOR + '\nVkPipeline vk_post_pipeline(VkRenderPass render_pass, VkPipelineLayout layout);  // gx_vulkan.c: the picture filter.'

FILTER_BLIT_ANCHOR = 'static void blit_to_window(VkCommandBuffer commands, uint32_t image_index, const GxRectangle *from) {'
FILTER_CODE = r"""// The picture filter (WII_RECOMP_FILTER): fxaa, sharp, fxaa+sharp, or off. A full-screen
// pass draws the finished picture onto an image of its own through a shader that smooths
// the stair-steps along edges (FXAA) and/or sharpens (an unsharp mask), and that image is
// what goes to the window. Off, the picture goes straight to the window as before.
// WII_RECOMP_FILTER_AMOUNT sets the sharpen strength (0.1 to 2, 0.6 by default).
enum { FILTER_OFF, FILTER_FXAA, FILTER_SHARP, FILTER_BOTH };
static int filter_mode = -1;  // Read from the environment once.
static float filter_sharpen = 0.6f;
static VkImage filter_images[FRAMES_IN_FLIGHT];
static VkDeviceMemory filter_memories[FRAMES_IN_FLIGHT];
static VkImageView filter_views[FRAMES_IN_FLIGHT];
static VkFramebuffer filter_framebuffers[FRAMES_IN_FLIGHT];
static VkRenderPass filter_pass;
static VkDescriptorSetLayout filter_set_layout;
static VkPipelineLayout filter_layout;
static VkDescriptorPool filter_pool;
static VkDescriptorSet filter_sets[FRAMES_IN_FLIGHT];
static VkPipeline filter_pipeline;

static int filter_wanted(void) {
  if (filter_mode >= 0) return filter_mode;
  filter_mode = FILTER_OFF;
  const char *asked = getenv("WII_RECOMP_FILTER");
  if (asked && *asked) {
    if (!strcmp(asked, "fxaa")) filter_mode = FILTER_FXAA;
    else if (!strcmp(asked, "sharp")) filter_mode = FILTER_SHARP;
    else if (!strcmp(asked, "fxaa+sharp") || !strcmp(asked, "sharp+fxaa")) filter_mode = FILTER_BOTH;
    else if (strcmp(asked, "off") && strcmp(asked, "0"))
      fprintf(stderr, "vulkan: WII_RECOMP_FILTER=%s isn't off, fxaa, sharp or fxaa+sharp, so the picture is not filtered\n", asked);
  }
  const char *amount = getenv("WII_RECOMP_FILTER_AMOUNT");
  if (amount && *amount) {
    float value = (float)atof(amount);
    if (value > 0 && value <= 2) filter_sharpen = value;
  }
  if (filter_mode)
    fprintf(stderr, "vulkan: picture filter %s, sharpen %.2f (WII_RECOMP_FILTER)\n",
            filter_mode == FILTER_FXAA ? "fxaa" : filter_mode == FILTER_SHARP ? "sharp" : "fxaa+sharp", filter_sharpen);
  return filter_mode;
}

// Made on the first picture shown: one image, view, framebuffer and set for each frame
// in flight, so a frame never writes an image the card may still be reading for another.
// Returns 0 when the filter cannot be built; the picture then goes unfiltered.
static int filter_make(void) {
  if (filter_images[0]) return filter_pipeline != VK_NULL_HANDLE;
  static const VkComponentMapping plain = {VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_IDENTITY};
  VkAttachmentDescription attachment = {.format = COLOR_FORMAT, .samples = VK_SAMPLE_COUNT_1_BIT, .loadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
                                        .storeOp = VK_ATTACHMENT_STORE_OP_STORE, .stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
                                        .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE, .initialLayout = VK_IMAGE_LAYOUT_UNDEFINED,
                                        .finalLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL};
  VkAttachmentReference color = {0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
  VkSubpassDescription subpass = {.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS, .colorAttachmentCount = 1, .pColorAttachments = &color};
  VkRenderPassCreateInfo pass = {.sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO, .attachmentCount = 1, .pAttachments = &attachment,
                                 .subpassCount = 1, .pSubpasses = &subpass};
  vk_check(vkCreateRenderPass(vk.device, &pass, 0, &filter_pass), "creating the picture filter render pass");
  VkDescriptorSetLayoutBinding binding = {0, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_FRAGMENT_BIT, 0};
  VkDescriptorSetLayoutCreateInfo set_layout = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, .bindingCount = 1, .pBindings = &binding};
  vk_check(vkCreateDescriptorSetLayout(vk.device, &set_layout, 0, &filter_set_layout), "creating the picture filter set layout");
  VkPushConstantRange push = {VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT, 0, 32};
  VkPipelineLayoutCreateInfo layout = {.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .setLayoutCount = 1, .pSetLayouts = &filter_set_layout,
                                       .pushConstantRangeCount = 1, .pPushConstantRanges = &push};
  vk_check(vkCreatePipelineLayout(vk.device, &layout, 0, &filter_layout), "creating the picture filter layout");
  VkDescriptorPoolSize size = {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, FRAMES_IN_FLIGHT};
  VkDescriptorPoolCreateInfo pool = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, .maxSets = FRAMES_IN_FLIGHT, .poolSizeCount = 1, .pPoolSizes = &size};
  vk_check(vkCreateDescriptorPool(vk.device, &pool, 0, &filter_pool), "creating the picture filter pool");
  VkSamplerCreateInfo sampler = {.sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO, .magFilter = VK_FILTER_LINEAR, .minFilter = VK_FILTER_LINEAR,
                                 .mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST, .addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
                                 .addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, .addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE};
  VkSampler filter_sampler;
  vk_check(vkCreateSampler(vk.device, &sampler, 0, &filter_sampler), "creating the picture filter sampler");
  for (int i = 0; i < FRAMES_IN_FLIGHT; i++) {
    vk_create_image(COLOR_FORMAT, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT, EFB_PIXEL_WIDTH, EFB_PIXEL_HEIGHT, 1,
                    &filter_images[i], &filter_memories[i]);
    filter_views[i] = vk_create_view(filter_images[i], COLOR_FORMAT, VK_IMAGE_ASPECT_COLOR_BIT, 1, plain);
    VkFramebufferCreateInfo framebuffer = {.sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO, .renderPass = filter_pass,
                                           .attachmentCount = 1, .pAttachments = &filter_views[i], .width = EFB_PIXEL_WIDTH,
                                           .height = EFB_PIXEL_HEIGHT, .layers = 1};
    vk_check(vkCreateFramebuffer(vk.device, &framebuffer, 0, &filter_framebuffers[i]), "creating the picture filter framebuffer");
    VkDescriptorSetAllocateInfo allocate = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, .descriptorPool = filter_pool,
                                            .descriptorSetCount = 1, .pSetLayouts = &filter_set_layout};
    vk_check(vkAllocateDescriptorSets(vk.device, &allocate, &filter_sets[i]), "allocating a picture filter set");
    VkDescriptorImageInfo source = {filter_sampler, vk.efb_color_view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
    VkWriteDescriptorSet write = {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = filter_sets[i], .dstBinding = 0, .descriptorCount = 1,
                                  .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, .pImageInfo = &source};
    vkUpdateDescriptorSets(vk.device, 1, &write, 0, 0);
  }
  filter_pipeline = vk_post_pipeline(filter_pass, filter_layout);
  if (!filter_pipeline) {
    fprintf(stderr, "vulkan: picture filter failed to build, so the picture goes unfiltered\n");
    return 0;
  }
  return 1;
}

typedef struct { float texel[4]; float params[4]; } FilterPush;

// Filters the finished picture (in vk.efb_color, in the attachment layout) into this
// frame's filter image, which ends ready to be read as a blit's source. 0 when off.
static int filter_picture(VkCommandBuffer commands, int frame_index) {
  int mode = filter_wanted();
  if (!mode) return 0;
  if (!filter_make()) {
    filter_mode = FILTER_OFF;
    return 0;
  }
  barrier(commands, vk.efb_color, VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
          COLOR_ATTACHMENT_STAGE, VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, VK_ACCESS_SHADER_READ_BIT);
  VkClearValue clear = {.color = {{0, 0, 0, 1}}};
  VkRenderPassBeginInfo begin = {.sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, .renderPass = filter_pass,
                                 .framebuffer = filter_framebuffers[frame_index], .renderArea = {{0, 0}, {EFB_PIXEL_WIDTH, EFB_PIXEL_HEIGHT}},
                                 .clearValueCount = 1, .pClearValues = &clear};
  vkCmdBeginRenderPass(commands, &begin, VK_SUBPASS_CONTENTS_INLINE);
  vkCmdBindPipeline(commands, VK_PIPELINE_BIND_POINT_GRAPHICS, filter_pipeline);
  VkViewport full = {0, 0, (float)EFB_PIXEL_WIDTH, (float)EFB_PIXEL_HEIGHT, 0, 1};
  VkRect2D whole = {{0, 0}, {EFB_PIXEL_WIDTH, EFB_PIXEL_HEIGHT}};
  vkCmdSetViewport(commands, 0, 1, &full);
  vkCmdSetScissor(commands, 0, 1, &whole);
  vkCmdBindDescriptorSets(commands, VK_PIPELINE_BIND_POINT_GRAPHICS, filter_layout, 0, 1, &filter_sets[frame_index], 0, 0);
  FilterPush values = {{1.0f / (float)EFB_PIXEL_WIDTH, 1.0f / (float)EFB_PIXEL_HEIGHT, (float)EFB_PIXEL_WIDTH, (float)EFB_PIXEL_HEIGHT},
                       {(mode == FILTER_FXAA || mode == FILTER_BOTH) ? 1.0f : 0.0f, (mode == FILTER_SHARP || mode == FILTER_BOTH) ? filter_sharpen : 0.0f, 0, 0}};
  vkCmdPushConstants(commands, filter_layout, VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof values, &values);
  vkCmdDraw(commands, 3, 1, 0, 0);
  vkCmdEndRenderPass(commands);
  barrier(commands, vk.efb_color, VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
          VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, VK_ACCESS_SHADER_READ_BIT, COLOR_ATTACHMENT_STAGE, COLOR_ATTACHMENT_ACCESS);
  return 1;
}

"""

BLIT_ANCHOR = r"""static void blit_to_window(VkCommandBuffer commands, uint32_t image_index, const GxRectangle *from) {
  VkImage image = vk.swap_images[image_index];
  barrier(commands, image, VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
          VK_PIPELINE_STAGE_TRANSFER_BIT, 0, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_ACCESS_TRANSFER_WRITE_BIT);
  efb_color_to_source(commands);
  VkImageBlit blit = {.srcSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, .dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}};
  blit_areas(from, (int)vk.swap_extent.width, (int)vk.swap_extent.height, blit.srcOffsets, blit.dstOffsets);
  vkCmdBlitImage(commands, vk.efb_color, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &blit, VK_FILTER_LINEAR);
  efb_color_to_target(commands);
  barrier(commands, image, VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR,
          VK_PIPELINE_STAGE_TRANSFER_BIT, VK_ACCESS_TRANSFER_WRITE_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, 0);
}"""
BLIT_FIX = r"""static void blit_to_window(VkCommandBuffer commands, uint32_t image_index, const GxRectangle *from, VkImage filtered) {
  VkImage image = vk.swap_images[image_index];
  barrier(commands, image, VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
          VK_PIPELINE_STAGE_TRANSFER_BIT, 0, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_ACCESS_TRANSFER_WRITE_BIT);
  if (!filtered) efb_color_to_source(commands);
  VkImageBlit blit = {.srcSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, .dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}};
  blit_areas(from, (int)vk.swap_extent.width, (int)vk.swap_extent.height, blit.srcOffsets, blit.dstOffsets);
  vkCmdBlitImage(commands, filtered ? filtered : vk.efb_color, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &blit, VK_FILTER_LINEAR);
  if (!filtered) efb_color_to_target(commands);
  barrier(commands, image, VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR,
          VK_PIPELINE_STAGE_TRANSFER_BIT, VK_ACCESS_TRANSFER_WRITE_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, 0);
}"""

SHOWQ_ANCHOR = ('    int slot = vk_window_take_slot();\n'
                '    if (slot >= 0) {\n'
                '      efb_color_to_source(frame->draw);\n'
                '      vk_window_copy_picture(frame->draw, slot, vk.efb_color);\n'
                '      efb_color_to_target(frame->draw);\n'
                '      vk_frame_submit(frame, VK_NULL_HANDLE, vk_window_copied(slot));')
SHOWQ_FIX = ('    int slot = vk_window_take_slot();\n'
             '    if (slot >= 0) {\n'
             '      int slot_frame = (int)(frame - vk.frames);\n'
             '      if (filter_picture(frame->draw, slot_frame)) {\n'
             '        vk_window_copy_picture(frame->draw, slot, filter_images[slot_frame]);\n'
             '      } else {\n'
             '        efb_color_to_source(frame->draw);\n'
             '        vk_window_copy_picture(frame->draw, slot, vk.efb_color);\n'
             '        efb_color_to_target(frame->draw);\n'
             '      }\n'
             '      vk_frame_submit(frame, VK_NULL_HANDLE, vk_window_copied(slot));')

SWAP_ANCHOR = ('    vk_window_test_stall(frame->draw);\n'
               '    blit_to_window(frame->draw, image_index, from);')
SWAP_FIX = ('    vk_window_test_stall(frame->draw);\n'
            '    int swap_frame = (int)(frame - vk.frames);\n'
            '    int filtered = filter_picture(frame->draw, swap_frame);\n'
            '    blit_to_window(frame->draw, image_index, from, filtered ? filter_images[swap_frame] : VK_NULL_HANDLE);')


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

    text = vkpipe.read_text()
    if "WII_RECOMP_MIP_BIAS" in text:
        notes.append("already patched gx_vulkan_pipeline.c mip LOD bias")
    elif MIP_ANCHOR not in text:
        raise SystemExit(f"patch-runtime: gx_vulkan_pipeline.c mip bias anchor missing in {vkpipe} (runtime checkout changed?)")
    else:
        vkpipe.write_text(text.replace(MIP_ANCHOR, MIP_FIX, 1))
        notes.append("patched gx_vulkan_pipeline.c mip LOD bias (WII_RECOMP_MIP_BIAS)")

    text = vkpipe.read_text()
    if "vk_post_pipeline" in text:
        notes.append("already patched gx_vulkan_pipeline.c picture filter pipeline")
    elif POST_ANCHOR not in text:
        raise SystemExit(f"patch-runtime: gx_vulkan_pipeline.c post pipeline anchor missing in {vkpipe} (runtime checkout changed?)")
    else:
        vkpipe.write_text(text.replace(POST_ANCHOR, POST_FIX, 1))
        notes.append("patched gx_vulkan_pipeline.c picture filter pipeline")

    header = Path(runtime_dir) / "recomp/runtime/gx_vulkan.h"
    text = header.read_text()
    if "vk_post_pipeline" in text:
        notes.append("already declared vk_post_pipeline")
    elif VKH_DECL_ANCHOR not in text:
        raise SystemExit(f"patch-runtime: gx_vulkan.h anchor missing in {header} (runtime checkout changed?)")
    else:
        header.write_text(text.replace(VKH_DECL_ANCHOR, VKH_DECL_FIX, 1))
        notes.append("declared vk_post_pipeline in gx_vulkan.h")

    vkmain = Path(runtime_dir) / "recomp/runtime/gx_vulkan.c"
    text = vkmain.read_text()
    if "WII_RECOMP_FILTER" in text:
        notes.append("already patched gx_vulkan.c picture filter")
    elif (FILTER_BLIT_ANCHOR not in text or BLIT_ANCHOR not in text or SHOWQ_ANCHOR not in text
          or SWAP_ANCHOR not in text):
        raise SystemExit(f"patch-runtime: gx_vulkan.c filter anchors missing in {vkmain} (runtime checkout changed?)")
    else:
        text = text.replace(FILTER_BLIT_ANCHOR, FILTER_CODE + FILTER_BLIT_ANCHOR, 1)
        text = text.replace(BLIT_ANCHOR, BLIT_FIX, 1)
        text = text.replace(SHOWQ_ANCHOR, SHOWQ_FIX, 1)
        text = text.replace(SWAP_ANCHOR, SWAP_FIX, 1)
        vkmain.write_text(text)
        notes.append("patched gx_vulkan.c picture filter (WII_RECOMP_FILTER: fxaa, sharp, fxaa+sharp)")

    return "; ".join(notes)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-runtime.py <runtime folder>")
    print("patch-runtime:", patch(sys.argv[1]))
