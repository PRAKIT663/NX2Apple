// FC 27 on the A16: the game makes its lighting tables once, in one early frame, and the GPU hangs in that frame. Everything in the failed command buffer is lost and never made again:
// the 128x128 table every lit shader reads (serial 417) was all zero in a match, and the scene black. So the first dispatches of each compute shader run in a command buffer of their own,
// with nothing else on the GPU: a hang loses one dispatch, which runs once more, and the log names it. The table's own draw runs in strips, for the same reason.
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
        if (f.error) { err = 1; MLOG("[RED] [lone] %s", f.error.localizedDescription.UTF8String); }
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
    static int n; if (r || n++ < 160) MLOG("%s[lone] frame %llu pass %llu: %s: %s, GPU %.2f ms", r ? "[RED] " : "", (unsigned long long)atomic_load(&g_cur_frame), g_stat_pass, what, r < 0 ? "no answer" : r ? "FAILED" : "ok", ok ? ms : 0.0);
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
// The lighting table's draw: a triangle over the 128x128 target, thousands of samples a pixel. In strips of 16 rows, each waited for and made again if it fails
static int lone_table(const p_draw *dw) {
    if (lone_max() <= 0 || !S.prog || dw->prim == DM_PRIM_MESH_TASKS || !R.has_rt || !R.rt.n || !R.rt.color[0]) return 0;
    const tex_t *t = R.rt.color[0];
    if (t->d.width != 128 || t->d.height != 128) return 0;
    prog_resolve();
    NvProg *pr = S.prog ? prog_get(S.prog) : nil;
    if (!pr || !pr->sh[1] || strncmp(pr->sh[1]->key, "7c99f8064da9d7da", 16)) return 0;
    p_scissor sc = R.sc; int has = R.has_sc;
    lone_sync("before the lighting table");
    for (int y = 0; y < 128; y += 16) for (int k = 0; k < 3; k++) {
        R.sc = (p_scissor){0, y, 128, 16}; R.has_sc = 1; g_ed_dirty |= ED_SC;
        draw_(dw, NULL);
        char what[64]; snprintf(what, sizeof what, "lighting table rows %d-%d try %d", y, y + 15, k + 1);
        if (!lone_sync(what)) break;
    }
    R.sc = sc; R.has_sc = has; g_ed_dirty |= ED_SC;
    return 1;
}
