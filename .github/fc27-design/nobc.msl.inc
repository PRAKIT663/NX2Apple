#include <metal_stdlib>
using namespace metal;
// Storage to linear: the way back of swz (dm/gfx/msl/deswz.metal). One thread per 16 bytes of a row; the row's first byte lands at pad.
struct R { ulong base, pitch, img, layer_stride, pt, va, pt_pg; uint x0, x1, y0, rows, th, gobs_x, gob2, td, z0, blocks_y, d3, lin, pad, pad2; };
kernel void dsw(device const uchar *st [[buffer(0)]], device uchar *out [[buffer(1)]], constant R &p [[buffer(2)]], uint3 id [[thread_position_in_grid]]) {
  uint xs = (p.x0 & ~15u) + (id.x << 4), y = p.y0 + id.y;
  if (xs >= p.x1 || id.y >= p.rows) return;
  ulong o;
  if (p.lin) o = p.base + (ulong)id.z * p.layer_stride + (ulong)y * p.lin + xs;
  else {
    uint bh = 1u << p.th, bd = 1u << p.td, gy = y >> 3, z = p.z0 + id.z;
    ulong block = 512ul * bh * bd;
    o = p.base + (p.d3 ? (ulong)(z >> p.td) * p.gobs_x * p.blocks_y * block + (ulong)(z & (bd - 1u)) * bh * 512ul : (ulong)id.z * p.layer_stride)
      + ((ulong)(gy >> p.th) * p.gobs_x + (xs >> 6)) * block + (ulong)(gy & (bh - 1u)) * 512ul;
    o += p.gob2 ? ((xs & 63u) >> 5) * 256u + ((y & 7u) >> 2) * 128u + ((xs & 31u) >> 4) * 64u + ((y & 3u) >> 1) * 32u + (y & 1u) * 16u
                : ((xs & 63u) >> 5) * 256u + ((y & 7u) >> 1) * 64u + ((xs & 31u) >> 4) * 32u + (y & 1u) * 16u;
  }
  device const uchar *s = st + o;
  if (p.pt) {
    ulong va = p.va + o, a = reinterpret_cast<device const ulong *>(p.pt)[(va >> 12) - p.pt_pg];
    s = a ? reinterpret_cast<device const uchar *>(a + (va & 0xFFFul)) : nullptr;
  }
  device uchar *d = out + (ulong)id.z * p.img + (ulong)id.y * p.pitch;
  for (uint i = 0; i < 16u; i++) if (xs + i >= p.x0 && xs + i < p.x1) d[xs + i - p.x0 + p.pad] = s ? s[i] : uchar(0);
}
// BC1-5 blocks to pixels in a buffer, one thread per block. fmt: 1 BC1, 2 BC2, 3 BC3, 4 BC4, 5 BC4 signed, 6 BC5, 7 BC5 signed (bcd_fmt)
struct U { uint pitch, w, h, fmt, opitch; };
static void one(device const uchar *b, thread float *o, bool sn) {
  float a0 = sn ? max(float(as_type<char>(uchar(b[0]))), -127.0f) / 127.0f : b[0] / 255.0f, a1 = sn ? max(float(as_type<char>(uchar(b[1]))), -127.0f) / 127.0f : b[1] / 255.0f;
  bool eight = sn ? as_type<char>(uchar(b[0])) > as_type<char>(uchar(b[1])) : b[0] > b[1];
  float p[8]; p[0] = a0; p[1] = a1;
  for (int k = 2; k < 8; k++) p[k] = eight ? ((8 - k) * a0 + (k - 1) * a1) / 7.0f : (k < 6 ? ((6 - k) * a0 + (k - 1) * a1) / 5.0f : (k == 6 ? (sn ? -1.0f : 0.0f) : 1.0f));
  uint lo = b[2] | (b[3] << 8) | (b[4] << 16), hi = b[5] | (b[6] << 8) | (b[7] << 16);
  for (int i = 0; i < 16; i++) o[i] = p[i < 8 ? (lo >> (3 * i)) & 7u : (hi >> (3 * (i - 8))) & 7u];
}
kernel void bcu(device const uchar *src [[buffer(0)]], device const U &p [[buffer(1)]], device uchar *dst [[buffer(2)]], uint2 g [[thread_position_in_grid]]) {
  if (g.x >= (p.w + 3) / 4 || g.y >= (p.h + 3) / 4) return;
  uint bb = (p.fmt == 1 || p.fmt == 4 || p.fmt == 5) ? 8 : 16, n = p.fmt < 4 ? 4 : p.fmt < 6 ? 1 : 2;
  bool sn = p.fmt == 5 || p.fmt == 7;
  device const uchar *b = src + (ulong)g.y * p.pitch + g.x * bb;
  float c[4][16];
  if (p.fmt >= 4) { one(b, c[0], sn); if (n == 2) one(b + 8, c[1], sn); }
  else {
    device const uchar *q = p.fmt == 1 ? b : b + 8;
    uint c0 = q[0] | (q[1] << 8), c1 = q[2] | (q[3] << 8), ix = q[4] | (q[5] << 8) | (q[6] << 16) | (uint(q[7]) << 24);
    float e[4][4]; e[0][0] = ((c0 >> 11) & 31) / 31.0f; e[0][1] = ((c0 >> 5) & 63) / 63.0f; e[0][2] = (c0 & 31) / 31.0f;
    e[1][0] = ((c1 >> 11) & 31) / 31.0f; e[1][1] = ((c1 >> 5) & 63) / 63.0f; e[1][2] = (c1 & 31) / 31.0f;
    bool four = p.fmt != 1 || c0 > c1;
    for (int k = 0; k < 3; k++) { e[2][k] = four ? (2 * e[0][k] + e[1][k]) / 3 : (e[0][k] + e[1][k]) / 2; e[3][k] = four ? (e[0][k] + 2 * e[1][k]) / 3 : 0.0f; }
    e[0][3] = e[1][3] = e[2][3] = 1; e[3][3] = four ? 1.0f : 0.0f;
    if (p.fmt == 3) one(b, c[3], false);
    for (int i = 0; i < 16; i++) { uint k = (ix >> (2 * i)) & 3u; for (int j = 0; j < 3; j++) c[j][i] = e[k][j];
      if (p.fmt == 1) c[3][i] = e[k][3]; else if (p.fmt == 2) c[3][i] = ((b[i / 2] >> (4 * (i & 1))) & 15) / 15.0f; }
  }
  for (uint i = 0; i < 16; i++) { uint x = g.x * 4 + (i & 3u), y = g.y * 4 + (i >> 2); if (x >= p.w || y >= p.h) continue;
    for (uint j = 0; j < n; j++) dst[(ulong)y * p.opitch + x * n + j] = sn ? uchar(as_type<uchar>(char(rint(c[j][i] * 127.0f)))) : uchar(c[j][i] * 255.0f + 0.5f); }
}
