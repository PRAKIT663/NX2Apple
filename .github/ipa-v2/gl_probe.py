"""Collect Storm 4 GL sources on a headless virtual Mac before the iOS NVN build."""
from builder import once


def apply(engine):
    packer = engine / 'scripts/build_ipa_from_nsp.py'
    code = packer.read_text()
    anchor = "    PROG.set(step='booting the game', done=0, total=len(want) if want else None, unit='shaders')\n    say(f'booting the game in the Mac host to capture the {C"
    code = once(code, anchor, """    if api == 'gl' and env.get('V2_PROBE') == 'source':
        # Use the existing source collector. Compile every stage offline below.
        # Some games check compile success before submitting the next shader.
        henv['DM_TEST_NO_METAL4'] = '1'
        # NVN isn't rendered by this probe. No shader_map.tsv exists until
        # split_shaders, and the normal prefetcher would abort reading it.
        henv['DM_NVN_PREFETCH'] = '0'
        henv.pop('DM_NVN_RUNTIME_COMPILER', None)
        henv['DM_PSO_PREPARE'] = '0'
        profile = repo / 'dm/games/01003F800CF5C000/gl_capture.tsv'
        want = {line.strip() for line in profile.read_text().splitlines() if line.strip() and not line.startswith('#')}
        if len(want) != 387:
            raise BuildError('Changed Storm 4 GLSL manifest')
""" + anchor)
    anchor = "        pkey = split_shaders(py, repo, [rfs.source(dirs[v])"
    code = once(code, anchor, """        if naruto_ui and nvn_gl:
            source = os.environ.get('UI_SOURCE', 'mac')
            if source == 'device':
                cap = Path(os.environ['RUNNER_TEMP']) / 'validated-gl'
                if len(capture_done(cap, 'gl')) != 387:
                    raise BuildError('Device capture incomplete')
            else:
                try:
                    cap = capture_shaders(repo, game, patched, work, dict(env, V2_PROBE='source'), logs, g, 'gl', aoc=aoc)
                except BuildError as exc:
                    if source != 'mac_or_collector' or 'captured only' not in str(exc):
                        raise
                    say(str(exc))
                    say('Switching to iPhone shader collector only')
                    (Path(os.environ['RUNNER_TEMP']) / 'collector.flag').touch()
                    env = dict(env, V2_COLLECTOR='1')
                    nvn_gl = False
            if nvn_gl:
                say('V2 collected the full 387-stage UI manifest')
""" + anchor)
    code = once(code, '        if nvn_gl and not mac:\n', '        if nvn_gl and not mac and not naruto_ui:\n')
    code = once(code, "            cap = capture_shaders(repo, game, patched, work, env, logs, g, 'gl', msl=mac_out, aoc=aoc)",
                """            if not naruto_ui:
                cap = capture_shaders(repo, game, patched, work, env, logs, g, 'gl', msl=mac_out, aoc=aoc)""")
    anchor = "    rc = boot_mac(host, patched, henv, rd, log, CAPTURE_SECS, done, group=(api == 'gl'))"
    code = once(code, anchor, """    timeout = 600 if api == 'gl' and env.get('V2_PROBE') == 'source' else CAPTURE_SECS
    rc = boot_mac(host, patched, henv, rd, log, timeout, done, group=(api == 'gl'))""")
    compile(code, str(packer), 'exec')
    packer.write_text(code)

    script = engine / 'dm/ios/tools/build_ipa.sh'
    test = 'if [ "$GFXAPI" = nvn ] && { [ -s "$GD/gl_capture.tsv" ]'
    shell = script.read_text()
    if shell.count(test) != 3:
        raise ValueError('Supplemental library packaging changed')
    script.write_text(shell.replace(test, 'if [ "${V2_COLLECTOR:-0}" != 1 ] && ' + test[3:]))

    # Only the dedicated headless Mac source collection process gets V2_PROBE.
    # No Metal 4 allocator or command queue is available on virtual Macs.
    # Keep logical queue completion, GL waits and presentation receipts active.
    queue = engine / 'dm/gfx/nvn/nvn_queue.inc'
    anchor = '        if(n->kind==NQ_COMMANDS || n->kind==NQ_PRESENT || wait_gl) {'
    queue.write_text(once(queue.read_text(), anchor, '''#if TARGET_OS_OSX
        if (getenv("V2_PROBE") && getenv("DM_GL_CAPTURE")) {
            if (wait_gl) dm_gl_wait_serial(n->wait_fence, UINT64_MAX);
            if (n->kind == NQ_PRESENT) {
                mtl_tex_unpin(n->texture.serial);
                void dm_vi_frame_ticket(uint64_t,uint64_t);
                dm_vi_frame_ticket(j->frame+1,0);
            }
        } else
#endif
''' + anchor))
    metal = engine / 'dm/gfx/nvn/nvn_mtl.m'
    anchor = '    g_dev = MTLCreateSystemDefaultDevice();'
    mask = '    if (!p->nstage) return 0;\n    shmap_read_once();'
    text = once(metal.read_text(), mask, """    if (!p->nstage) return 0;
#if TARGET_OS_OSX
    if (getenv("V2_PROBE") && getenv("DM_GL_CAPTURE")) return PROG_ST_UNKNOWN;
#endif
    shmap_read_once();""")
    metal.write_text(once(text, anchor, '''#if TARGET_OS_OSX
    if (getenv("V2_PROBE") && getenv("DM_GL_CAPTURE"))
        atomic_store_explicit(&g_classic_ok, 1, memory_order_relaxed);
#endif
''' + anchor))
