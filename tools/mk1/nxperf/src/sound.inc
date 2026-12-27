// The host mixes the game's six channels into the speaker's two by adding them (left + 0.71 centre + 0.25 low + 0.71 side) and cuts what is over full scale: up to 2.7 times
// in a loud battle, heard as a torn speaker. The app's sum is quartered now (two instructions in _au_render), and here it gets its level back up to a limiter:
// the gain goes down over the 1.3 ms the sound is held back, ahead of the peak, and comes back over a fifth of a second.
#define HELD 64
typedef struct { uint32_t n, pad, ch, bytes; int16_t *data; } abl_t;
typedef int (*render_t)(void *, uint32_t *, const void *, uint32_t, uint32_t, abl_t *);
typedef struct { void *ref; render_t f; float g; uint32_t at; float held[HELD][2]; } snd_t;
static snd_t g_snd[8];
static void limit(snd_t *s, int16_t *d, uint32_t frames) {
    for (uint32_t i = 0; i < frames; i++, d += 2) {
        float l = d[0], r = d[1], a = l < 0 ? -l : l, b = r < 0 ? -r : r, p = a > b ? a : b, want = p * 4.0f > 31000.0f ? 31000.0f / p : 4.0f;
        s->g += (want < s->g ? 0.09f : 0.0001f) * (want - s->g);
        float *h = s->held[s->at]; s->at = (s->at + 1) % HELD;
        for (int c = 0; c < 2; c++) { float v = h[c] * s->g; d[c] = (int16_t)(v > 32767.0f ? 32767.0f : v < -32768.0f ? -32768.0f : v); }
        h[0] = l; h[1] = r;
    }
}
static int render(void *x, uint32_t *flags, const void *when, uint32_t bus, uint32_t frames, abl_t *io) {
    snd_t *s = x; const char *o = s->ref; int e = s->f(s->ref, flags, when, bus, frames, io);
    // the host's own record of this output: channels of the game (0x48), a layout given by hand (0x50), channels of the device (0x54): the sum runs for 6 into 2 only
    if (!e && io && io->data && *(const int *)(o + 0x48) == 6 && !*(const int *)(o + 0x50) && *(const int *)(o + 0x54) != 6) limit(s, io->data, io->bytes / 4);
    return e;
}
