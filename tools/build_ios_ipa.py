#!/usr/bin/env python3
"""Build an unsigned DmShell IPA, or check the real iOS core using synthetic data.

The local-game CLI keeps user-owned seeds and images on the Mac. The guarded
private workflow in build_private_ipa.py also reuses the framework and shell
helpers to publish separate artifacts. The renderer and ShellUI require iOS 26.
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
DEVICE_ICON_FILES = ('AppIcon60x60@2x.png', 'AppIcon60x60@3x.png', 'AppIcon76x76@2x.png', 'AppIcon83.5x83.5@2x.png')
PROFILES = {
    'A16_Optimized': '-mcpu=apple-a16',
    # DmShellGame contains assembly using LSE atomics. Keep this ISA requirement
    # without requiring a particular Apple CPU (especially not A18).
    'Universal_ARM64': '-march=armv8.1-a+lse',
}


def run(*args, env=None, cwd=None, capture=False):
    return subprocess.run([str(arg) for arg in args], env=env, cwd=cwd,
                          check=True, text=True, stdout=subprocess.PIPE if capture else None).stdout


def core_flags(profile):
    # Do not force fast-math on engine numeric code, unlike the existing small
    # shell build. In particular NaN/Inf/rounding behavior needs game testing.
    return f'{PROFILES[profile]} -O3 -DNDEBUG'


def shell_flags(profile):
    return '-O3 -ffast-math -DNDEBUG' + (' -mcpu=apple-a16' if profile == 'A16_Optimized' else '')


def profile_environment(profile, config, base_env=None):
    """Scope the high-priority Xcode settings to the device SDK and subprocess."""
    config.write_text(
        f'DM_IOS_CORE_FLAGS[sdk=iphoneos*] = {core_flags(profile)}\n'
        'GCC_OPTIMIZATION_LEVEL[sdk=iphoneos*] = 3\n'
        'SWIFT_OPTIMIZATION_LEVEL[sdk=iphoneos*] = -O\n'
        # DmShellGame's file-local inline-assembly labels collide under LTO;
        # hle_bigstack.c also relies on its entry and return path staying together.
        'LLVM_LTO[sdk=iphoneos*] = NO\n', encoding='utf-8')
    return dict(os.environ if base_env is None else base_env, XCODE_XCCONFIG_FILE=str(config),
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


def check_core(profile):
    require_tools()
    with tempfile.TemporaryDirectory(prefix='nx2apple-core-check-') as tmp:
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


def standalone_metadata(framework):
    """Derive app identity only from the validated, already compiled game."""
    manifest = manifest_for(framework)
    title = manifest['title_id'].upper()
    name = manifest.get('name')
    version = manifest.get('display_version')
    for key, value in (('name', name), ('display version', version)):
        if (not isinstance(value, str) or not value.strip() or len(value) > 256
                or any(ord(c) < 32 for c in value) or '$(' in value or '${' in value):
            raise ValueError(f'Invalid game {key} in the compiled framework')
    # Apple's version fields require decimal components. Keep the original
    # game version too, so non-numeric labels are never silently lost.
    marketing = '1.0.0'
    if re.fullmatch(r'[0-9]{1,4}(?:\.[0-9]{1,4}){0,2}', version):
        parts = [str(int(part)) for part in version.split('.')]
        marketing = '.'.join(parts + ['0'] * (3 - len(parts)))
    # The same title can be rebuilt with either CPU profile without changing
    # its identity. Different titles never replace each other or the library.
    icon = framework / 'icon.png'
    if not icon.is_file():
        raise ValueError('Standalone game needs an icon: include the original icon.jpg in the prepared seed')
    return {
        'CFBundleDisplayName': name,
        'CFBundleName': name,
        'CFBundleIdentifier': f'org.nxnative.game.{title.lower()}',
        'CFBundleShortVersionString': marketing,
        'CFBundleVersion': marketing,
        'DMStandaloneTitleID': title,
        'DMGameDisplayVersion': version,
    }, icon


def validate_standalone_info(info, expected):
    for key, value in expected.items():
        if info.get(key) != value:
            raise ValueError(f'Standalone IPA metadata does not match the game: {key}')
    for key in ('CFBundleIcons', 'CFBundleIcons~ipad'):
        if 'AppIcon60x60' not in info.get(key, {}).get('CFBundlePrimaryIcon', {}).get('CFBundleIconFiles', []):
            raise ValueError(f'Standalone IPA is missing its game icon declaration: {key}')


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


def build_game(profile, root, seed, image, *, engine=ENGINE, gpu=None, base_env=None):
    env = profile_environment(profile, root / 'core.xcconfig', base_env)
    framework_dir = root / 'frameworks'
    run(sys.executable, engine / 'scripts/build_ipa_from_nsp.py',
        '--platform', 'ios', '--from-seed', seed, '--romfs-from', image,
        '--shell-framework', framework_dir, '--work-dir', root / 'work',
        '--seed-cache-dir', root / 'seed-cache', *(['--gpu', gpu] if gpu else []), env=env)
    frameworks = list(framework_dir.glob('*.framework'))
    if len(frameworks) != 1:
        raise ValueError('Expected exactly one per-game framework')
    framework = frameworks[0]
    manifest = manifest_for(framework)
    settings = json.loads(run('xcodebuild', '-project', engine / 'dm/ios/DmIOS.xcodeproj',
                             '-target', 'DmShellGame', '-configuration', 'Release', '-sdk', 'iphoneos',
                             '-showBuildSettings', '-json', env=env, capture=True))
    resolved = next(entry['buildSettings'] for entry in settings if entry['target'] == 'DmShellGame')
    validate_resolved_flags(resolved, profile)
    prepare_device_data(root, framework_dir, manifest, image)
    return framework


def load_romfs_image():
    spec = importlib.util.spec_from_file_location('nx2apple_romfs_image', ENGINE / 'dm/tools/romfs_image.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepare_device_data(root, framework_dir, manifest, image):
    """Copy, never mutate, the player's existing image. Add the new shader trailer."""
    romfs_image = load_romfs_image()

    title = manifest['title_id'].upper()
    if not manifest.get('romfs_identity') or not romfs_image.same_identity(
            romfs_image.identity(str(image)), manifest['romfs_identity']):
        raise ValueError('RomFS image does not match the built framework')
    meta_file = framework_dir / '.msl-cache' / f'{title}.json'
    meta = json.loads(meta_file.read_text(encoding='utf-8'))
    if meta.get('multi_program'):
        raise ValueError('Multi-program game data is not supported by this local packager; use the launcher')
    if meta['gfx_api'] == 'nvn' and meta.get('chain') != manifest.get('chain'):
        raise ValueError('The shader metadata does not match the framework shader chain')
    lib = Path(meta['lib_path'])
    if not lib.exists():
        raise ValueError('The build did not produce a shader library')
    target = root / 'DeviceData' / 'games' / title / 'romfs.img'
    target.parent.mkdir(parents=True)
    # A hard link would make the shader-trailer update modify the user's image.
    if sys.platform != 'darwin' or subprocess.run(['cp', '-c', str(image), str(target)],
                                                  capture_output=True).returncode != 0:
        shutil.copy2(image, target)
    edit = romfs_image.replace_msl if romfs_image.inspect_msl(target)['has_trailer'] else romfs_image.append_msl
    edit(target, lib, gfx_api=meta['gfx_api'], chain=meta.get('chain') or None)
    checked = romfs_image.inspect_msl(target)
    if not checked['has_trailer'] or checked['gfx_api'] != meta['gfx_api']:
        raise ValueError('The device image is missing its shader trailer')
    if meta['gfx_api'] == 'nvn' and checked['chain'] != manifest.get('chain'):
        raise ValueError('The shader trailer does not match the framework shader chain')
    if not romfs_image.same_identity(romfs_image.identity(str(target)), manifest['romfs_identity']):
        raise ValueError('The device image no longer matches the framework')
    return target


def archive_shell(profile, root, framework=None, *, engine=ENGINE, standalone=False):
    project = root / 'shell'
    env = dict(os.environ, SHELL_DIR=str(project), DM_SHELL_ALLOW_EMPTY='0' if framework else '1',
               DM_SHELL_FRAMEWORKS=str(framework) if framework else '', FONT_PY=sys.executable, DM_ENGINE_DIR=str(engine))
    # The core override applies only to the framework subprocess, not the shell.
    env.pop('XCODE_XCCONFIG_FILE', None)
    env.pop('DM_SHELL_ICON', None)
    metadata = None
    if standalone:
        if framework is None:
            raise ValueError('Standalone packaging requires exactly one game framework')
        metadata, icon = standalone_metadata(framework)
        env.update(DM_BUNDLE_ID=metadata['CFBundleIdentifier'],
                   DM_APP_VERSION=metadata['CFBundleShortVersionString'],
                   DM_SHELL_ICON=str(icon), DM_SHELL_NAME='NX2Apple')
    run('bash', SHELL / 'build_shell.sh', '--prepare-xcode', env=env)
    if metadata:
        # Never interpolate an untrusted title into the XcodeGen YAML. Update
        # the generated plist as structured data, before compilation.
        plist = project / 'Gen/Info.plist'
        info = plistlib.loads(plist.read_bytes())
        info.update(metadata)
        plist.write_bytes(plistlib.dumps(info))
        validate_standalone_info(info, metadata)
    entitlements = project / 'Gen/DmShell.entitlements'
    shutil.copyfile(SHELL / 'Runtime.entitlements', entitlements)
    run('plutil', '-lint', entitlements)
    archive = root / 'DmShell.xcarchive'
    flags = shell_flags(profile)
    run('xcodebuild', '-project', project / 'DmShell.xcodeproj', '-scheme', 'DmShell',
        '-configuration', 'Release', '-sdk', 'iphoneos', '-destination', 'generic/platform=iOS',
        '-archivePath', archive, 'ARCHS=arm64', 'ONLY_ACTIVE_ARCH=NO', 'SKIP_INSTALL=NO',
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
    if metadata:
        validate_standalone_info(info, metadata)
        for name in DEVICE_ICON_FILES:
            if not (app / name).is_file():
                raise ValueError(f'Standalone IPA is missing its game icon resource: {name}')
    print(f'Actual shell minimum iOS: {minimum}')
    # Do not claim that the generated binary supports old OSes.
    if minimum != '26.0':
        raise ValueError(f'Shell deployment target changed to {minimum}; review engine/OS compatibility before packaging')
    payload = root / 'staging/Payload'
    payload.mkdir(parents=True)
    run('ditto', app, payload / 'DmShell.app')
    artifacts = root / 'artifacts'
    artifacts.mkdir()
    kind = 'standalone-slim' if standalone else ('local-game' if framework else 'shell-only')
    ipa = artifacts / f'NX2Apple-{profile}-{kind}-unsigned.ipa'
    run('zip', '-qry', ipa, 'Payload', cwd=payload.parent)
    run('unzip', '-tq', ipa)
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
