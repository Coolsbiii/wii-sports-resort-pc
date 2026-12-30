// Button swings for Wii Sports Resort: the verbs a Wiimote player does with their wrist,
// on buttons. See wsr_swing.h for where it is called from.
//
//   A or D-pad right     forehand / right-hand swing (yaw, +)
//   B or D-pad left      backhand / left-hand swing (yaw, -)
//   D-pad up             topspin / forward pitch swing (pitch, +)
//   D-pad down           slice / back pitch swing (pitch, -)
//   1                    shake the remote (the accelerometer, as Q does)
//   2 held + left/right  lean the remote that way (gravity turns, as a tilted Wiimote)
//
// A swing is a sin-shaped gyro burst (GYRO_PEAK degrees a second at its middle) with the
// accelerometer pulse that goes with it. The numbers and the axes are the ones measured
// on Table Tennis and Bowling in the CI play test; retune them here, not in the game.
#include "wsr_swing.h"

#include <math.h>
#include <stdlib.h>

#include "cpu.h"

enum {
  SWING_MS = 200,       // one swing, button down to the remote back at rest
  TICKS_PER_MS = 60750, // the 60.75 MHz time base input.c counts in
  SHAKE_MS = 400,       // the same length input.c's own shake runs for
  SHAKE_SWING_MS = 50,  // how fast the shake turns over, as input.c's
};
static const float GYRO_PEAK = 900;   // degrees a second at the middle of a swing
static const float ACCEL_PEAK = 1.8f; // g at the middle of a swing
static const float SHAKE_G = 2.5f;    // input.c's SHAKE_G
static const float LEAN_DEGREES = 28; // how far a lean turns the remote

typedef struct {
  uint64_t until;     // the swing runs until here (0 = none)
  int axis;           // 2 yaw (left/right), 0 pitch (up/down)
  float sign;
  uint64_t shake_until;
  uint32_t held;      // the buttons seen last snapshot, for the rising edges
} Buttons;

static Buttons buttons[PLAYERS];

static uint64_t ms(int milliseconds) { return (uint64_t)milliseconds * TICKS_PER_MS; }

static int enabled(void) {
  static int state = -1;
  if (state < 0) {
    const char *setting = getenv("WII_RECOMP_SWING");  // 0 turns the button swings off, for A/B
    state = !(setting && *setting == '0');
  }
  return state;
}

static void arm(Buttons *b, int axis, float sign, uint64_t now) {
  b->axis = axis;
  b->sign = sign;
  b->until = now + ms(SWING_MS);
}

void wsr_swing_apply(int player, PlayerState *out, uint64_t now) {
  if (player < 0 || player >= PLAYERS || !enabled()) return;
  Buttons *b = &buttons[player];
  uint32_t pressed = out->buttons & ~b->held;
  b->held = out->buttons;

  // A rising edge on a swing button. Held buttons do not repeat: one press, one swing.
  if (pressed & (BUTTON_A | BUTTON_RIGHT)) arm(b, 2, 1, now);
  if (pressed & (BUTTON_B | BUTTON_LEFT)) arm(b, 2, -1, now);
  if (pressed & BUTTON_UP) arm(b, 0, 1, now);
  if (pressed & BUTTON_DOWN) arm(b, 0, -1, now);
  if (pressed & BUTTON_ONE) b->shake_until = now + ms(SHAKE_MS);

  if (now < b->until) {
    float done = 1.0f - (float)(b->until - now) / (float)ms(SWING_MS);
    float envelope = sinf(3.14159265f * done);
    out->gyro[b->axis] += b->sign * GYRO_PEAK * envelope;
    // The remote's own axes: a yaw swing kicks it sideways (x), a pitch swing along its
    // length (y). The game reads this for the sports that time a hit by the accel.
    out->accel[b->axis == 2 ? 0 : 1] += b->sign * ACCEL_PEAK * envelope;
  } else {
    b->until = 0;
  }

  if (now < b->shake_until) {
    out->accel[1] += (now / ms(SHAKE_SWING_MS)) % 2 ? SHAKE_G : -SHAKE_G;
  }

  // 2 + a direction leans the remote, which is how the games that want the remote held
  // over see a golf backswing, an archery draw or a wakeboard edge. Nothing is remembered
  // here: out is a fresh copy of the player's report each snapshot, so letting go puts
  // the gravity back at rest.
  int lean = 0;
  if (out->buttons & BUTTON_TWO) {
    if (out->buttons & BUTTON_RIGHT) lean = 1;
    else if (out->buttons & BUTTON_LEFT) lean = -1;
  }
  if (lean) {
    float turn = (float)lean * LEAN_DEGREES * 3.14159265f / 180;
    out->accel[0] = -sinf(turn);
    out->accel[2] = cosf(turn);
    out->roll = turn;
  }
}
