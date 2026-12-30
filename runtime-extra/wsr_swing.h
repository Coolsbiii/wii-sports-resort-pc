// Button swings for Wii Sports Resort.
//
// The game reads every hit from two places: the MotionPlus's gyro (degrees a second about
// the remote's own axes) and the remote's accelerometer. A keyboard or a pad with no
// motion motion reports neither, so this hands the game a gesture: each swing button arms
// one, and input_snapshot() adds it to the player's report.
//
// wsr_swing.h and wsr_swing.c are copied into recomp/runtime/ by the setup scripts;
// scripts/patch-runtime.py calls wsr_swing_apply() at the end of input_snapshot().
#ifndef WSR_SWING_H
#define WSR_SWING_H

#include <stdint.h>

#include "input.h"

// Adds the button gestures on top of the report input.c has just filled in.
// Called with input.c's lock held, from input_snapshot().
void wsr_swing_apply(int player, PlayerState *out, uint64_t now);

#endif
