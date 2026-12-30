// HD texture replacement: PNGs in mods/textures (or WII_RECOMP_HD_TEXTURES) replace the
// game's textures when a draw decodes them. See hd_textures.c.
#pragma once
#include <stdint.h>

// A replacement ready for the draw: its own RGBA pixels (one level) and size, which may
// be larger than the Wii texture's. rgba is 0 when the pack has no match.
typedef struct {
  uint32_t width, height, levels;
  uint8_t *rgba;
} HdTexture;

// XXH64 (seed 0) of a texture's stored level-0 bytes: the hash Dolphin's texture pack
// names carry.
uint64_t hd_texture_hash(const uint8_t *data, uint32_t bytes);

// Finds and decodes the replacement PNG for a texture just decoded into `rgba`, if one
// matches its width, height and hash. Returns a zeroed HdTexture when none matches, and
// then the game's own pixels stay.
HdTexture hd_texture_apply(uint32_t width, uint32_t height, uint32_t levels, int format,
                           uint8_t *rgba, const uint8_t *raw, uint32_t raw_bytes);
