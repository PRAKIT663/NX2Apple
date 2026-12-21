// CueProbe phase 0 (Connections EU): records which game files the voice system opens and which byte
// ranges of sound.cpk it reads while the game runs, to Documents/ThaiLanguage/VoiceProbe-<session>.jsonl.
// It only observes nn::fs calls the host already serves: no audio, no microphone, nothing leaves the device.
// The game threads only copy an event into a bounded lock-free queue (a full queue drops and counts);
// one writer thread does all file I/O. Bank, cue and mode are written as "unknown": they are resolved
// offline against the build's CPK / ACB survey (cue_map.tsv), never guessed here.
#pragma once
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>

#define CP_QN 8192u
typedef struct { uint64_t t_us, off, len; uint8_t kind; char path[110]; } cp_ev;   // kind 1 open, 2 read
typedef struct { _Atomic uint64_t seq; cp_ev ev; } cp_cell;
static cp_cell cp_q[CP_QN];
static _Atomic uint64_t cp_head, cp_drops;
static uint64_t cp_tail;
static _Atomic int cp_state;              // 0 not started, 1 on, -1 off (no ThaiLanguage folder)
static uint64_t cp_t0_ns;
static _Atomic uint64_t cp_handles[32];   // image handles of the open sound.cpk files
static char cp_hpath[32][110];

static uint64_t cp_now_ns(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec; }

static void cp_push(uint8_t kind, const char *path, uint64_t off, uint64_t len) {
    uint64_t pos = atomic_load_explicit(&cp_head, memory_order_relaxed);
    cp_cell *c;
    for (;;) {
        c = &cp_q[pos & (CP_QN - 1)];
        uint64_t seq = atomic_load_explicit(&c->seq, memory_order_acquire);
        int64_t dif = (int64_t)(seq - pos);
        if (dif == 0) { if (atomic_compare_exchange_weak_explicit(&cp_head, &pos, pos + 1, memory_order_relaxed, memory_order_relaxed)) break; }
        else if (dif < 0) { atomic_fetch_add_explicit(&cp_drops, 1, memory_order_relaxed); return; }
        else pos = atomic_load_explicit(&cp_head, memory_order_relaxed);
    }
    c->ev.t_us = (cp_now_ns() - cp_t0_ns) / 1000; c->ev.off = off; c->ev.len = len; c->ev.kind = kind;
    strncpy(c->ev.path, path ? path : "", sizeof c->ev.path - 1); c->ev.path[sizeof c->ev.path - 1] = 0;
    atomic_store_explicit(&c->seq, pos + 1, memory_order_release);
}

static void cp_json_str(FILE *f, const char *s) {
    fputc('"', f);
    for (; *s; s++) { unsigned char ch = (unsigned char)*s; if (ch == '"' || ch == '\\') fputc('\\', f), fputc(ch, f); else if (ch < 0x20) fprintf(f, "\\u%04x", ch); else fputc(ch, f); }
    fputc('"', f);
}

static void *cp_writer(void *arg) {
    FILE *f = arg; uint64_t last_drops = 0; char session[32];
    time_t now = time(NULL); struct tm tm; localtime_r(&now, &tm); strftime(session, sizeof session, "%Y%m%d-%H%M%S", &tm);
    for (;;) {
        int wrote = 0;
        for (;;) {
            cp_cell *c = &cp_q[cp_tail & (CP_QN - 1)];
            if (atomic_load_explicit(&c->seq, memory_order_acquire) != cp_tail + 1) break;
            cp_ev e = c->ev;
            atomic_store_explicit(&c->seq, cp_tail + CP_QN, memory_order_release);
            cp_tail++;
            fprintf(f, "{\"session\":\"%s\",\"timeMs\":%.3f,\"event\":\"%s\",\"file\":", session, e.t_us / 1000.0, e.kind == 1 ? "open" : "read");
            cp_json_str(f, e.path);
            if (e.kind == 2) fprintf(f, ",\"offset\":%llu,\"length\":%llu", (unsigned long long)e.off, (unsigned long long)e.len);
            fputs(",\"mode\":\"unknown\",\"bank\":\"unknown\",\"cueId\":\"unknown\",\"cueName\":\"unknown\",\"language\":\"unknown\",\"scene\":\"unknown\"}\n", f);
            wrote = 1;
        }
        uint64_t d = atomic_load_explicit(&cp_drops, memory_order_relaxed);
        if (d != last_drops) { fprintf(f, "{\"session\":\"%s\",\"event\":\"dropped\",\"count\":%llu}\n", session, (unsigned long long)(d - last_drops)); last_drops = d; wrote = 1; }
        if (wrote) fflush(f);
        usleep(50000);
    }
    return NULL;
}

static int cp_start(void) {
    int st = atomic_load_explicit(&cp_state, memory_order_acquire);
    if (st) return st > 0;
    static pthread_mutex_t once = PTHREAD_MUTEX_INITIALIZER;   // first file open only, a loader thread, never the audio thread
    pthread_mutex_lock(&once);
    if (!(st = atomic_load(&cp_state))) {
        for (uint64_t i = 0; i < CP_QN; i++) atomic_store_explicit(&cp_q[i].seq, i, memory_order_relaxed);
        cp_t0_ns = cp_now_ns();
        st = -1;
        struct stat sb;
        if (stat("ThaiLanguage", &sb) == 0 && S_ISDIR(sb.st_mode)) {
            char name[96]; time_t now = time(NULL); struct tm tm; localtime_r(&now, &tm);
            strftime(name, sizeof name, "ThaiLanguage/VoiceProbe-%Y%m%d-%H%M%S.jsonl", &tm);
            FILE *f = fopen(name, "wx");
            pthread_t th;
            if (f && pthread_create(&th, NULL, cp_writer, f) == 0) { pthread_detach(th); st = 1; fprintf(stderr, "CueProbe: recording %s\n", name); }
            else if (f) fclose(f);
        }
        atomic_store_explicit(&cp_state, st, memory_order_release);
    }
    pthread_mutex_unlock(&once);
    return st > 0;
}

static int cp_is_sound(const char *p) { size_t n = strlen(p); return n >= 9 && !strcasecmp(p + n - 9, "sound.cpk"); }

static void cue_probe_open(const char *path, uint64_t handle) {
    if (!path || !cp_start()) return;
    cp_push(1, path, 0, 0);
    if (!cp_is_sound(path)) return;
    for (int i = 0; i < 32; i++) {
        uint64_t cur = atomic_load(&cp_handles[i]);
        if (cur == handle) return;
        uint64_t zero = 0;
        if (!cur && atomic_compare_exchange_strong(&cp_handles[i], &zero, handle)) {
            strncpy(cp_hpath[i], path, sizeof cp_hpath[i] - 1);
            return;
        }
    }
}

static void cue_probe_read(uint64_t handle, int64_t off, size_t got) {
    if (atomic_load_explicit(&cp_state, memory_order_relaxed) <= 0) return;
    for (int i = 0; i < 32; i++) {
        uint64_t cur = atomic_load_explicit(&cp_handles[i], memory_order_relaxed);
        if (!cur) return;
        if (cur == handle) { cp_push(2, cp_hpath[i], (uint64_t)off, got); return; }
    }
}
