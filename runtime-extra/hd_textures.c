// HD texture replacement for Wii Sports Resort.
//
// A pack lives in mods/textures beside the game (or wherever WII_RECOMP_HD_TEXTURES
// points): PNG or DDS files named the way Dolphin's texture packs name them,
//   tex1_<width>x<height>[_m]_<hash>[_<palette hash>][_<format>].png|.dds
// in any folder under it, so a pack keeps its own folder layout (Dolphin's packs put
// their files under a folder named for the disc, e.g. RZTE01/). The hash is XXH64 of the
// texture's stored level-0 bytes (seed 0), the same hash Dolphin writes in its names, so a
// Dolphin pack matches without renaming. A replacement may be bigger than the Wii texture:
// the draw then uses its size, keeping the picture sharp at 2x or 4x. A texture with no
// matching file keeps the game's own pixels.
//
// DDS: DXT1, DXT3, DXT5 (BC1/BC2/BC3, including the DX10 header) and uncompressed 32-bit.
// WII_RECOMP_TEXTURE_LOG=1 prints each replacement once, and each texture the game draws
// once as tex1_<w>x<h>_<hash>_<format>, the name an HD file for it takes.
#include <dirent.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include "hd_textures.h"

#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_PNG
#define STBI_NO_STDIO
#define STBI_NO_HDR
#include "stb_image.h"

enum { MAX_FILES = 4096, MAX_DEPTH = 4, MAX_FILE_BYTES = 64 * 1024 * 1024 };

typedef struct {
  char *path;
  uint32_t width, height;  // the game's size, from the file name
  uint64_t hash;
} PackFile;

static PackFile *files;
static int file_count;
static int scanned;
static int log_on = -1;
static uint8_t *result_rgba;
static size_t result_bytes;

static uint64_t rotl64(uint64_t x, int r) { return (x << r) | (x >> (64 - r)); }

// XXH64, seed 0 (the xxHash specification).
uint64_t hd_texture_hash(const uint8_t *data, uint32_t bytes) {
  const uint64_t P1 = 11400714785074694791ull, P2 = 14029467366897019727ull, P3 = 1609587929392839161ull,
                 P4 = 9650029242287828579ull, P5 = 2870177450012600261ull;
  const uint8_t *p = data, *end = data + bytes;
  uint64_t h;
  if (bytes >= 32) {
    const uint8_t *limit = end - 32;
    uint64_t v1 = P1 + P2, v2 = P2, v3 = 0, v4 = (uint64_t)0 - P1;
    do {
      uint64_t k;
      memcpy(&k, p, 8); v1 = rotl64(v1 + k * P2, 31) * P1; p += 8;
      memcpy(&k, p, 8); v2 = rotl64(v2 + k * P2, 31) * P1; p += 8;
      memcpy(&k, p, 8); v3 = rotl64(v3 + k * P2, 31) * P1; p += 8;
      memcpy(&k, p, 8); v4 = rotl64(v4 + k * P2, 31) * P1; p += 8;
    } while (p <= limit);
    h = rotl64(v1, 1) + rotl64(v2, 7) + rotl64(v3, 12) + rotl64(v4, 18);
    v1 = rotl64(v1 * P2, 31) * P1; h ^= v1; h = h * P1 + P4;
    v2 = rotl64(v2 * P2, 31) * P1; h ^= v2; h = h * P1 + P4;
    v3 = rotl64(v3 * P2, 31) * P1; h ^= v3; h = h * P1 + P4;
    v4 = rotl64(v4 * P2, 31) * P1; h ^= v4; h = h * P1 + P4;
  } else {
    h = P5;
  }
  h += bytes;
  while (p + 8 <= end) {
    uint64_t k;
    memcpy(&k, p, 8);
    k = rotl64(k * P2, 31) * P1;
    h ^= k;
    h = rotl64(h, 27) * P1 + P4;
    p += 8;
  }
  if (p + 4 <= end) {
    uint32_t k;
    memcpy(&k, p, 4);
    h ^= (uint64_t)k * P1;
    h = rotl64(h, 23) * P2 + P3;
    p += 4;
  }
  while (p < end) {
    h ^= (uint64_t)(*p++) * P5;
    h = rotl64(h, 11) * P1;
  }
  h ^= h >> 33;
  h *= P2;
  h ^= h >> 29;
  h *= P3;
  h ^= h >> 32;
  return h;
}

// Level-0 stored bytes, the same span image_bytes() in gx_texture.c works out.
static uint32_t level0_bytes(int format, uint32_t width, uint32_t height) {
  static const uint8_t bits[16] = {4, 8, 8, 16, 16, 16, 32, 0, 4, 8, 16, 0, 0, 0, 4, 0};
  if (format < 0 || format > 15 || !bits[format]) return 0;
  uint32_t tile_width = bits[format] <= 8 ? 8 : 4, tile_height = bits[format] == 4 ? 8 : 4;
  uint32_t aligned_w = (width + tile_width - 1) & ~(tile_width - 1);
  uint32_t aligned_h = (height + tile_height - 1) & ~(tile_height - 1);
  return aligned_w * aligned_h * bits[format] / 8;
}

static int lower(int c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }

static int ends_with(const char *name, const char *ext) {
  size_t length = strlen(name), ext_length = strlen(ext);
  if (length <= ext_length) return 0;
  for (size_t i = 0; i < ext_length; i++) {
    if (lower((unsigned char)name[length - ext_length + i]) != ext[i]) return 0;
  }
  return 1;
}

static int hex_value(int c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

// tex1_<w>x<h>[_m]_<16 hex digits>... (or plain <w>x<h>_<hash>.<ext>).
static int parse_name(const char *name, uint32_t *out_w, uint32_t *out_h, uint64_t *out_hash) {
  const char *base = name;
  for (const char *at = name; at[0] && at[1] && at[2] && at[3] && at[4]; at++) {
    if (lower((unsigned char)at[0]) == 't' && lower((unsigned char)at[1]) == 'e' && lower((unsigned char)at[2]) == 'x' &&
        at[3] == '1' && at[4] == '_') {
      base = at + 5;
      break;
    }
  }
  for (const char *q = base; *q; q++) {
    if (*q < '0' || *q > '9') continue;
    if (q != base && q[-1] >= '0' && q[-1] <= '9') continue;
    char *end;
    unsigned long w = strtoul(q, &end, 10);
    if (*end != 'x' && *end != 'X') continue;
    char *end2;
    unsigned long h = strtoul(end + 1, &end2, 10);
    if (end2 == end + 1 || w == 0 || h == 0 || w > 8192 || h > 8192) continue;
    const char *r = end2;
    if (r[0] == '_' && (r[1] == 'm' || r[1] == 'M') && r[2] == '_') r += 2;
    if (*r != '_') continue;
    r++;
    uint64_t hash = 0;
    int digits = 0;
    while (digits < 16) {
      int d = hex_value((unsigned char)*r);
      if (d < 0) break;
      hash = (hash << 4) | (uint64_t)d;
      r++;
      digits++;
    }
    if (digits != 16) continue;
    *out_w = (uint32_t)w;
    *out_h = (uint32_t)h;
    *out_hash = hash;
    return 1;
  }
  return 0;
}

static int is_folder(const char *path) {
  struct stat info;
  return !stat(path, &info) && S_ISDIR(info.st_mode);
}

static char *join(const char *folder, const char *name) {
  size_t length = strlen(folder) + 1 + strlen(name) + 1;
  char *path = malloc(length);
  if (path) snprintf(path, length, "%s/%s", folder, name);
  return path;
}

static void scan_folder(const char *folder, int depth) {
  if (depth > MAX_DEPTH || file_count >= MAX_FILES) return;
  DIR *dir = opendir(folder);
  if (!dir) return;
  struct dirent *entry;
  while ((entry = readdir(dir)) && file_count < MAX_FILES) {
    if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, "..")) continue;
    char *path = join(folder, entry->d_name);
    if (!path) break;
    if (is_folder(path)) {
      scan_folder(path, depth + 1);
    } else if (ends_with(entry->d_name, ".png") || ends_with(entry->d_name, ".dds")) {
      uint32_t w, h;
      uint64_t hash;
      if (parse_name(entry->d_name, &w, &h, &hash)) {
        PackFile *grown = realloc(files, sizeof *files * (size_t)(file_count + 1));
        if (!grown) { free(path); break; }
        files = grown;
        files[file_count].path = path;
        files[file_count].width = w;
        files[file_count].height = h;
        files[file_count].hash = hash;
        file_count++;
        continue;
      }
    }
    free(path);
  }
  closedir(dir);
}

static void start_once(void) {
  if (scanned) return;
  scanned = 1;
  const char *folder = getenv("WII_RECOMP_HD_TEXTURES");
  if (!folder || !*folder) folder = "mods/textures";
  scan_folder(folder, 0);
  if (file_count) fprintf(stderr, "textures: %d replacement(s) in %s\n", file_count, folder);
}

// With WII_RECOMP_TEXTURE_LOG set, names each texture the game draws once, as an HD pack
// file for it would be named: tex1_<width>x<height>_<hash>_<format>.
enum { MAX_SEEN = 512 };
static struct { uint32_t width, height, format; uint64_t hash; } seen[MAX_SEEN];
static int seen_count;

static void log_seen(uint32_t width, uint32_t height, int format, uint64_t hash) {
  if (log_on < 0) log_on = getenv("WII_RECOMP_TEXTURE_LOG") != 0;
  if (!log_on) return;
  for (int i = 0; i < seen_count; i++) {
    if (seen[i].width == width && seen[i].height == height && seen[i].format == (uint32_t)format && seen[i].hash == hash) return;
  }
  if (seen_count >= MAX_SEEN) return;
  seen[seen_count].width = width;
  seen[seen_count].height = height;
  seen[seen_count].format = (uint32_t)format;
  seen[seen_count].hash = hash;
  seen_count++;
  fprintf(stderr, "textures: game tex1_%ux%u_%016llx_%d\n", width, height, (unsigned long long)hash, format);
}

// ---------------------------------------------------------------- DDS (Dolphin's other pack format)

static uint32_t le32(const uint8_t *p) {
  return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static void rgb565(uint16_t c, uint8_t *rgb) {
  rgb[0] = (uint8_t)(((c >> 11) & 31) * 255 / 31);
  rgb[1] = (uint8_t)(((c >> 5) & 63) * 255 / 63);
  rgb[2] = (uint8_t)((c & 31) * 255 / 31);
}

// One 4x4 block of BC1 (kind 1), BC2 (2) or BC3 (3) into rgba, clipped to w x h.
static void decode_bc(const uint8_t *block, int kind, uint8_t *rgba, int w, int h, int ox, int oy) {
  const uint8_t *color = block + (kind == 1 ? 0 : 8);
  uint16_t c0 = (uint16_t)(color[0] | color[1] << 8), c1 = (uint16_t)(color[2] | color[3] << 8);
  uint8_t pal[4][3];
  rgb565(c0, pal[0]);
  rgb565(c1, pal[1]);
  if (c0 > c1 || kind != 1) {
    for (int i = 0; i < 3; i++) {
      pal[2][i] = (uint8_t)((2 * pal[0][i] + pal[1][i]) / 3);
      pal[3][i] = (uint8_t)((pal[0][i] + 2 * pal[1][i]) / 3);
    }
  } else {
    for (int i = 0; i < 3; i++) pal[2][i] = (uint8_t)((pal[0][i] + pal[1][i]) / 2);
    pal[3][0] = pal[3][1] = pal[3][2] = 0;
  }
  uint32_t bits = le32(color + 4);
  uint8_t alphas[16];
  if (kind == 2) {  // DXT3: 4-bit alpha per texel in the first 8 bytes
    uint64_t abits = 0;
    for (int i = 0; i < 8; i++) abits |= (uint64_t)block[i] << (8 * i);
    for (int n = 0; n < 16; n++) alphas[n] = (uint8_t)(((abits >> (4 * n)) & 15) * 17);
  } else if (kind == 3) {  // DXT5: two endpoints and 3-bit indices
    uint8_t a0 = block[0], a1 = block[1], table[8];
    table[0] = a0;
    table[1] = a1;
    if (a0 > a1) {
      for (int i = 1; i <= 6; i++) table[1 + i] = (uint8_t)(((7 - i) * a0 + i * a1) / 7);
    } else {
      for (int i = 1; i <= 4; i++) table[1 + i] = (uint8_t)(((5 - i) * a0 + i * a1) / 5);
      table[6] = 0;
      table[7] = 255;
    }
    uint64_t abits = 0;
    for (int i = 0; i < 6; i++) abits |= (uint64_t)block[2 + i] << (8 * i);
    for (int n = 0; n < 16; n++) alphas[n] = table[(abits >> (3 * n)) & 7];
  } else {
    for (int n = 0; n < 16; n++) alphas[n] = 255;
  }
  for (int n = 0; n < 16; n++) {
    int x = ox + (n & 3), y = oy + (n >> 2);
    if (x >= w || y >= h) continue;
    int index = (int)((bits >> (2 * n)) & 3);
    uint8_t *to = rgba + ((size_t)y * w + x) * 4;
    to[0] = pal[index][0];
    to[1] = pal[index][1];
    to[2] = pal[index][2];
    to[3] = (kind == 1 && index == 3 && c0 <= c1) ? 0 : alphas[n];
  }
}

// Decodes a DDS file's first image into a new RGBA buffer; 0 if it isn't a DDS this reads.
static uint8_t *dds_decode(const uint8_t *data, size_t size, int *out_w, int *out_h) {
  if (size < 128 || memcmp(data, "DDS ", 4)) return 0;
  uint32_t h = le32(data + 12), w = le32(data + 16);
  if (w < 1 || h < 1 || w > 8192 || h > 8192) return 0;
  size_t offset = 128;
  int kind = 0;
  const uint8_t *fourcc = data + 84;
  if (!memcmp(fourcc, "DX10", 4)) {
    if (size < 148) return 0;
    uint32_t dxgi = le32(data + 128);
    offset = 148;
    if (dxgi == 71 || dxgi == 72) kind = 1;
    else if (dxgi == 74 || dxgi == 75) kind = 2;
    else if (dxgi == 77 || dxgi == 78) kind = 3;
    else return 0;
  } else if (!memcmp(fourcc, "DXT1", 4)) {
    kind = 1;
  } else if (!memcmp(fourcc, "DXT3", 4)) {
    kind = 2;
  } else if (!memcmp(fourcc, "DXT5", 4)) {
    kind = 3;
  }
  uint8_t *rgba = malloc((size_t)w * h * 4);
  if (!rgba) return 0;
  if (kind) {
    size_t blocks_x = ((size_t)w + 3) / 4, blocks_y = ((size_t)h + 3) / 4, block_bytes = kind == 1 ? 8 : 16;
    if (offset + blocks_x * blocks_y * block_bytes > size) { free(rgba); return 0; }
    for (size_t by = 0; by < blocks_y; by++) {
      for (size_t bx = 0; bx < blocks_x; bx++) {
        const uint8_t *block = data + offset + (by * blocks_x + bx) * block_bytes;
        decode_bc(block, kind, rgba, (int)w, (int)h, (int)bx * 4, (int)by * 4);
      }
    }
  } else {
    // Uncompressed: 32-bit pixels in the header's channel masks (RGBA or BGRA order).
    uint32_t bits = le32(data + 88);
    if (bits != 32 || offset + (size_t)w * h * 4 > size) { free(rgba); return 0; }
    uint32_t rm = le32(data + 92), gm = le32(data + 96), bm = le32(data + 100), am = le32(data + 104);
    for (size_t i = 0; i < (size_t)w * h; i++) {
      uint32_t v = le32(data + offset + i * 4), out[4] = {0, 0, 0, 255};
      uint32_t masks[4] = {rm, gm, bm, am};
      for (int c = 0; c < 4; c++) {
        uint32_t m = masks[c];
        if (!m) continue;
        int shift = 0;
        while (!((m >> shift) & 1)) shift++;
        uint32_t max = m >> shift;
        out[c] = ((v & m) >> shift) * 255 / max;
      }
      rgba[i * 4] = (uint8_t)out[0];
      rgba[i * 4 + 1] = (uint8_t)out[1];
      rgba[i * 4 + 2] = (uint8_t)out[2];
      rgba[i * 4 + 3] = (uint8_t)out[3];
    }
  }
  *out_w = (int)w;
  *out_h = (int)h;
  return rgba;
}

// WII_RECOMP_TEXTURE_DUMP=<folder>: writes each decoded texture there as a PPM named the
// way the loader reads a replacement (tex1_<W>x<H>_<hash>.ppm), so an HD pack can be made
// from the game's own pixels. scripts/make-hd-pack.py upscales them and names the PNGs.
// Bounded: at most 4000 files and 512 MB written, so a long run can't fill the disk.
static void dump_texture(uint32_t width, uint32_t height, int format, uint64_t hash, const uint8_t *rgba) {
  static int on = -1;
  static unsigned dumped;
  static uint64_t budget;
  if (on < 0) {
    on = getenv("WII_RECOMP_TEXTURE_DUMP") != 0;
    budget = 512ull << 20;
  }
  if (!on || !rgba || dumped >= 4000 || width < 1 || height < 1 || width > 2048 || height > 2048) return;
  size_t pixels = (size_t)width * height, bytes = pixels * 3;
  if (bytes > budget) return;
  uint8_t *rgb = malloc(bytes);
  if (!rgb) return;
  for (size_t i = 0; i < pixels; i++) {
    rgb[i * 3] = rgba[i * 4];
    rgb[i * 3 + 1] = rgba[i * 4 + 1];
    rgb[i * 3 + 2] = rgba[i * 4 + 2];
  }
  char path[512];
  snprintf(path, sizeof path, "%s/tex1_%ux%u_%016llx_%d.ppm", getenv("WII_RECOMP_TEXTURE_DUMP"), width, height, (unsigned long long)hash, format);
  FILE *file = fopen(path, "wb");
  if (file) {
    if (fprintf(file, "P6\n%u %u\n255\n", width, height) > 0 && fwrite(rgb, 1, bytes, file) == bytes) {
      dumped++;
      budget -= bytes;
    }
    fclose(file);
  }
  free(rgb);
}

HdTexture hd_texture_apply(uint32_t width, uint32_t height, uint32_t levels, int format, uint8_t *rgba,
                           const uint8_t *raw, uint32_t raw_bytes) {
  (void)levels;
  HdTexture none = {0, 0, 0, 0};
  start_once();
  uint32_t span = level0_bytes(format, width, height);
  if (!span || span > raw_bytes) span = raw_bytes;
  uint64_t hash = hd_texture_hash(raw, span);
  log_seen(width, height, format, hash);
  dump_texture(width, height, format, hash, rgba);
  if (!file_count) return none;
  for (int i = 0; i < file_count; i++) {
    if (files[i].width != width || files[i].height != height || files[i].hash != hash) continue;
    FILE *file = fopen(files[i].path, "rb");
    if (!file) continue;
    fseek(file, 0, SEEK_END);
    long size = ftell(file);
    rewind(file);
    if (size <= 0 || size > MAX_FILE_BYTES) { fclose(file); continue; }
    uint8_t *data = malloc((size_t)size);
    if (!data) { fclose(file); continue; }
    if (fread(data, 1, (size_t)size, file) != (size_t)size) { free(data); fclose(file); continue; }
    fclose(file);
    int pw = 0, ph = 0, comp = 0;
    uint8_t *decoded = 0;
    if (ends_with(files[i].path, ".dds")) {
      decoded = dds_decode(data, (size_t)size, &pw, &ph);
    } else {
      stbi_uc *png = stbi_load_from_memory(data, (int)size, &pw, &ph, &comp, 4);
      decoded = png ? (uint8_t *)png : 0;
    }
    free(data);
    if (!decoded || pw <= 0 || ph <= 0) {
      if (decoded) free(decoded);
      continue;
    }
    size_t needed = (size_t)pw * (size_t)ph * 4;
    uint8_t *grown = realloc(result_rgba, needed);
    if (!grown) { free(decoded); continue; }
    result_rgba = grown;
    result_bytes = needed;
    memcpy(result_rgba, decoded, needed);
    free(decoded);
    if (log_on < 0) log_on = getenv("WII_RECOMP_TEXTURE_LOG") != 0;
    if (log_on) fprintf(stderr, "textures: replaced %ux%u with %s (%dx%d)\n", width, height, files[i].path, pw, ph);
    HdTexture hit = {(uint32_t)pw, (uint32_t)ph, 1, result_rgba};
    return hit;
  }
  return none;
}

// A tiny self-test used by CI (cc -DHD_TEXTURES_TEST runtime-extra/hd_textures.c):
// the standard XXH64 vectors of "abc" and the empty string at seed 0, then a 4x4 RGBA8
// texture replaced by an uncompressed 32-bit DDS under a Dolphin-style pack name.
#ifdef HD_TEXTURES_TEST
static void put_le32(uint8_t *to, uint32_t value) {
  to[0] = (uint8_t)value; to[1] = (uint8_t)(value >> 8); to[2] = (uint8_t)(value >> 16); to[3] = (uint8_t)(value >> 24);
}

static int write_dds(const char *path, int w, int h, const uint8_t *rgba) {
  uint8_t header[128];
  memset(header, 0, sizeof header);
  memcpy(header, "DDS ", 4);
  put_le32(header + 4, 124);
  put_le32(header + 8, 0x100f);  // caps | height | width | pixel format | pitch.
  put_le32(header + 12, (uint32_t)h);
  put_le32(header + 16, (uint32_t)w);
  put_le32(header + 20, (uint32_t)(w * 4));
  put_le32(header + 76, 32);     // DDS_PIXELFORMAT size.
  put_le32(header + 80, 0x41);   // rgb | alpha pixels.
  put_le32(header + 88, 32);     // bit count.
  put_le32(header + 92, 0x000000ff);
  put_le32(header + 96, 0x0000ff00);
  put_le32(header + 100, 0x00ff0000);
  put_le32(header + 104, 0xff000000);
  put_le32(header + 108, 0x1000);  // caps: texture.
  FILE *file = fopen(path, "wb");
  if (!file) return 0;
  size_t put = fwrite(header, 1, sizeof header, file) + fwrite(rgba, 1, (size_t)w * h * 4, file);
  fclose(file);
  return put == sizeof header + (size_t)w * h * 4;
}

int main(void) {
  printf("%016llx\n", (unsigned long long)hd_texture_hash((const uint8_t *)"abc", 3));
  printf("%016llx\n", (unsigned long long)hd_texture_hash((const uint8_t *)"", 0));

  uint8_t raw[64];
  for (int i = 0; i < (int)sizeof raw; i++) raw[i] = (uint8_t)(i * 3 + 1);
  uint64_t hash = hd_texture_hash(raw, (uint32_t)sizeof raw);
  char folder[] = "/tmp/hdtest-XXXXXX";
  if (!mkdtemp(folder)) { printf("hd textures: replace FAIL, no temp folder\n"); return 1; }
  char pack[512];
  snprintf(pack, sizeof pack, "%s/RZTE01", folder);
  mkdir(pack, 0755);
  char path[600];
  snprintf(path, sizeof path, "%s/tex1_4x4_%016llx_6.dds", pack, (unsigned long long)hash);
  uint8_t hd[16];
  for (int i = 0; i < 4; i++) {
    hd[i * 4] = (uint8_t)(10 + i); hd[i * 4 + 1] = (uint8_t)(20 + i);
    hd[i * 4 + 2] = (uint8_t)(30 + i); hd[i * 4 + 3] = 255;
  }
  if (!write_dds(path, 2, 2, hd)) { printf("hd textures: replace FAIL, cannot write %s\n", path); return 1; }
  setenv("WII_RECOMP_HD_TEXTURES", folder, 1);
  setenv("WII_RECOMP_TEXTURE_LOG", "1", 1);
  HdTexture hit = hd_texture_apply(4, 4, 1, 6, 0, raw, (uint32_t)sizeof raw);
  int ok = hit.rgba && hit.width == 2 && hit.height == 2 && hit.levels == 1;
  for (int i = 0; ok && i < 4; i++) {
    ok = hit.rgba[i * 4] == 10 + i && hit.rgba[i * 4 + 1] == 20 + i && hit.rgba[i * 4 + 2] == 30 + i && hit.rgba[i * 4 + 3] == 255;
  }
  HdTexture miss = hd_texture_apply(8, 8, 1, 6, 0, raw, (uint32_t)sizeof raw);
  int miss_ok = miss.rgba == 0;
  printf("hd textures: replace %s, no-match %s\n", ok ? "ok" : "FAIL", miss_ok ? "ok" : "FAIL");
  return ok && miss_ok ? 0 : 1;
}
#endif
