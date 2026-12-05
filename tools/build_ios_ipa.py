#!/usr/bin/env python3
"""Build an unsigned DmShell IPA, or check the real iOS core using synthetic data.

The shell CI path never reads or packages a game. The local-game path requires
an existing user-owned build seed and its matching RomFS image and keeps all
outputs on the Mac. Password-protected Actions game builds use build_private_game_ipa.py.
The current renderer and ShellUI still require iOS 26.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / 'engine'
SHELL = ROOT / 'frontend-ios/Shell'
PROFILES = {
    'A16_Optimized': '-mcpu=apple-a16',
    # DmShellGame contains assembly using LSE atomics. Keep this ISA requirement
    # without requiring a particular Apple CPU (especially not A18).
    'Universal_ARM64': '-march=armv8.1-a+lse',
}


def run(*args, env=None, cwd=None, capture=False, log=None):
    return subprocess.run([str(arg) for arg in args], env=env, cwd=cwd,
                          check=True, text=True, stdout=subprocess.PIPE if capture else log,
                          stderr=subprocess.STDOUT if log is not None else None).stdout


def core_flags(profile):
    # Do not force fast-math on engine numeric code, unlike the existing small
    # shell build. In particular NaN/Inf/rounding behavior needs game testing.
    return f'{PROFILES[profile]} -O3 -DNDEBUG'


def shell_flags(profile):
    return '-O3 -ffast-math -DNDEBUG' + (' -mcpu=apple-a16' if profile == 'A16_Optimized' else '')


def profile_environment(profile, config):
    """Scope the high-priority Xcode settings to the device SDK and subprocess."""
    config.write_text(
        f'DM_IOS_CORE_FLAGS[sdk=iphoneos*] = {core_flags(profile)}\n'
        'GCC_OPTIMIZATION_LEVEL[sdk=iphoneos*] = 3\n'
        'SWIFT_OPTIMIZATION_LEVEL[sdk=iphoneos*] = -O\n'
        # DmShellGame's file-local inline-assembly labels collide under LTO;
        # hle_bigstack.c also relies on its entry and return path staying together.
        'LLVM_LTO[sdk=iphoneos*] = NO\n', encoding='utf-8')
    return dict(os.environ, XCODE_XCCONFIG_FILE=str(config),
                NX2APPLE_EXPECT_CORE_FLAGS=core_flags(profile))


def require_tools():
    if sys.platform != 'darwin' or os.uname().machine != 'arm64':
        raise ValueError('An Apple silicon Mac with the project Xcode 27.2 toolchain is required.')
    for name in ('xcodebuild', 'xcodegen', 'xcrun'):
        if not shutil.which(name):
            raise ValueError(f'Missing tool: {name}')
    run('xcrun', '--sdk', 'iphoneos', '--show-sdk-path')
    if not (ENGINE / 'dm/ios/project-framework.yml').is_file():
        raise ValueError('Sync the engine first with python3 tools/engine.py sync')


def preparing_stray():
    return os.environ.get('GITHUB_REF') == 'refs/heads/experiment/stray-100-a16'


def prepare_stray_camera():
    if preparing_stray():
        run(sys.executable, ROOT / 'tools/stray/prepare_camera.py', ENGINE)


def check_core(profile):
    require_tools()
    prepare_stray_camera()
    with tempfile.TemporaryDirectory(prefix='nx2apple-core-check-') as tmp:
        if preparing_stray():
            test = Path(tmp) / 'test_relative_camera'
            run('cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                ROOT / 'tools/stray/test_relative_camera.c', '-o', test)
            run(test)
        env = profile_environment(profile, Path(tmp) / 'core.xcconfig')
        run(sys.executable, ENGINE / 'dm/ios/tests/test_framework_link.py',
            'FrameworkLinkTests.test_the_shell_framework_carries_its_own_host_and_the_module_sections',
            env=env)


def manifest_for(framework):
    manifest = json.loads((framework / 'game.manifest.json').read_text(encoding='utf-8'))
    title = manifest.get('title_id', '')
    name = manifest.get('framework_executable', '')
    if not re.fullmatch(r'[0-9A-Fa-f]{16}', title):
        raise ValueError('Invalid game manifest title ID')
    if (manifest.get('loader') != 'FH' or manifest.get('framework') != framework.name
            or name != framework.stem or not (framework / name).is_file()):
        raise ValueError('Expected a self-contained DmShellGame framework with its own host')
    with (framework / 'Info.plist').open('rb') as fp:
        info = plistlib.load(fp)
    if info.get('CFBundleExecutable') != name:
        raise ValueError('Framework executable does not match Info.plist')
    if manifest.get('min_os') != '26.0' or info.get('MinimumOSVersion') != '26.0':
        raise ValueError('Framework deployment target differs from the current iOS 26 shell')
    return manifest


class StandaloneIdentityError(ValueError):
    """A safe diagnostic that does not include private game metadata."""


def standalone_identity(framework):
    """Reuse the exact control metadata extracted by the engine into the built framework."""
    manifest = manifest_for(framework)
    title = manifest['title_id'].upper()
    name = manifest.get('name')
    # Xcode expands build settings in Info.plist. Keep names as data, not
    # build-setting expressions, and preserve Unicode and punctuation.
    if (not isinstance(name, str) or not name.strip() or len(name) > 512
            or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in name)
            or '$(' in name or '${' in name):
        raise StandaloneIdentityError('Missing or invalid game name in the extracted framework manifest.')
    icon = next((framework / file for file in ('icon.png', 'icon.jpg')
                 if (framework / file).is_file() and not (framework / file).is_symlink()), None)
    if icon is None:
        raise StandaloneIdentityError('No game icon was extracted from the game control data or seed.')
    return {
        'CFBundleDisplayName': name,
        'CFBundleName': name,
        'CFBundleIdentifier': f'com.nx2apple.game.{title.lower()}',
        'DMStandaloneTitleID': title,
    }, icon


def configure_stray_controls(app, framework_name, *, reuse_framework=False):
    info_path = app / 'Info.plist'
    info = plistlib.loads(info_path.read_bytes())
    languages = info.setdefault('CFBundleLocalizations', [])
    if 'th' not in languages:
        languages.append('th')
    info_path.write_bytes(plistlib.dumps(info))
    for target in ('ShellUI', 'ShellHost'):
        bundle = app / f'ShellUI_{target}.bundle'
        english = plistlib.loads((bundle / 'en.lproj/Localizable.strings').read_bytes())
        table = json.loads((ROOT / f'tools/stray/th/{target}.json').read_text())
        if not english.keys() <= table.keys():
            raise StandaloneIdentityError('The Thai table is missing launcher strings.')
        folder = bundle / 'th.lproj'
        folder.mkdir(exist_ok=True)
        (folder / 'Localizable.strings').write_bytes(plistlib.dumps(table, fmt=plistlib.FMT_BINARY))
    path = app / 'Frameworks' / framework_name / 'dm/launcher.json'
    launcher = json.loads(path.read_text())
    if launcher.get('game', '').upper() != '010075101EF84000':
        raise StandaloneIdentityError('Unexpected launcher while packaging Stray.')
    rows = {row['env']: row for row in launcher['settings']}
    defaults = {'DM_CAMERA_AREA': '2', 'DM_TOUCH_OPACITY': '0.75'}
    # The older verified framework predates relative-camera support.
    if not reuse_framework or 'DM_CAMERA_MODE' in rows:
        defaults['DM_CAMERA_MODE'] = 'relative'
    if reuse_framework:
        defaults['DM_OUTPUT_SCALE'] = '540'
        defaults['DM_TOUCH_THEME'] = 'sandstone'
    for key, value in defaults.items():
        if value not in dict(rows[key]['options']):
            raise StandaloneIdentityError('The compiled launcher lacks the requested touch option.')
        rows[key]['default'] = value
    path.write_text(json.dumps(launcher, ensure_ascii=False, indent=1) + '\n')


def check_standalone_archive(app, info, metadata, gen):
    """Refuse an IPA with the stock shell identity or any missing/replaced game icons."""
    if any(info.get(key) != value for key, value in metadata.items()):
        raise StandaloneIdentityError('The archived app does not have the requested game identity.')
    # The generated static icon resources are used even when actool/Simulator
    # is unavailable. Verify the primary declarations and the actual PNGs.
    expected = plistlib.loads((gen / 'Info.plist').read_bytes())
    for key in ('CFBundleIcons', 'CFBundleIcons~ipad'):
        primary = info.get(key, {}).get('CFBundlePrimaryIcon', {})
        expected_files = expected.get(key, {}).get('CFBundlePrimaryIcon', {}).get('CFBundleIconFiles')
        if (not expected_files or primary.get('CFBundleIconFiles') != expected_files
                or primary.get('CFBundleIconName')):
            raise StandaloneIdentityError('The archived app does not declare the game icons.')
    icons = list((gen / 'LegacyIcons').glob('AppIcon*.png'))
    if (not icons or (app / 'Assets.car').exists()
            or {path.name for path in app.glob('AppIcon*.png')} != {path.name for path in icons}):
        raise StandaloneIdentityError('The archived app does not contain the generated game icon resources.')
    # Xcode's copypng may strip text chunks or rewrite lossless PNG encoding
    # even with COMPRESS_PNG_FILES=NO. Compare the actual opaque pixels, not
    # the container bytes, while still rejecting substitutions and bad files.
    from PIL import Image
    for path in icons:
        try:
            with Image.open(path, formats=('PNG',)) as source, Image.open(app / path.name, formats=('PNG',)) as actual:
                if (source.size != actual.size
                        or source.mode != 'RGB'
                        or actual.mode not in ('RGB', 'RGBA')
                        or getattr(actual, 'n_frames', 1) != 1
                        or source.convert('RGBA').tobytes() != actual.convert('RGBA').tobytes()):
                    raise ValueError('icon pixels or format differ')
        except (OSError, ValueError) as exc:
            raise StandaloneIdentityError(f'The archived app does not contain the generated game icon resources: {path.name}.') from exc


def validate_resolved_flags(settings, profile):
    expected = core_flags(profile).split()
    for name in ('OTHER_CFLAGS', 'OTHER_CPLUSPLUSFLAGS'):
        flags = settings.get(name, '')
        if not all(flag in flags.split() for flag in expected):
            raise ValueError(f'{name} does not contain the selected core profile')
        if '-mcpu=apple-a18' in flags or 'objc_namespace.h' not in flags:
            raise ValueError(f'{name} contains the wrong CPU or omits the namespace include')
    for name in ('OTHER_CFLAGS', 'OTHER_CPLUSPLUSFLAGS', 'OTHER_LDFLAGS'):
        if any(flag == '-flto' or flag.startswith('-flto=') for flag in settings.get(name, '').split()):
            raise ValueError(f'{name} enables unsafe core LTO')
    expected_settings = {'GCC_OPTIMIZATION_LEVEL': '3', 'SWIFT_OPTIMIZATION_LEVEL': '-O', 'LLVM_LTO': 'NO'}
    for name, value in expected_settings.items():
        if str(settings.get(name)) != value:
            raise ValueError(f'Unexpected Xcode core setting: {name}')


def compile_game_framework(profile, root, *inputs, log=None):
    """Build the game framework and seed using the same core profile for both input routes."""
    prepare_stray_camera()
    env = profile_environment(profile, root / 'core.xcconfig')
    framework_dir = root / 'frameworks'
    run(sys.executable, ENGINE / 'scripts/build_ipa_from_nsp.py',
        *inputs, '--platform', 'ios', '--romfs', 'separate',
        '--shell-framework', framework_dir, '--work-dir', root / 'work',
        '--seed-cache-dir', root / 'seed-cache', env=env, log=log)
    frameworks = list(framework_dir.glob('*.framework'))
    if len(frameworks) != 1:
        raise ValueError('Expected exactly one per-game framework')
    framework = frameworks[0]
    manifest = manifest_for(framework)
    settings = json.loads(run('xcodebuild', '-project', ENGINE / 'dm/ios/DmIOS.xcodeproj',
                             '-target', 'DmShellGame', '-configuration', 'Release', '-sdk', 'iphoneos',
                             '-showBuildSettings', '-json', env=env, capture=True))
    resolved = next(entry['buildSettings'] for entry in settings if entry['target'] == 'DmShellGame')
    validate_resolved_flags(resolved, profile)
    return framework, manifest


def build_game(profile, root, seed, image):
    framework, manifest = compile_game_framework(
        profile, root, '--from-seed', seed, '--romfs-from', image)
    prepare_device_data(root, framework.parent, manifest, image)
    return framework


def load_romfs_image():
    spec = importlib.util.spec_from_file_location('nx2apple_romfs_image', ENGINE / 'dm/tools/romfs_image.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepare_device_data(root, framework_dir, manifest, image, *, consume_image=False):
    """Add the shader trailer, preserving the original unless it is a disposable build output."""
    romfs_image = load_romfs_image()

    title = manifest['title_id'].upper()
    if not manifest.get('romfs_identity') or not romfs_image.same_identity(
            romfs_image.identity(str(image)), manifest['romfs_identity']):
        raise ValueError('RomFS image does not match the built framework')
    meta_file = framework_dir / '.msl-cache' / f'{title}.json'
    meta = json.loads(meta_file.read_text(encoding='utf-8'))
    if meta.get('multi_program'):
        raise ValueError('Multi-program game data is not supported by this local packager; use the launcher')
    lib = Path(meta['lib_path'])
    if not lib.exists():
        raise ValueError('The build did not produce a shader library')
    target = root / 'DeviceData' / 'games' / title / 'romfs.img'
    target.parent.mkdir(parents=True)
    if consume_image:
        # CI owns this extracted image, on the same temporary volume. Avoid a second large copy.
        Path(image).rename(target)
    else:
        # A hard link would make the shader-trailer update modify the user's image.
        shutil.copy2(image, target)
    edit = romfs_image.replace_msl if romfs_image.inspect_msl(target)['has_trailer'] else romfs_image.append_msl
    edit(target, lib, gfx_api=meta['gfx_api'], chain=meta.get('chain') or None)
    checked = romfs_image.inspect_msl(target)
    if not checked['has_trailer'] or checked['gfx_api'] != meta['gfx_api']:
        raise ValueError('The device image is missing its shader trailer')
    return target


def archive_shell(profile, root, framework=None, *, standalone=False, log=None, reuse_framework=False):
    def command(*args, **kwargs):
        if log is not None:
            kwargs['log'] = log
        return run(*args, **kwargs)

    project = root / 'shell'
    env = dict(os.environ, SHELL_DIR=str(project), DM_SHELL_ALLOW_EMPTY='0' if framework else '1',
               DM_SHELL_FRAMEWORKS=str(framework) if framework else '', FONT_PY=sys.executable)
    # Never inherit a game icon from an unrelated caller/build.
    env.pop('DM_SHELL_ICON', None)
    metadata = None
    if standalone:
        if framework is None:
            raise StandaloneIdentityError('A standalone IPA requires one game framework.')
        metadata, icon = standalone_identity(framework)
        env.update(DM_SHELL_ICON=str(icon), DM_BUNDLE_ID=metadata['CFBundleIdentifier'],
                   DM_SHELL_NAME='NX2Apple')
    # The core override applies only to the framework subprocess, not the shell.
    env.pop('XCODE_XCCONFIG_FILE', None)
    command('bash', SHELL / 'build_shell.sh', '--prepare-xcode', env=env)
    if metadata:
        # XcodeGen's YAML template uses a fixed placeholder. Write the real
        # Unicode game title as a plist value rather than interpolating YAML.
        info_path = project / 'Gen/Info.plist'
        info = plistlib.loads(info_path.read_bytes())
        info.update(metadata)
        info_path.write_bytes(plistlib.dumps(info))
        command('plutil', '-lint', info_path)
    entitlements = project / 'Gen/DmShell.entitlements'
    shutil.copyfile(SHELL / 'Runtime.entitlements', entitlements)
    command('plutil', '-lint', entitlements)
    if standalone and plistlib.loads(entitlements.read_bytes()).get('com.apple.developer.kernel.increased-memory-limit') is not True:
        raise ValueError('Standalone signing entitlements must request Increased Memory Limit.')
    archive = root / 'DmShell.xcarchive'
    flags = shell_flags(profile)
    command('xcodebuild', '-project', project / 'DmShell.xcodeproj', '-scheme', 'DmShell',
        '-configuration', 'Release', '-sdk', 'iphoneos', '-destination', 'generic/platform=iOS',
        '-archivePath', archive, '-derivedDataPath', root / 'derived-data', 'ARCHS=arm64', 'ONLY_ACTIVE_ARCH=NO', 'SKIP_INSTALL=NO',
        'GCC_OPTIMIZATION_LEVEL=3', 'SWIFT_OPTIMIZATION_LEVEL=-O', 'LLVM_LTO=YES',
        f'OTHER_CFLAGS={flags}', f'OTHER_CPLUSPLUSFLAGS={flags}',
        'CODE_SIGNING_ALLOWED=NO', 'CODE_SIGNING_REQUIRED=NO', 'CODE_SIGN_IDENTITY=', 'archive', env=env)
    app = archive / 'Products/Applications/DmShell.app'
    if not (app / 'DmShell').is_file():
        raise ValueError('Archive does not contain DmShell.app')
    if framework:
        manifest_for(app / 'Frameworks' / framework.name)
    with (app / 'Info.plist').open('rb') as fp:
        info = plistlib.load(fp)
    minimum = info['MinimumOSVersion']
    print(f'Actual shell minimum iOS: {minimum}')
    # Do not claim that the generated binary supports old OSes.
    if minimum != '26.0':
        raise ValueError(f'Shell deployment target changed to {minimum}; review engine/OS compatibility before packaging')
    payload = root / 'staging/Payload'
    payload.mkdir(parents=True)
    staged = payload / 'DmShell.app'
    command('ditto', app, staged)
    if metadata:
        # Xcode can rewrite loose PNGs into its device-specific representation.
        # The payload is deliberately unsigned; stage the original generated
        # opaque PNGs before final validation and any later authorized signing.
        gen = project / 'Gen'
        icons = list((gen / 'LegacyIcons').glob('AppIcon*.png'))
        if (not icons or (staged / 'Assets.car').exists()
                or {path.name for path in staged.glob('AppIcon*.png')} != {path.name for path in icons}
                or any(not (staged / path.name).is_file() or (staged / path.name).is_symlink() for path in icons)):
            raise StandaloneIdentityError('The archived app does not contain the generated game icon resources.')
        for path in icons:
            shutil.copyfile(path, staged / path.name)
        if preparing_stray() and metadata['DMStandaloneTitleID'] == '010075101EF84000':
            configure_stray_controls(staged, framework.name, reuse_framework=reuse_framework)
        check_standalone_archive(staged, plistlib.loads((staged / 'Info.plist').read_bytes()), metadata, gen)
    artifacts = root / 'artifacts'
    artifacts.mkdir()
    kind = 'standalone-slim' if standalone else 'local-game' if framework else 'shell-only'
    ipa = artifacts / f'NX2Apple-{profile}-{kind}-unsigned.ipa'
    command('zip', '-qry', ipa, 'Payload', cwd=payload.parent)
    command('unzip', '-tq', ipa)
    shutil.copyfile(entitlements, artifacts / 'Runtime.entitlements')
    return ipa


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('check-core', 'shell', 'local-game'))
    parser.add_argument('--profile', required=True, choices=PROFILES)
    parser.add_argument('--output', type=Path, help='new output directory, outside the checkout for local games')
    parser.add_argument('--seed', type=Path, help='local, existing build seed folder (local-game only)')
    parser.add_argument('--romfs-image', type=Path, help='local matching image (local-game only)')
    args = parser.parse_args()
    try:
        if args.mode == 'check-core':
            if args.output or args.seed or args.romfs_image:
                raise ValueError('check-core does not take a game or output path')
            check_core(args.profile)
            return 0
        if args.output is None:
            raise ValueError('--output is required')
        output = args.output.expanduser().resolve()
        if args.mode == 'local-game':
            if not args.seed or not args.romfs_image:
                raise ValueError('local-game requires --seed and --romfs-image')
            seed, image = args.seed.expanduser().resolve(), args.romfs_image.expanduser().resolve()
            if not seed.is_dir() or not image.is_file():
                raise ValueError('The supplied seed and image must already exist')
            if any(p.is_relative_to(ROOT) for p in (seed, image, output)):
                raise ValueError('Keep game inputs and outputs outside the repository')
            if output.is_relative_to(seed):
                raise ValueError('The output must not be inside the original build seed')
            if os.environ.get('GITHUB_ACTIONS') == 'true':
                raise ValueError('Local game packaging is not enabled in GitHub Actions')
            os.umask(0o077)
        elif args.seed or args.romfs_image:
            raise ValueError('shell does not accept game inputs')
        require_tools()
        output.mkdir(parents=True)  # Refuse to reuse a previous build or overwrite outputs.
        framework = build_game(args.profile, output, seed, image) if args.mode == 'local-game' else None
        print(f'Unsigned IPA: {archive_shell(args.profile, output, framework)}')
        return 0
    except (OSError, ValueError, KeyError, StopIteration, subprocess.CalledProcessError) as exc:
        print(f'IPA build failed: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
