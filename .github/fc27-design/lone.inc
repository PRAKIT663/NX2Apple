// FC 27 on the A16: the game makes its lighting tables once, in one early frame, and the GPU hangs in that frame. Everything in the failed command buffer is lost and never made again:
// the 128x128 table every lit shader reads (serial 417) was all zero in a match, and the scene black. So the first dispatches of each compute shader run in a command buffer of their own,
// with nothing else on the GPU: a hang loses one dispatch, which runs once more, and the log names it. The table's own draw runs in tiles, for the same reason.
// DM_NVN_LONE=0 turns it off; =<n>: the first n dispatches of a shader with loops (default 8; one of a shader without)
static int lone_max(void) { static int v = -1; if (v < 0) { const char *e = getenv("DM_NVN_LONE"); v = e ? atoi(e) : 8; MLOG("first dispatches run alone on the GPU: %d of a shader with loops (DM_NVN_LONE, 0 = off)", v); } return v; }
// Commits what is encoded and waits for it. 0 = it ran, 1 = the GPU reported an error for it, -1 = no answer
static int lone_sync(const char *what) {
    if (g_tf_enc) tf_pass_end();
    rp_end();
    if (g_nlc) lc_land_storage_backed();
    ubd_land();
    cb_seal();   // before the list of shaders is taken
    cbs_list *l = cbs_take();
    dispatch_semaphore_t sem = dispatch_semaphore_create(0);
    __block int err = 0; __block double ms = 0;
    DmCommitFB *o = [DmCommitFB new];
    [o addFeedbackHandler:^(id<MTL4CommitFeedback> f) {
        ms = (f.GPUEndTime - f.GPUStartTime) * 1000.0;
        if (f.error) {
            err = 1; MLOG("[RED] [lone] %s", f.error.localizedDescription.UTF8String);
            for (NSError *u in f.error.underlyingErrors) MLOG("[RED] [lone]   underneath: %s %ld %s", u.domain.UTF8String, (long)u.code, u.localizedDescription.UTF8String);
        }
        dispatch_semaphore_signal(sem);
    }];
    cb_commit(o, 0);
    if (!g_read_ev) g_read_ev = [g_dev newSharedEvent];
    rec_signal(g_read_ev, ++g_read_v); rec_drain();
    int ok = [g_read_ev waitUntilSignaledValue:g_read_v timeoutMS:10000];
    if (dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 3 * NSEC_PER_SEC))) ok = 0;
    if (ok) drw_drained();
    g_cb = rec_cb_new(); [g_cb beginCommandBufferWithAllocator:g_alloc4[g_alloc_cur]];
    int r = !ok ? -1 : err;
    static int n; if (r || n++ < 60) MLOG("%s[lone] frame %llu pass %llu: %s: %s, GPU %.2f ms", r ? "[RED] " : "", (unsigned long long)atomic_load(&g_cur_frame), g_stat_pass, what, r < 0 ? "no answer" : r ? "FAILED" : "ok", ok ? ms : 0.0);
    if (r && l) for (uint32_t i = 0; i < l->n && i < 48; i++) MLOG("[RED] [lone]   in it: %s", l->e[i].key);
    free(l);
    return r;
}
static void lone_dispatch(const p_dispatch *dp) {
    int max = lone_max(); NvProg *pr = max > 0 && S.cprog ? prog_get(S.cprog) : nil; NvShader *cs = pr ? pr->sh[5] : nil;
    if (!cs || cs->builtin) { dispatch(dp); return; }
    if (cs->lone_bad) return;
    if (cs->lone_n >= (cs->rf.loop_sites ? max : 1)) { dispatch(dp); return; }
    cs->lone_n++;
    char what[96]; snprintf(what, sizeof what, "before %s", cs->key);
    lone_sync(what);
    for (int k = 0; k < 2; k++) {
        dispatch(dp);
        snprintf(what, sizeof what, "%s %ux%ux%u%s try %d", cs->key, (unsigned)dp->x, (unsigned)dp->y, (unsigned)dp->z, dp->ind ? " indirect" : "", k + 1);
        if (!lone_sync(what)) return;
    }
    cs->lone_bad = 1;
    MLOG("[RED] [lone] %s failed twice: its dispatches are left out from here on", cs->key);
}
// The lighting table's draw: a triangle over the 128x128 target, thousands of samples a pixel. In strips of 16 rows (up to 32 ms of GPU time each) it still hung now and then on a warm
// phone, and after a few hangs iOS runs nothing more for the app: the game stood at its first picture, 0 fps. So it is drawn in tiles of 16x8 (2 ms), each waited for; a finished tile is
// read back and kept in Documents/fc27_light_<call>.bin, and the next start takes it from there. When the GPU no longer answers the app closes: opened again it goes on where it was.
enum { LT_W = 16, LT_H = 8, LT_N = 128 / LT_W * (128 / LT_H) };
typedef struct { uint32_t magic, pf, bpp, call; uint8_t done[LT_N]; uint8_t px[]; } lt_file;
static int lt_save(const char *path, const lt_file *f, size_t size) {
    char tmp[1100]; snprintf(tmp, sizeof tmp, "%s.new", path);
    FILE *h = fopen(tmp, "wb"); if (!h) return 0;
    int ok = fwrite(f, 1, size, h) == size; ok &= !fclose(h);
    return ok && !rename(tmp, path);
}
static int lone_table(const p_draw *dw) {
    if (lone_max() <= 0 || !S.prog || dw->prim == DM_PRIM_MESH_TASKS || !R.has_rt || !R.rt.n || !R.rt.color[0]) return 0;
    const tex_t *t = R.rt.color[0];
    if (t->d.width != 128 || t->d.height != 128) return 0;
    prog_resolve();
    NvProg *pr = S.prog ? prog_get(S.prog) : nil;
    if (!pr || !pr->sh[1] || strncmp(pr->sh[1]->key, "7c99f8064da9d7da", 16)) return 0;
    static uint32_t calls; uint32_t call = calls++;
    p_scissor sc = R.sc; int has = R.has_sc;
    lone_sync("before the lighting table");
    // One pixel first, so the pass and the target are the game's whatever comes from the file
    R.sc = (p_scissor){127, 127, 1, 1}; R.has_sc = 1; g_ed_dirty |= ED_SC; draw_(dw, NULL);
    uint64_t ser_; int lv = 0, sl = 0; rt_sub(&R.rt, 0, &ser_, &lv, &sl);
    id<MTLTexture> m = tex_mtl_all(t); size_t bpp = m ? mtl_pf_bytes(m.pixelFormat) : 0;
    int keep = m && bpp && bpp <= 16 && lv == 0 && sl == 0 && R.rt.n == 1 && call < 4;
    size_t size = sizeof(lt_file) + 128 * 128 * (bpp ? bpp : 1); lt_file *f = calloc(1, size); char path[1024];
    snprintf(path, sizeof path, "%s/Documents/fc27_light_%u.bin", NSHomeDirectory().UTF8String, call);
    int had = 0;
    if (keep) {
        FILE *h = fopen(path, "rb");
        if (h) {
            if (fread(f, 1, size, h) != size || f->magic != 0x314C5446u || f->pf != (uint32_t)m.pixelFormat || f->bpp != bpp || f->call != call) memset(f, 0, size);
            fclose(h);
        }
        f->magic = 0x314C5446u; f->pf = (uint32_t)m.pixelFormat; f->bpp = (uint32_t)bpp; f->call = call;
        for (int i = 0; i < LT_N; i++) had += f->done[i] != 0;
    }
    int made = 0, bad = 0, dead = 0;
    for (int i = 0; i < LT_N && !dead; i++) {
        int x = i % (128 / LT_W) * LT_W, y = i / (128 / LT_W) * LT_H;
        if (f->done[i]) continue;
        for (int k = 0; k < 6; k++) {
            R.sc = (p_scissor){x, y, LT_W, LT_H}; R.has_sc = 1; g_ed_dirty |= ED_SC;
            draw_(dw, NULL);
            size_t row = LT_W * bpp, img = row * LT_H, ao = 0; id<MTLBuffer> ab = nil;
            if (keep) { ao = arena_alloc(img, &ab); enc_b_copy_texture_buffer(blit(), m, 0, 0, MTLOriginMake((NSUInteger)x, (NSUInteger)y, 0), MTLSizeMake(LT_W, LT_H, 1), ab, ao, row, img); }
            char what[64]; snprintf(what, sizeof what, "lighting table tile %d,%d try %d", x, y, k + 1);
            int r = lone_sync(what);
            if (!r) {
                made++;
                if (keep) {
                    for (int j = 0; j < LT_H; j++) memcpy(f->px + ((size_t)(y + j) * 128 + (size_t)x) * bpp, (const uint8_t *)ab.contents + ao + (size_t)j * row, row);
                    f->done[i] = 1;
                }
                break;
            }
            bad++; if (r < 0) { dead = 1; break; }
            usleep(200000);   // the GPU restarts after a hang
        }
    }
    int saved = keep && made ? lt_save(path, f, size) : 0, all = 0;
    for (int i = 0; i < LT_N; i++) all += f->done[i] != 0;
    MLOG("%s[lone] lighting table %u: %d of %d tiles kept (%d from the file, %d made now, %d failures), file %s", bad ? "[RED] " : "", call, all, LT_N, had, made, bad,
         !keep ? "not used for this target" : saved ? "written" : made ? "NOT written" : "complete");
    if (dead) {
        MLOG("[RED] [lone] the GPU no longer answers: the app closes, and goes on from the kept tiles when it is opened again");
        fflush(NULL); usleep(300000); _exit(88);
    }
    if (keep && had) {   // the kept tiles, over what the target holds
        id<MTLBuffer> ab; size_t row = 128 * bpp, ao = arena_alloc(row * 128, &ab);
        memcpy((uint8_t *)ab.contents + ao, f->px, row * 128);
        for (int i = 0; i < LT_N; i++) if (f->done[i]) {
            int x = i % (128 / LT_W) * LT_W, y = i / (128 / LT_W) * LT_H;
            enc_b_copy_buffer_texture(blit(), ab, ao + ((size_t)y * 128 + (size_t)x) * bpp, row, row * LT_H, MTLSizeMake(LT_W, LT_H, 1), m, 0, 0, MTLOriginMake((NSUInteger)x, (NSUInteger)y, 0));
        }
        sparse_gpu_wrote(t); tu_wrote(m);
    }
    free(f);
    R.sc = sc; R.has_sc = has; g_ed_dirty |= ED_SC;
    return 1;
}
