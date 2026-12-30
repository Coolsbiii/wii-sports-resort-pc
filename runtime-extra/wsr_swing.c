// Button swings for Wii Sports Resort: the verbs a Wiimote player does with their wrist,
// on buttons. See wsr_swing.h for where it is called from.
//
// Every sport on the disc, on one set of buttons:
//
//   A button / D-pad right   swing to the RIGHT, up on a diagonal (forehand)
//   B button / D-pad left    swing to the LEFT, up on a diagonal (backhand)
//   D-pad up                 the forward swing (topspin, bowl, throw, shoot, golf downswing)
//   D-pad down               the back swing (slice, chop, golf backswing)
//   L held while swinging    a soft swing (45 % of the power) — bowling touch, gentle throws
//   1 held                   a steady shake — pedalling a bike, paddling, "shake it" prompts
//   ZL / ZR (F and V)        lean the remote left / right; the lean grows while it is held
//   2 held + a direction     the same lean, on the chord
//
// A real swing is never a single axis: it turns the remote sideways and forward together,
// so a swing is a mix of yaw and pitch with the accelerometer kick that goes with it.
//
// The **profile** is the per-sport tuning: how long a swing lasts, how hard it turns, how
// much of it is yaw and how much pitch, how far and how fast a lean goes. It is picked by
// `WII_RECOMP_SWING_PROFILE` or by `profile = <name>` in `wsr-swing.ini` in the working
// directory (the launcher writes that file), and defaults to "default".
#include "wsr_swing.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cpu.h"

enum {
  TICKS_PER_MS = 60750, // the 60.75 MHz time base input.c counts in
  SHAKE_MS = 400,       // the same length input.c's own shake runs for
  SHAKE_SWING_MS = 50,  // how fast the shake turns over, as input.c's
};
static const float SHAKE_G = 2.5f;   // input.c's SHAKE_G
static const float SOFT_SCALE = 0.45f; // what holding L does to a swing

// One sport's tuning. Lengths in milliseconds, turns in degrees a second, pitches as the
// share of the gyro peak a swing puts on that axis.
typedef struct {
  const char *name;
  int swing_ms;         // how long one swing lasts
  float gyro_peak;      // degrees a second at the middle of a swing
  float accel_peak;     // g at the middle of a swing
  float side_yaw;       // the yaw of a left / right swing
  float side_pitch;     // the pitch a left / right swing adds
  float through_pitch;  // the pitch of the forward swing
  float back_pitch;     // the pitch of the back swing
  float lean_deg;       // the furthest a lean turns the remote
  int lean_ms;          // how long the lean takes to get there (the power ramp)
} Profile;

static const Profile PROFILES[] = {
  // name        ms  gyro   g     yaw   sideP  fwdP  backP  lean  leanMs
  {"default",   200,  900, 1.80f, 0.75f, 0.55f, 1.00f, 0.85f, 28, 600},
  {"tennis",    140, 1100, 1.60f, 1.00f, 0.20f, 0.60f, 0.50f, 20, 400},
  {"bowl",      400,  700, 1.40f, 0.25f, 0.35f, 1.00f, 0.60f, 20, 700},
  {"golf",      300,  800, 1.50f, 0.15f, 0.30f, 1.00f, 0.90f, 35, 900},
  {"sword",     220, 1200, 2.00f, 0.90f, 0.70f, 0.90f, 0.80f, 25, 500},
  {"spin",      180,  900, 1.60f, 0.35f, 0.85f, 0.80f, 0.60f, 45, 700},
};
#define PROFILES_COUNT ((int)(sizeof PROFILES / sizeof PROFILES[0]))

// One gesture, as the two rotations a wrist makes: yaw (left/right) and pitch (forward/back).
typedef struct { float yaw, pitch; } Mix;

typedef struct {
  uint64_t until;     // the swing runs until here (0 = none)
  Mix mix;            // what it is worth on each axis
  uint64_t shake_until;
  uint64_t lean_since; // when the current lean began, for the power ramp
  int lean_dir;        // -1 left, +1 right, 0 none
  uint32_t held;       // the buttons seen last snapshot, for the rising edges
} Buttons;

static Buttons buttons[PLAYERS];
static const Profile *profile;

static uint64_t ms(int milliseconds) { return (uint64_t)milliseconds * TICKS_PER_MS; }

// The profile named by the environment, else by play/wsr-swing.ini, else the default.
static const Profile *chosen_profile(void) {
  char name[32] = "";
  const char *setting = getenv("WII_RECOMP_SWING_PROFILE");
  if (setting && *setting) {
    snprintf(name, sizeof name, "%s", setting);
  } else {
    FILE *file = fopen("wsr-swing.ini", "r");
    if (file) {
      char line[128];
      while (fgets(line, sizeof line, file)) {
        char key[32], value[32];
        if (sscanf(line, " %31[^= \t] = %31s", key, value) == 2 && !strcmp(key, "profile")) {
          snprintf(name, sizeof name, "%s", value);
          break;
        }
      }
      fclose(file);
    }
  }
  for (int i = 0; i < PROFILES_COUNT; i++) {
    if (name[0] && !strcmp(name, PROFILES[i].name)) return &PROFILES[i];
  }
  return &PROFILES[0];
}

static int enabled(void) {
  static int state = -1;
  if (state < 0) {
    const char *setting = getenv("WII_RECOMP_SWING");  // 0 turns the button swings off, for A/B
    state = !(setting && *setting == '0');
  }
  return state;
}

static const Profile *current(void) {
  if (!profile) profile = chosen_profile();
  return profile;
}

static void arm(Buttons *b, Mix mix, uint64_t now) {
  b->mix = mix;
  b->until = now + ms(current()->swing_ms);
}

void wsr_swing_apply(int player, PlayerState *out, uint64_t now) {
  if (player < 0 || player >= PLAYERS || !enabled()) return;
  const Profile *p = current();
  Buttons *b = &buttons[player];
  uint32_t pressed = out->buttons & ~b->held;
  b->held = out->buttons;

  // A rising edge on a swing button. Held buttons do not repeat: one press, one swing.
  if (pressed & (BUTTON_A | BUTTON_RIGHT)) arm(b, (Mix){p->side_yaw, p->side_pitch}, now);
  if (pressed & (BUTTON_B | BUTTON_LEFT)) arm(b, (Mix){-p->side_yaw, p->side_pitch}, now);
  if (pressed & BUTTON_UP) arm(b, (Mix){p->side_yaw * 0.16f, p->through_pitch}, now);
  if (pressed & BUTTON_DOWN) arm(b, (Mix){p->side_yaw * 0.1f, -p->back_pitch}, now);

  // 1 held keeps shaking, which is how a bike gets pedalled and a canoe paddled; a tap of
  // 1 is the same shake once, as input.c's own shake key does it.
  if (out->buttons & BUTTON_ONE) b->shake_until = now + ms(SHAKE_MS / 2);
  if (now < b->shake_until) {
    out->accel[1] += (now / ms(SHAKE_SWING_MS)) % 2 ? SHAKE_G : -SHAKE_G;
  }

  if (now < b->until) {
    float done = 1.0f - (float)(b->until - now) / (float)ms(p->swing_ms);
    float envelope = sinf(3.14159265f * done);
    // L held: a soft swing. Bowling's lane and a gentle pass both want less than a full one.
    float power = (out->buttons & BUTTON_CLASSIC_L) ? SOFT_SCALE : 1.0f;
    // The remote's own axes: gyro[0] pitch, gyro[1] roll, gyro[2] yaw.
    out->gyro[2] += b->mix.yaw * p->gyro_peak * power * envelope;
    out->gyro[0] += b->mix.pitch * p->gyro_peak * power * envelope;
    // And the accelerometer, whose own axes are x to the remote's right and y along it.
    out->accel[0] += b->mix.yaw * p->accel_peak * power * envelope;
    out->accel[1] += b->mix.pitch * p->accel_peak * power * envelope;
  } else {
    b->until = 0;
  }

  // Leaning the remote is how the games that want it held over see a golf backswing, an
  // archery draw, a wakeboard edge or a scooter's twist. Three ways in, so a keyboard, a
  // pad and a controller with triggers all reach it without a two-key chord:
  //   ZL / ZR (keys F and V, a pad's left and right triggers)  lean left / right
  //   2 held + a direction                                      the original chord
  // The lean grows while it is held — hold it a beat longer for a bigger backswing. Nothing
  // is remembered in the report: out is a fresh copy each snapshot, so letting go puts the
  // gravity back at rest.
  int lean = 0;
  if (out->buttons & BUTTON_CLASSIC_ZL) lean = -1;
  else if (out->buttons & BUTTON_CLASSIC_ZR) lean = 1;
  else if (out->buttons & BUTTON_TWO) {
    if (out->buttons & BUTTON_RIGHT) lean = 1;
    else if (out->buttons & BUTTON_LEFT) lean = -1;
  }
  if (lean != b->lean_dir) {
    b->lean_dir = lean;
    b->lean_since = now;
  }
  if (lean) {
    float held = (float)(now - b->lean_since) / (float)ms(p->lean_ms > 0 ? p->lean_ms : 1);
    if (held > 1.0f) held = 1.0f;
    float turn = (float)lean * p->lean_deg * held * 3.14159265f / 180;
    out->accel[0] = -sinf(turn);
    out->accel[2] = cosf(turn);
    out->roll = turn;
  }
}
