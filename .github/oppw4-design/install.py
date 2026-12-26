#!/usr/bin/env python3
"""Pirate Warriors 4 look on the nxnative-nobc engine, after tools/naruto/prepare.py, the activation theme and files_skin.py.

  install.py <engine folder>
Own artwork (src/art.html): no logo, emblem or character of the series. The activation checks (key, signature, server calls) are not touched, only texts, colours, the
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
     ('kSecAttrService:@"Naruto-Storm4-A16/offline/v1"', 'kSecAttrService:@"OPPW4-NX/offline/v1"'),
     ("[UIColor colorWithRed:1 green:0.79 blue:0.13 alpha:1]", "[UIColor colorWithRed:1 green:0.541 blue:0.298 alpha:1]"),
     ("v.backgroundColor = [UIColor colorWithWhite:0.035 alpha:1];", "v.backgroundColor = [UIColor colorWithRed:0.024 green:0.075 blue:0.122 alpha:1];"),
     ("art.contentMode = UIViewContentModeScaleAspectFit;", "art.contentMode = UIViewContentModeScaleAspectFill; art.clipsToBounds = YES;"),
     ("[art.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor]", "[art.leadingAnchor constraintEqualToAnchor:v.leadingAnchor]"),
     ("[scroll.leadingAnchor constraintEqualToAnchor:safe.centerXAnchor constant:8]", "[scroll.leadingAnchor constraintEqualToAnchor:safe.centerXAnchor constant:18]"),
     ("field.backgroundColor = [UIColor colorWithWhite:0.13 alpha:1];", "field.backgroundColor = [UIColor colorWithRed:0.063 green:0.180 blue:0.263 alpha:1];"),
     ("ใช้รหัส 36 ตัวจากคำสั่งลัด Cloudflare", "ใส่รหัสเปิดใช้งาน 36 ตัว"),
     ('label(@"เปิดใช้งานเกม", 28);', 'label(@"เปิดใช้งาน Pirate Warriors 4", 28);'),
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
     ("k_idle = [UIColor colorWithRed:0.08 green:0.11 blue:0.17 alpha:0.63]; k_on = UIColor.systemOrangeColor; k_line = [UIColor colorWithRed:1 green:0.65 blue:0.24 alpha:0.83];",
      "k_idle = [UIColor colorWithRed:0.024 green:0.090 blue:0.145 alpha:0.58]; k_on = [UIColor colorWithRed:1 green:0.541 blue:0.298 alpha:0.95]; k_line = [UIColor colorWithRed:1 green:0.541 blue:0.298 alpha:0.85];"))
edit(src / "NarutoPadFiles.inc", ('@"Naruto-controls.json"', '@"OPPW4-controls.json"'), ("ไม่ตรงกับผังปุ่มของ Naruto", "ไม่ตรงกับผังปุ่มของเกมนี้"))

# ---- 3. Cover and launcher ----
(src / "PWCover.h").write_text("static const unsigned char k_pw_cover[] = {" + as_bytes("cover.jpg") + "};\n")
edit(src / "front_ios.m", ('#import "NarutoActivation.h"\n',
     '#import "NarutoActivation.h"\n#import "PWCover.h"\nconst void *pw_cover_bytes(int *length) { *length = (int)sizeof k_pw_cover; return k_pw_cover; }\n'))
b = src / "DmIOS-Bridging-Header.h"
b.write_text(b.read_text() + "const void *pw_cover_bytes(int *length);   // the launcher's cover, a JPEG (front_ios.m)\n")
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
      "        .background(PWBackdrop().ignoresSafeArea())\n        .tint(PWStyle.ember)\n        .preferredColorScheme(.dark)"),
     ("""        VStack(spacing: size > 72 ? 14 : 8) {
            GameIcon(art: appIcon().map { Image(uiImage: $0) }, side: size)
""", """        VStack(alignment: .leading, spacing: 6) {
"""),
     ("""            Text((info("CFBundleDisplayName") as? String) ?? "Game")
                .font(.system(.title, design: .rounded).weight(.bold)).multilineTextAlignment(.center).lineLimit(3)
            Text(([Self.publisher] + [""", """            Text(([info("CFBundleDisplayName") as? String, "บิลด์ """ + BUILD + """"] + ["""),   # the name small under Play
     ('Label("เริ่มเกม", systemImage: "play.fill").font(.system(.title3, design: .rounded).weight(.semibold)).frame(maxWidth: 220)', 'Label("เริ่มเกม", systemImage: "play.fill")'),
     ("        if #available(iOS 26.0, *) { button.buttonStyle(.glassProminent) } else { button.buttonStyle(.borderedProminent) }", "        button.buttonStyle(PWPlayStyle()).padding(.top, 6)"),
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
     ("UIColor(white: 0.11, alpha: 1)", "UIColor(red: 0.024, green: 0.075, blue: 0.122, alpha: 1)"),
     ("UIColor(white: 0.18, alpha: 1)", "UIColor(red: 0.059, green: 0.165, blue: 0.239, alpha: 1)"),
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
f[6] = "ขนาดภาพส่งออกจอ"
f[7] = "ยิ่งต่ำยิ่งเย็นและลื่นขึ้น ยิ่งสูงยิ่งคม อัตโนมัติใช้ 540p และลดเป็น 480p เมื่อเครื่องร้อนหรือเปิดโหมดประหยัดพลังงาน"
del lines[i]
at, _ = row("DM_FPS_TARGET"); lines.insert(at, "\t".join(f) + "\n")
def change(name, **kw):
    i, f = row(name)
    for k, v in kw.items(): f[{"default": 3, "label": 6, "note": 7}[k]] = v
    lines[i] = "\t".join(f) + "\n"
i, f = row("DM_FPS_TARGET")   # the provisional profile has no target, which hides the row; 30 is held by the presents alone (section 6), 60 leaves the game its own pace
f[2:5] = ["30=30 fps,60=60 fps", "30", "platform:ios"]
f[6:8] = ["เฟรมเรตของเกม", "30 เครื่องเย็นกว่าและนิ่งกว่าตอนศัตรูเยอะ ส่วน 60 ลื่นกว่าแต่ร้อนเร็วแล้วเฟรมจะตก"]
lines[i] = "\t".join(f) + "\n"
lines.insert(i + 1, "\t".join(["DM_PW_RES", "choice", "360=360p,405=405p,450=450p,510=510p (ค่าเดิมของเกม),600=600p,720=720p,900=900p (คมสุด)", "510", "platform:ios", "Game", "ความละเอียดในเกม",
                                "ขนาดที่เกมวาดฉากต่อสู้จริง ยิ่งต่ำการ์ดจอยิ่งเบาและเครื่องร้อนช้าลง ตัวหนังสือกับเมนูคมเท่าเดิม", "level=basic"]) + "\n")
lines.insert(i + 2, "\t".join(["DM_TEX_HALF", "choice", "auto=อัตโนมัติ,0=เต็ม,1=ครึ่งหนึ่ง,2=ต่ำ (ประหยัดแรมที่สุด)", "auto", "platform:ios", "Game", "ความละเอียดพื้นผิว",
                                "ลดแล้วใช้แรมน้อยลงแต่ภาพใกล้ๆ เบลอขึ้น อัตโนมัติใช้แบบต่ำเฉพาะเครื่องแรม 4 GB เช่น iPhone 13", "level=basic"]) + "\n")
change("DM_METAL_HUD", default="0")
change("DM_NVN_PREFETCH", default="0")   # the engine's own default on iOS: loading every shader early takes memory for good (#3561)
i, f = row("DM_FPS"); del lines[i]        # a second frame-rate row; the game's own rate is the one above
i, f = row("DM_FRAMEGEN"); f[7] = "แสดง 60 ภาพต่อวินาทีจากเกมที่วิ่ง 30 ดูลื่นขึ้นแต่ใช้การ์ดจอเพิ่ม และภาพที่ขยับเร็วอาจมีเงา"; lines[i] = "\t".join(f) + "\n"
table.write_text("".join(lines), encoding="utf-8")
env = engine / "docs/env_switches.tsv"   # the table of variables the settings list is checked against
env.write_text(env.read_text(encoding="utf-8").rstrip("\n") + "\nDM_TEX_HALF\tplayer\tPirate Warriors 4: `0` full, `1` half, `2` low, `auto` (low below 5 GB of memory): how many first levels of compressed textures are left out\n"
               "DM_PW_RES\tplayer\tPirate Warriors 4: the height the scene is drawn at in the handheld mode, 360 to 900 (510 = the game's own)\n", encoding="utf-8")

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

# ---- 6. 30 fps held by the presents alone, whatever interval the game sets (the way the engine runs Red Dead Redemption); at 60 the game's own interval stays ----
hle = engine / "dm/gfx/nvn/hle_nvn.c"
edit(hle,
     ("static int g_present_cap = -1;\n", "static int g_present_cap = -1;\nstatic int hold_30(void) { static int v = -1; if (v < 0) { const char *e = getenv(\"DM_FPS_TARGET\"); v = e && atoi(e) == 30; } return v; }\n"),
     ('return m ? !strcmp(m, "display") : DM_GAME_PRESENT_DISPLAY;\n', 'return m ? !strcmp(m, "display") : DM_GAME_PRESENT_DISPLAY || hold_30();\n'),
     ('g_display_mode = m ? !strcmp(m, "display") : DM_GAME_PRESENT_DISPLAY;\n', 'g_display_mode = m ? !strcmp(m, "display") : DM_GAME_PRESENT_DISPLAY || hold_30();\n'))

# ---- 7. Smaller textures (half.inc) ----
mtl = engine / "dm/gfx/nvn/nvn_mtl.m"
text = mtl.read_text(encoding="utf-8")
a = text.index("static id<MTLTexture> pkg_upload_("); z = text.index("// ---------- Placement sparse textures ----------", a)
f = text[a:z]
def sub(old, new, n):
    global f
    if f.count(old) != n: raise SystemExit(f"pkg_upload_: expected {n}, found {f.count(old)}: {old!r}")
    f = f.replace(old, new)
# The first fill of a smaller texture (tex_init_fill hands it in as reuse, with no stamp): host level l is the storage's level l + hs
sub("    d.usage |= keep & (MTLTextureUsageRenderTarget | MTLTextureUsagePixelFormatView);\n", """    d.usage |= keep & (MTLTextureUsageRenderTarget | MTLTextureUsagePixelFormatView);
    unsigned hs = stamp ? 0 : half_shift(t, reuse);
    if (hs) { d.width = MAX(d.width >> hs, 1ul); d.height = MAX(d.height >> hs, 1ul); d.mipmapLevelCount = d.mipmapLevelCount > hs ? d.mipmapLevelCount - hs : 1; }
""", 1)
sub("tex_lsize(t, l, &w, &h, &z);", "tex_lsize(t, l + hs, &w, &h, &z);", 3)
sub("uint32_t w = MAX(t->d.width >> l, 1u), h = MAX(t->d.height >> l, 1u);", "uint32_t w = MAX(t->d.width >> (l + hs), 1u), h = MAX(t->d.height >> (l + hs), 1u);", 2)
sub("mo, sparse, &t->d, l, y, stg, stg_off + off, pitch)", "mo, sparse, &t->d, l + hs, y, stg, stg_off + off, pitch)", 1)
sub("nvn_deswizzle(&t->d, l, y, src,", "nvn_deswizzle(&t->d, l + hs, y, src,", 3)
mtl.write_text(text[:a] + (here / "half.inc").read_text(encoding="utf-8") + f + text[z:], encoding="utf-8")
edit(mtl,
     # views: level l0 of the game's texture
     ("    if (![have isKindOfClass:[NvPkg class]]) return 0;\n    NvPkg *pk = have; return pk->view && pk->view == base ? (unsigned)pk->vbase : 0;\n",
      "    if (![have isKindOfClass:[NvPkg class]]) return half_shift(t, base);\n    NvPkg *pk = have; return pk->view && pk->view == base ? (unsigned)pk->vbase : 0;\n"),
     ("return mt && tex_level_shift(t, mt) ? mt.parentTexture : mt; }", "return mt && !half_shift(t, mt) && tex_level_shift(t, mt) ? mt.parentTexture : mt; }"),
     ("        if (base.mipmapLevelCount < levels) return;\n", "        if (base.mipmapLevelCount + half_shift(t, base) < levels) return;\n"),
     ("                                                       levels:NSMakeRange(0, levels) slices:NSMakeRange(0, 1) swizzle:parent.swizzle];",
      "                                                       levels:NSMakeRange(0, levels > half_shift(t, parent) ? levels - half_shift(t, parent) : 1) slices:NSMakeRange(0, 1) swizzle:parent.swizzle];"),
     # made smaller
     ("        MTLTextureDescriptor *d = tex_desc(t, 0);\n        if (!d) return NULL;\n", """        MTLTextureDescriptor *d = tex_desc(t, 0);
        if (!d) return NULL;
        unsigned hw = half_want(t);
        if (hw && d.mipmapLevelCount > hw) { d.width = MAX(d.width >> hw, 1ul); d.height = MAX(d.height >> hw, 1ul); d.mipmapLevelCount -= hw; } else hw = 0;
"""),
     ("        tu = (t->d.flags & NVN_TEXTURE_FLAGS_COMPRESSIBLE) && rh_fits(t, d.usage);", "        tu = !hw && (t->d.flags & NVN_TEXTURE_FLAGS_COMPRESSIBLE) && rh_fits(t, d.usage);"),
     ("        mt = pair_texture(t, d);   // (neither filled: their storage is shared)\n        if (!mt) mt = image_texture(t, d);\n", "        mt = hw ? nil : pair_texture(t, d);   // (neither filled: their storage is shared)\n        if (!mt && !hw) mt = image_texture(t, d);\n"),
     ("        if (!mt) { mt = rh_texture(t, d); if (!mt) mt = [g_dev newTextureWithDescriptor:d];\n", "        if (!mt) { mt = hw ? nil : rh_texture(t, d); if (!mt) mt = [g_dev newTextureWithDescriptor:d]; if (mt && nvn_fmt_bc(t->d.format)) half_note(t, hw, mt);\n"),
     # copies
     ('    if (!tex_level_ok(t, level, "buffer-to-texture copy")) return;\n', '    unsigned hs = half_shift(c->tex, t), nvl = level;   // half.inc: nvl is the game\'s level, level the host texture\'s\n    if (level >= hs) level -= hs;\n    if (nvl >= hs && !tex_level_ok(t, level, "buffer-to-texture copy")) return;\n'),
     ("    g_cut_copy = 1;\n    if (is3d && passdump())", "    if (nvl < hs) { finish_b2t(c, t, nvl, layer0, is3d, nz, paired ? &pair : NULL, sb.gpuAddress + mo, row, img); return; }   // a level the host texture leaves out\n    g_cut_copy = 1;\n    if (is3d && passdump())"),
     ('    if (!tex_level_ok(t, level, "texture-to-buffer copy")) return;\n', '    { unsigned hs = half_shift(c->tex, t); if (level < hs) { half_miss("texture-to-buffer copy", c->tex, level); return; } level -= hs; }\n    if (!tex_level_ok(t, level, "texture-to-buffer copy")) return;\n'),
     ('    if (!s) return nil;\n    if (!tex_level_ok(s, sl, "texture copy source")) return nil;\n', '    if (!s) return nil;\n    { unsigned hs = half_shift(c->src, s); if (sl < hs) { half_miss("texture copy source", c->src, sl); return nil; } sl -= hs; }\n    if (!tex_level_ok(s, sl, "texture copy source")) return nil;\n'),
     ('    if (!d || !tex_level_ok(d, dl, "texture copy destination")) return nil;\n', '    if (!d) return nil;\n    { unsigned hd = half_shift(c->dst, d); if (dl < hd) { half_miss("texture copy destination", c->dst, dl); return nil; } dl -= hd; }\n    if (!tex_level_ok(d, dl, "texture copy destination")) return nil;\n'),
     ('    if (!mt || !tex_level_ok(mt, level, "CPU readback") || !fam_is_valid(mt))', '    if (!mt || half_shift(t, mt) || !tex_level_ok(mt, level, "CPU readback") || !fam_is_valid(mt))'))
edit(mtl, ("        finish_b2t(c, t, level, layer0,", "        finish_b2t(c, t, nvl, layer0,"), times=2)
edit(mtl, ("\n    finish_b2t(c, t, level, layer0,", "\n    finish_b2t(c, t, nvl, layer0,"))

# ---- 8. The height the scene is drawn at. In handheld mode the game draws into a part of its 1600x900 pictures: 17/30 of them (907x510), and 2/3 in a few scenes (left as they are,
# that number is shared with other code). Two numbers of update 1.8.7's main say so, next to its code and used by nothing else: the scale, and 1.2 times it for the same picture seen from
# the 1920x1080 screen. They are changed when the game starts, only where the numbers are the expected ones.
edit(engine / "dm/host/loader.c",
     ("void dm_fps_state_apply(void) {\n", """#include <mach/mach.h>
static void pw_resolution(void) {
    const char *e = getenv("DM_PW_RES"); int h = e ? atoi(e) : 0; if (!h || h == 510) return;
    if (h < 360 || h > 900) { LOG("[RED] DM_PW_RES=%s: 360 to 900; keeping the game's size", e); return; }
    for (int i = 0; i < g_nmod; i++) {
        module_t *m = &g_mod[i]; if (strcmp(m->name, "main") || m->size < 0x15ef03c) continue;
        uint32_t a, b; memcpy(&a, m->base + 0x15eebc4, 4); memcpy(&b, m->base + 0x15ef038, 4);
        if (a != 0x3f111111 || b != 0x3f2e147b) { LOG("[RED] DM_PW_RES: another version of the game (%#x %#x); keeping its size", a, b); return; }
        float s = h == 900 ? 1.0f : (h + 0.01f) / 900.0f, t = s * 1.2f > 1.0f ? 1.0f : s * 1.2f;
        kern_return_t k = vm_write(mach_task_self(), (vm_address_t)(m->base + 0x15eebc4), (vm_offset_t)&s, 4);
        if (k == KERN_SUCCESS) k = vm_write(mach_task_self(), (vm_address_t)(m->base + 0x15ef038), (vm_offset_t)&t, 4);
        if (k == KERN_SUCCESS) LOG("main: the scene is drawn %d lines high (DM_PW_RES; the game's own is 510)", h);
        else LOG("[RED] DM_PW_RES=%d: the size could not be changed (%d)", h, (int)k);
    }
}
void dm_fps_state_apply(void) {
    pw_resolution();
"""))

print("Pirate Warriors 4 design installed")
