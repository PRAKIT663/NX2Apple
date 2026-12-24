#!/usr/bin/env python3
"""FC 27 look on the nxnative-nobc engine, after tools/naruto/prepare.py, the activation theme and files_skin.py.

  install.py <engine folder>
Own artwork: no EA or FIFA logo. The activation checks (key, signature, server calls) are not touched, only texts, colours, the
picture and the Keychain name, so a code entered here stays for later versions of this app and does not mix with the Naruto app's.
Every edit has to match exactly once."""
import json, re, sys
from pathlib import Path

here, engine = Path(__file__).resolve().parent, Path(sys.argv[1]).resolve()
src = engine / "dm/ios/Sources"

def edit(path, *pairs, times=1):
    s = path.read_text(encoding="utf-8")
    for old, new in pairs:
        if s.count(old) != times: raise SystemExit(f"{path.name}: expected {times}, found {s.count(old)}: {old[:80]!r}")
        s = s.replace(old, new)
    path.write_text(s, encoding="utf-8")

def as_bytes(name):
    d = (here / name).read_bytes()
    return ",\n".join(",".join(map(str, d[i:i + 64])) for i in range(0, len(d), 64))

# ---- 1. Activation page ----
gate = src / "NarutoActivation.h"
s = gate.read_text(encoding="utf-8")
checks = lambda t: [re.search(p, t, re.S)[0] for p in (r"static BOOL NRValid\(.*?\n}\n", r"static BOOL NRSave\(.*?\n}\n", r"static NSString \*NRInstallation\(.*?\n}\n")]
before = checks(s)
s, n = re.subn(r"static const unsigned char artwork\[\] = \{.*?\};", lambda m: "static const unsigned char artwork[] = {" + as_bytes("activation.jpg") + "};", s, count=1, flags=re.S)
if n != 1: raise SystemExit("activation: artwork not found")
gate.write_text(s, encoding="utf-8")
BUILD = __import__("os").environ.get("GITHUB_RUN_NUMBER", "0")   # shown on the start page and in the IPA's name
edit(gate,
     ('kSecAttrService:@"Naruto-Storm4-A16/offline/v1"', 'kSecAttrService:@"FC27-NX/offline/v1"'),
     ("[UIColor colorWithRed:1 green:0.79 blue:0.13 alpha:1]", "[UIColor colorWithRed:0.831 green:1 blue:0.227 alpha:1]"),
     ("v.backgroundColor = [UIColor colorWithWhite:0.035 alpha:1];", "v.backgroundColor = [UIColor colorWithRed:0.016 green:0.063 blue:0.047 alpha:1];"),
     ("art.contentMode = UIViewContentModeScaleAspectFit;", "art.contentMode = UIViewContentModeScaleAspectFill; art.clipsToBounds = YES;"),
     ("[art.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor]", "[art.leadingAnchor constraintEqualToAnchor:v.leadingAnchor]"),
     ("[scroll.leadingAnchor constraintEqualToAnchor:safe.centerXAnchor constant:8]", "[scroll.leadingAnchor constraintEqualToAnchor:safe.centerXAnchor constant:18]"),
     ("field.backgroundColor = [UIColor colorWithWhite:0.13 alpha:1];", "field.backgroundColor = [UIColor colorWithRed:0.055 green:0.149 blue:0.114 alpha:1];"),
     ('label(@"เปิดใช้งานเกม", 28);', 'label(@"เปิดใช้งาน FC 27", 28);'),
     ("กรุณาตรวจรหัส Naruto", "กรุณาตรวจรหัสเปิดใช้งาน"))
edit(gate, ("แล้ววางรหัส Naruto ที่คุณเอส่งให้", "แล้ววางรหัสเปิดใช้งานที่คุณเอส่งให้"), times=2)
if checks(gate.read_text(encoding="utf-8")) != before: raise SystemExit("activation: a check changed")

# ---- 2. Touch buttons ----
pad = src / "DmGamepad.m"
groups = json.loads((here / "pad.json").read_text())["groups"]
names = {"face", "stick", "dpad", "minus", "plus", "l3", "r3", "A", "B", "X", "Y", "ZL", "L", "ZR", "R"}
for k, v in groups.items():
    x, y, z = map(float, v.split(","))
    if k not in names or not (0 <= x <= 1 and 0 <= y <= 1 and .5 <= z <= 2): raise SystemExit(f"pad.json: {k}")
(src / "NarutoArena.h").write_text("#define NR_ARENA_GROUPS @{" + ", ".join(f'@"{k}": @"{v}"' for k, v in groups.items()) + "}\n")
edit(pad,
     ("static BOOL fullOnly(int b) {", (here / "Icons.inc").read_text(encoding="utf-8") + "static BOOL fullOnly(int b) {"),
     ("CALayer *_buttonArt[4];", "CALayer *_buttonArt[4]; CAShapeLayer *_fcIcon[B_N];"),
     ("k_idle = [UIColor colorWithRed:0.08 green:0.11 blue:0.17 alpha:0.63]; k_on = UIColor.systemOrangeColor; k_line = [UIColor colorWithRed:1 green:0.65 blue:0.24 alpha:0.83];",
      "k_idle = [UIColor colorWithRed:0.02 green:0.09 blue:0.065 alpha:0.60]; k_on = [UIColor colorWithRed:0.831 green:1 blue:0.227 alpha:0.95]; k_line = [UIColor colorWithRed:0.831 green:1 blue:0.227 alpha:0.80];"),
     ("            if (names[b]) _label[b] = label(_key[b], names[b]);",
      """            CGPathRef probe = fc_icon_path(b);
            if (probe) {
                CGPathRelease(probe);
                _fcIcon[b] = [CAShapeLayer layer]; _fcIcon[b].fillColor = nil; _fcIcon[b].strokeColor = UIColor.whiteColor.CGColor;
                _fcIcon[b].lineCap = kCALineCapRound; _fcIcon[b].lineJoin = kCALineJoinRound;
                [_key[b] addSublayer:_fcIcon[b]];
            }
            if (names[b]) _label[b] = label(_key[b], names[b]);"""),
     ("    CGFloat mr = K_MENU_R * u; CGPoint mc = self.menuCenter;",
      """    for (int b = 0; b < B_N; b++) if (_fcIcon[b]) {   // the drawing in the middle, the button's letter small below it
        CGPoint c = b <= B_Y ? [self facePos:b] : [self dropCenter:b]; CGFloat r = b <= B_Y ? [self faceRadius:b] : [self dropR:b];
        fc_icon_place(_fcIcon[b], b, c, r);
        placeLabel(_label[b], CGPointMake(c.x, c.y + r * 0.66), r * 0.38);
    }
    CGFloat mr = K_MENU_R * u; CGPoint mc = self.menuCenter;"""),
     ("_label[b].foregroundColor = (on ? k_textOn : k_text).CGColor; }",
      """_label[b].foregroundColor = (on ? k_textOn : k_text).CGColor;
        if (_fcIcon[b]) {
            _fcIcon[b].strokeColor = on ? [UIColor colorWithRed:0.02 green:0.09 blue:0.065 alpha:1].CGColor : UIColor.whiteColor.CGColor;
            _fcIcon[b].hidden = _skin[b] != nil || (b <= B_Y && _buttonArt[b].contents != nil);   // the player's own picture replaces it
        } }"""))
edit(src / "NarutoPadFiles.inc", ('@"Naruto-controls.json"', '@"FC27-controls.json"'), ("ไม่ตรงกับผังปุ่มของ Naruto", "ไม่ตรงกับผังปุ่มของเกมนี้"))

# ---- 3. Cover and launcher ----
(src / "FCCover.h").write_text("static const unsigned char k_fc_cover[] = {" + as_bytes("cover.jpg") + "};\n")
edit(src / "front_ios.m", ('#import "NarutoActivation.h"\n',
     '#import "NarutoActivation.h"\n#import "FCCover.h"\nconst void *fc_cover_bytes(int *length) { *length = (int)sizeof k_fc_cover; return k_fc_cover; }\n'))
b = src / "DmIOS-Bridging-Header.h"
b.write_text(b.read_text() + "const void *fc_cover_bytes(int *length);   // the launcher's cover, a JPEG (front_ios.m)\n")
launcher = src / "Launcher.swift"
edit(launcher,
     ("private struct LauncherView: View {", (here / "Style.swift").read_text(encoding="utf-8") + "\nprivate struct LauncherView: View {"),
     ("""                    header(icon: 96)
                        .padding(16)
                        .frame(width: geometry.size.width / 3, height: geometry.size.height)
                    settingsPane.frame(width: geometry.size.width * 2 / 3)""",
      """                    header(icon: 96)
                        .padding(.leading, 4).padding(.trailing, 20).padding(.vertical, 14)
                        .frame(width: geometry.size.width * 0.40, height: geometry.size.height, alignment: .bottomLeading)
                    settingsPane.frame(width: geometry.size.width * 0.60)"""),
     ("""                    header(icon: 72).padding(.horizontal, 16).padding(.vertical, 12)
                    settingsPane""",
      """                    header(icon: 72).padding(.horizontal, 20).padding(.vertical, 14)
                        .frame(maxWidth: .infinity, minHeight: geometry.size.height * 0.34, alignment: .bottomLeading)
                    settingsPane"""),
     ("        .background(Surface.ground.ignoresSafeArea())\n        .preferredColorScheme(.dark)",
      "        .background(FCBackdrop().ignoresSafeArea())\n        .tint(FCStyle.volt)\n        .preferredColorScheme(.dark)"),
     ("""        VStack(spacing: size > 72 ? 14 : 8) {
            GameIcon(art: appIcon().map { Image(uiImage: $0) }, side: size)
""", """        VStack(alignment: .leading, spacing: 6) {
"""),
     ("""            Text((info("CFBundleDisplayName") as? String) ?? "Game")
                .font(.system(.title, design: .rounded).weight(.bold)).multilineTextAlignment(.center).lineLimit(3)
            Text(([Self.publisher] + [""", """            Text(([info("CFBundleDisplayName") as? String, "บิลด์ """ + BUILD + """"] + ["""),   # the cover carries the big 27
     ('Label("เริ่มเกม", systemImage: "play.fill").font(.system(.title3, design: .rounded).weight(.semibold)).frame(maxWidth: 220)', 'Label("เริ่มเกม", systemImage: "play.fill")'),
     ("        if #available(iOS 26.0, *) { button.buttonStyle(.glassProminent) } else { button.buttonStyle(.borderedProminent) }", "        button.buttonStyle(FCPlayStyle()).padding(.top, 6)"),
     ("""            VStack(spacing: 12) {
                Box {
                    ForEach(m.settings.filter { $0.basic && m.visible($0) })""", """            VStack(alignment: .leading, spacing: 12) {
                Text("ภาพและการตั้งค่า").font(.title3.weight(.bold)).foregroundStyle(.white).padding(.horizontal, 4)
                Box {
                    ForEach(m.settings.filter { $0.basic && m.visible($0) })"""))
s = launcher.read_text(encoding="utf-8")   # Play first, the version under it
m = re.search(r"(            Text\(\(\[info\(\"CFBundleDisplayName.*?lineLimit\(1\)\n)(            playButton\n)", s, re.S)
if not m: raise SystemExit("launcher: version line not found")
s = s[:m.start()] + m[2] + m[1] + s[m.end():]
a = s.index("    private func appIcon() -> UIImage? {"); z = s.index("\n}\n", a)
launcher.write_text(s[:a].rstrip() + s[z:], encoding="utf-8")   # the cover replaced the icon tile
rows = src / "LauncherRow.swift"
edit(rows,
     ("UIColor(white: 0.11, alpha: 1)", "UIColor(red: 0.016, green: 0.063, blue: 0.047, alpha: 1)"),
     ("UIColor(white: 0.18, alpha: 1)", "UIColor(red: 0.051, green: 0.137, blue: 0.106, alpha: 1)"),
     ('        "DM_OPMODE": "console.handheld",', '        "DM_OPMODE": "console.handheld",\n        "DM_NARUTO_OUTPUT": "aspectratio",'))

# ---- 4. Settings: resolution first ----
table = engine / "dm/games/settings.tsv"
lines = table.read_text(encoding="utf-8").splitlines(keepends=True)
def row(name):
    i, = [i for i, l in enumerate(lines) if l.startswith(name + "\t")]
    return i, lines[i].rstrip("\n").split("\t")
i, f = row("DM_NARUTO_OUTPUT")
if [o.split("=")[0] for o in f[2].split(",")] != ["0", "480", "540", "720", "-1"]: raise SystemExit("settings: resolution choices changed")
f[2] = "0=อัตโนมัติ,360=360p,432=432p,480=480p,540=540p,720=720p,1080=1080p,-1=ตามหน้าจอ"
f[6] = "ความละเอียดภาพ"
f[7] = "ยิ่งต่ำยิ่งเย็นและลื่นขึ้น ยิ่งสูงยิ่งคม อัตโนมัติใช้ 540p และลดเป็น 480p เมื่อเครื่องร้อนหรือเปิดโหมดประหยัดพลังงาน"
del lines[i]
at, _ = row("DM_FPS_TARGET"); lines.insert(at, "\t".join(f) + "\n")
def change(name, **kw):
    i, f = row(name)
    for k, v in kw.items(): f[{"default": 3, "label": 6, "note": 7}[k]] = v
    lines[i] = "\t".join(f) + "\n"
change("DM_FPS_TARGET", label="เฟรมเรตของเกม", note="30 เครื่องเย็นกว่า 60 ลื่นกว่าแต่ร้อนเร็ว")
change("DM_METAL_HUD", default="0")
change("DM_NVN_PREFETCH", default="0")   # the engine's own default on iOS: loading every shader early takes memory for good (#3561)
i, f = row("DM_FPS"); del lines[i]        # a second frame-rate row; the game's own rate is the one above
table.write_text("".join(lines), encoding="utf-8")

# ---- 5. Black box: the app went away at Play with nothing in log.txt. The host's crash handler prints through stdio and leaves with _exit, so a second
# fault while it prints loses everything. One plain write() comes first now, exit() leaves a line too, and each step after Play is logged.
crash = engine / "dm/host/crash.c"
edit(crash,
     ("static void on_crash(int sig, siginfo_t *si, void *uc_) {\n    ucontext_t *uc = uc_;\n", """extern const struct mach_header *_dyld_get_image_header(uint32_t);
static void bb_write(const char *b, int n, size_t cap) { if (n > 0 && write(2, b, (size_t)n < cap ? (size_t)n : cap - 1) < 0) {} }
static void bb_frames(uint64_t fp) {   // return addresses in the app itself as main+offset; read with vm_read_overwrite, which cannot fault
    uint64_t base = (uint64_t)(uintptr_t)_dyld_get_image_header(0);
    for (int i = 0; i < 24 && fp && !(fp & 7); i++) {
        uint64_t next = 0, ra = 0; char b[96];
        if (!crash_read_u64(fp, 0, &next) || !crash_read_u64(fp, 8, &ra)) break;
        ra &= 0x7fffffffffull;
        bb_write(b, snprintf(b, sizeof b, "[box]   ra=%#llx main%+lld\\n", (unsigned long long)ra, (long long)(ra - base)), sizeof b);
        if (next <= fp) break;
        fp = next;
    }
}
static void bb_exit(void) { char b[64]; bb_write(b, snprintf(b, sizeof b, "\\n[box] exit() called\\n"), sizeof b); bb_frames((uint64_t)(uintptr_t)__builtin_frame_address(0)); }
static void on_crash(int sig, siginfo_t *si, void *uc_) {
    ucontext_t *uc = uc_;
"""),
     ("    crash_gate(sig);\n    dm_session_events_end_crash_sig(sig);\n", """    {
        static _Atomic int n; char b[256]; uint64_t base = (uint64_t)(uintptr_t)_dyld_get_image_header(0);
        uint64_t pc = uc->uc_mcontext->__ss.__pc & 0x7fffffffffull, lr = uc->uc_mcontext->__ss.__lr & 0x7fffffffffull;
        if (atomic_fetch_add(&n, 1) < 4) {
            bb_write(b, snprintf(b, sizeof b, "\\n[box] signal %d code %d addr %#llx pc %#llx main%+lld lr %#llx main%+lld main thread %d\\n", sig, si->si_code, (unsigned long long)(uintptr_t)si->si_addr,
                                 (unsigned long long)pc, (long long)(pc - base), (unsigned long long)lr, (long long)(lr - base), pthread_main_np()), sizeof b);
            bb_frames(uc->uc_mcontext->__ss.__fp);
        }
    }
    crash_gate(sig);
    dm_session_events_end_crash_sig(sig);
"""),
     ("void crash_install(void) {\n", "void crash_install(void) {\n    atexit(bb_exit);\n"))
edit(launcher,
     ("    private func start() {\n", '    private func start() {\n        fputs("[box] play pressed\\n", stderr)\n'),
     ("    private func go(_ choice: String?) {\n        asking = nil\n        AccountUsers.applyToEnv()\n",
      '    private func go(_ choice: String?) {\n        fputs("[box] go\\n", stderr)\n        asking = nil\n        AccountUsers.applyToEnv()\n        fputs("[box] user set\\n", stderr)\n'),
     ("        guard let h = host else { return }\n        model.apply()\n        LanPlay.finish()\n        host = nil\n        h.dismiss(animated: false) { done() }\n",
      '        guard let h = host else { fputs("[box] no launcher to close\\n", stderr); return }\n        model.apply()\n        fputs("[box] settings applied\\n", stderr)\n        LanPlay.finish()\n        host = nil\n        h.dismiss(animated: false) { fputs("[box] launcher closed\\n", stderr); done() }\n'))
edit(src / "front_ios.m",
     ("- (void)startGame {\n    if (self.game) return;\n", '- (void)startGame {\n    if (self.game) return;\n    LOG("[box] start game");\n'),
     ("    self.game = [[DmGameView alloc] initWithFrame:self.view.bounds];\n    dm_prewarm_upload_schedule();\n",
      '    self.game = [[DmGameView alloc] initWithFrame:self.view.bounds];\n    LOG("[box] game view");\n    dm_prewarm_upload_schedule();\n'),
     ("    dm_haptics_apple_init();\n    self.pad = dm_gamepad_view(self.view.bounds);\n",
      '    dm_haptics_apple_init();\n    LOG("[box] haptics");\n    self.pad = dm_gamepad_view(self.view.bounds);\n    LOG("[box] pad");\n'),
     ("    front_ios_boot();\n}\n", '    LOG("[box] boot");\n    front_ios_boot();\n}\n'))
edit(src / "main.m",
     ("- (void)sceneWillResignActive:(UIScene *)s { ", '- (void)sceneWillResignActive:(UIScene *)s { fprintf(stderr, "[box] resign active\\n"); '),
     ("- (void)sceneDidEnterBackground:(UIScene *)s { ", '- (void)sceneDidEnterBackground:(UIScene *)s { fprintf(stderr, "[box] background\\n"); '),
     ("- (void)sceneDidBecomeActive:(UIScene *)s { ", '- (void)sceneDidBecomeActive:(UIScene *)s { fprintf(stderr, "[box] active\\n"); '))

# The code field keeps what was typed when the page comes back (texts only: nothing about how a code is checked).
edit(gate,
     ('    field.placeholder = @"กรอกรหัส";\n', '    static NSString *typed;   // until the app ends\n    field.placeholder = @"กรอกรหัส"; field.text = typed;\n'),
     ("        NSString *code = input.lowercaseString;\n", "        typed = input;\n        NSString *code = input.lowercaseString;\n"))
if checks(gate.read_text(encoding="utf-8")) != before: raise SystemExit("activation: a check changed")

# ---- 6. Black scene on the A16: the first dispatches of each compute shader and the lighting table's draw run alone on the GPU (lone.inc) ----
edit(engine / "dm/gfx/nvn/nvn_mtl.m",
     ("    uint64_t loop_sub, loop_gpu; _Atomic int loop_reported;", "    uint16_t lone_n; uint8_t lone_bad;   // lone_dispatch\n    uint64_t loop_sub, loop_gpu; _Atomic int loop_reported;"),
     ("static void draw_copy_indexed(const p_draw_idx *di) {", (here / "lone.inc").read_text(encoding="utf-8") + "static void draw_copy_indexed(const p_draw_idx *di) {"),
     ("mesh_tasks_draw(dw); else draw_(dw, NULL); cp_end(5, cs); g_exec_next = NULL; break; }   // Lookahead start point",
      "mesh_tasks_draw(dw); else if (!lone_table(dw)) draw_(dw, NULL); cp_end(5, cs); g_exec_next = NULL; break; }   // Lookahead start point"),
     ("                g_fb_tiled_bar = 0; dispatch(a); break;", "                g_fb_tiled_bar = 0; lone_dispatch(a); break;"))
# ---- 7. Without BC (A16): compressed textures the GPU itself writes, shirts and arms among them (nobc.inc) ----
msl = "\n".join('"' + l.replace("\\", "\\\\").replace('"', '\\"') + '\\n"' for l in (here / "nobc.msl.inc").read_text(encoding="utf-8").splitlines())
edit(engine / "dm/gfx/nvn/nvn_mtl.m",
     ("// After a buffer-to-texture copy into it: the region from the copy's source, at GPU address src",
      """// As gsb_target, and without BC also a compressed texture in memory only the GPU uses: its blocks are read back from there (nobc.inc)
static int nobc_target(const tex_t *t) {
    return gsb_target(t) || (t && no_bc() && nvn_fmt_bc(t->d.format) && gsb_on() && t->mem && t->pool && !(t->pool->flags & NVN_MEMORY_POOL_FLAGS_VIRTUAL) && t->d.samples <= 1
                             && t->d.target != NVN_TEXTURE_TARGET_BUFFER && t->d.target != NVN_TEXTURE_TARGET_1D_ARRAY);
}
// After a buffer-to-texture copy into it: the region from the copy's source, at GPU address src"""),
     ("    if (!n || !gsb_target(t) || !nvn_fmt_bpb(t->d.format, &bw, &bh) || bw <= 0 || bh <= 0) return;", "    if (!n || !nobc_target(t) || !nvn_fmt_bpb(t->d.format, &bw, &bh) || bw <= 0 || bh <= 0) return;"),
     ("static void copy_b2t(const p_copy_b2t *c, uint32_t size) {\n", (here / "nobc.inc").read_text(encoding="utf-8").replace("@MSL@", msl) + "static void copy_b2t(const p_copy_b2t *c, uint32_t size) {\n"),
     ("    uint32_t upf; int ubpp;\n    if (is_astc4(t.pixelFormat) && nvn_fmt_bc((uint32_t)c->tex->d.format)) {",
      """    uint32_t upf; int ubpp;
    if (!is3d && nobc_can(c->tex, t)) {   // nobc.inc
        for (int z = 0; z < nz; z++) nobc_put(c->tex, t, level, layer0 + (unsigned)c->r.zoffset + (unsigned)z, (uint32_t)c->r.xoffset, (uint32_t)c->r.yoffset, (uint32_t)c->r.width, (uint32_t)c->r.height, sb.gpuAddress + mo + (size_t)z * img, row);
        nobc_note(0, c->tex, level, (uint32_t)c->r.width, (uint32_t)c->r.height);
        finish_b2t(c, t, level, layer0, is3d, nz, paired ? &pair : NULL, sb.gpuAddress + mo, row, img);
        return;
    }
    if (is_astc4(t.pixelFormat) && nvn_fmt_bc((uint32_t)c->tex->d.format)) {"""),
     ('on = !(e && !strcmp(e, "0")) && !no_bc(); if (!on) MLOG("DM_NVN_BC_ALIAS=0', 'on = !(e && !strcmp(e, "0")) && (!no_bc() || nobc_gpu()); if (!on) MLOG("DM_NVN_BC_ALIAS=0'),
     ("    if (!mt || !bcp_find(t, o)) return 0;\n", "    if (!mt || !bcp_find(t, o)) return 0;\n    if (no_bc()) return 1;   // nobc.inc: every write of the uncompressed side is in the compressed one already\n"),
     ("    bcp_geo g;\n    if (first >= end || !bcp_geom(m, level, bx, by, nx, ny, om, level, bx, by, &g) || !g.img) return;\n",
      """    if (no_bc()) {   // nobc.inc; the other way there are no blocks to copy
        if (to_bc) for (unsigned s = first; s < end; s++) if (!nobc_alias(m, level, s, bx, by, nx, ny, &o, om)) return;
        return;
    }
    bcp_geo g;
    if (first >= end || !bcp_geom(m, level, bx, by, nx, ny, om, level, bx, by, &g) || !g.img) return;
"""),
     ("static int bcp_up_blocks(id<MTLTexture> from, id<MTLTexture> to) {\n", "static int bcp_up_blocks(id<MTLTexture> from, id<MTLTexture> to) {\n    if (no_bc()) return 0;   // the sides do not hold the same bytes\n"),
     ("    if (!om || om == m || !bcp_up_blocks(om, m)) return 0;\n",
      '    if (om && om != m && no_bc() && bcp_kind(t) < 0) nobc_miss("a compressed texture was made after its blocks were written through an uncompressed one", t, 0);\n    if (!om || om == m || !bcp_up_blocks(om, m)) return 0;\n'),
     ("    const tex_t *dt = c->dst; tex_t o;\n", "    const tex_t *dt = c->dst; tex_t o;\n    if (no_bc()) return 0;\n"),
     ("    gsb_store(c->dst, d, level, first, (unsigned)(c->dr.depth ? c->dr.depth : 1), &c->dr);\n",
      "    if (!nobc_store_copy(c, level, first)) gsb_store(c->dst, d, level, first, (unsigned)(c->dr.depth ? c->dr.depth : 1), &c->dr);\n"))
print("FC 27 design installed")
