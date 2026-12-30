// Button swings for Wii Sports Resort: the verbs a Wiimote player does with their wrist,
// on buttons. See wsr_swing.h for where it is called from.
//
// Every sport on the disc, on one set of buttons:
//
//   A button / D-pad right   swing to the RIGHT, up on a diagonal (forehand)
//   B button / D-pad left    swing to the LEFT, up on a diagonal (backhand)
//   D-pad up                 the forward swing (topspin, bowl, throw, shoot, golf downswing)
//   D-pad down               the back swing (slice, chop, golf backswing)
//   1 held                   a steady shake — pedalling a bike, paddling, "shake it" prompts
//   ZL / ZR (F and V)        lean the remote left / right
//   2 held + a direction     the same lean, on the chord: wakeboard edge, archery draw,
//                            Power Cruising twist, Island Flyover bank
//
// A real swing is never a single axis: it turns the remote sideways and forward together,
// so a swing is a mix of yaw and pitch with the accelerometer kick that goes with it.
// The games on the disc read different parts of that: table tennis reads the yaw, golf and
// bowling the pitch arc, swordplay the whole arc. A diagonal swing feeds all of them.
//
// The numbers are the ones the CI play test measured; retune them in this one block, not
// in the game.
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

// One gesture, as the two rotations a wrist makes: yaw (left/right) and pitch (forward/back).
typedef struct { float yaw, pitch; } Mix;
static const Mix FORE_HAND = {0.75f, 0.55f};   // right, up on a diagonal
static const Mix BACK_HAND = {-0.75f, 0.55f};  // left, up on a diagonal
static const Mix FORWARD = {0.12f, 1.0f};      // the bowl / throw / shoot arc
static const Mix BACKWARD = {0.08f, -0.85f};   // the slice / chop / backswing

typedef struct {
  uint64_t until;     // the swing runs until here (0 = none)
  Mix mix;            // what it is worth on each axis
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

static void arm(Buttons *b, Mix mix, uint64_t now) {
  b->mix = mix;
  b->until = now + ms(SWING_MS);
}

void wsr_swing_apply(int player, PlayerState *out, uint64_t now) {
  if (player < 0 || player >= PLAYERS || !enabled()) return;
  Buttons *b = &buttons[player];
  uint32_t pressed = out->buttons & ~b->held;
  b->held = out->buttons;

  // A rising edge on a swing button. Held buttons do not repeat: one press, one swing.
  if (pressed & (BUTTON_A | BUTTON_RIGHT)) arm(b, FORE_HAND, now);
  if (pressed & (BUTTON_B | BUTTON_LEFT)) arm(b, BACK_HAND, now);
  if (pressed & BUTTON_UP) arm(b, FORWARD, now);
  if (pressed & BUTTON_DOWN) arm(b, BACKWARD, now);

  // 1 held keeps shaking, which is how a bike gets pedalled and a canoe paddled; a tap of
  // 1 is the same shake once, as input.c's own shake key does it.
  if (out->buttons & BUTTON_ONE) b->shake_until = now + ms(SHAKE_MS / 2);
  if (now < b->shake_until) {
    out->accel[1] += (now / ms(SHAKE_SWING_MS)) % 2 ? SHAKE_G : -SHAKE_G;
  }

  if (now < b->until) {
    float done = 1.0f - (float)(b->until - now) / (float)ms(SWING_MS);
    float envelope = sinf(3.14159265f * done);
    // The remote's own axes: gyro[0] pitch, gyro[1] roll, gyro[2] yaw.
    out->gyro[2] += b->mix.yaw * GYRO_PEAK * envelope;
    out->gyro[0] += b->mix.pitch * GYRO_PEAK * envelope;
    // And the accelerometer, whose own axes are x to the remote's right and y along it.
    out->accel[0] += b->mix.yaw * ACCEL_PEAK * envelope;
    out->accel[1] += b->mix.pitch * ACCEL_PEAK * envelope;
  } else {
    b->until = 0;
  }

  // Leaning the remote is how the games that want it held over see a golf backswing, an
  // archery draw, a wakeboard edge or a scooter's twist. Three ways in, so a keyboard, a
  // pad and a controller with triggers all reach it without a two-key chord:
  //   ZL / ZR (keys Z and V, a pad's left and right triggers)  lean left / right
  //   2 held + a direction                                      the original chord
  // Nothing is remembered here: out is a fresh copy of the player's report each snapshot,
  // so letting go puts the gravity back at rest.
  int lean = 0;
  if (out->buttons & BUTTON_CLASSIC_ZL) lean = -1;
  else if (out->buttons & BUTTON_CLASSIC_ZR) lean = 1;
  else if (out->buttons & BUTTON_TWO) {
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
