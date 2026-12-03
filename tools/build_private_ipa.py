#!/usr/bin/env python3
"""Private workflow: package a trusted prepared build seed, or build an empty shell.

The modern route uses the pinned DmIOS single-title launcher with DmGame.framework.
The iOS 17 route uses the pinned compatibility fork's own launcher and renderer.
Neither route obtains game files or keys. No raw encrypted packages are accepted.
"""
import argparse
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath
import plistlib
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import unicodedata
from urllib.parse import urlsplit
import zipfile

if __package__:
    from .build_ios_ipa import ENGINE, ROOT, SHELL, PROFILES, archive_shell, check_core, core_flags, load_romfs_image, profile_environment, require_tools, run
else:
    from build_ios_ipa import ENGINE, ROOT, SHELL, PROFILES, archive_shell, check_core, core_flags, load_romfs_image, profile_environment, require_tools, run

LEGACY_REF = '28fd8026ec5e5febaad9528e750fe5971e06c465'
LEGACY_REPO = 'https://github.com/widmonstertony/nxnative.git'
MAX_DOWNLOAD = 16 * 2**30
MAX_EXPANDED = 24 * 2**30
MAX_ENTRIES = 200_000
TID = re.compile(r'[0-9A-Fa-f]{16}')
VERSION = re.compile(r'v(?:0|[1-9][0-9]{0,9})')
FORBIDDEN_SUFFIXES = ('.py', '.pyc', '.sh', '.bash', '.command', '.dylib', '.so', '.p12', '.pem',
                      '.mobileprovision', '.nsp', '.nsz', '.xci', '.nca')
SECRET_NAMES = {'prod.keys', 'title.keys', 'keys.txt', 'id_rsa', 'id_ed25519'}


def dispatch_url():
    """Read the dispatch payload without interpolating a URL into a shell or env dump."""
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('GITHUB_EVENT_NAME') != 'workflow_dispatch':
        raise ValueError('This entry point is for manual GitHub Actions runs')
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text(encoding='utf-8'))
    url = event.get('inputs', {}).get('game_seed_url', '')
    if not isinstance(url, str):
        raise ValueError('game_seed_url must be a string')
    if url and (event.get('repository', {}).get('private') is not True or
                event.get('repository', {}).get('full_name') != os.environ.get('GITHUB_REPOSITORY')):
        raise ValueError('Game archive builds are allowed only in a private repository')
    return url


def validate_url(url):
    if len(url) > 8192 or any(c.isspace() or ord(c) < 33 or ord(c) == 127 for c in url):
        raise ValueError('Expected an HTTPS direct URL without whitespace')
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.fragment or parsed.port not in (None, 443):
        raise ValueError('Expected an HTTPS direct URL with no embedded credentials or fragment')
    if not re.fullmatch(r'[a-zA-Z0-9.-]+', parsed.hostname) or '.' not in parsed.hostname:
        raise ValueError('Expected a public HTTPS host')
    return url


def public_address(url):
    host = urlsplit(validate_url(url)).hostname
    addresses = {ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    if not addresses or any(not address.is_global or address.is_multicast or address.is_reserved for address in addresses):
        raise ValueError('Download URL must resolve only to public IP addresses')
    address = sorted(addresses, key=lambda a: (a.version, int(a)))[0]
    return host, f'[{address}]' if address.version == 6 else str(address)


def download(url, destination):
    host, address = public_address(url)
    # GitHub masks the complete URL in subsequent logs. Dispatch metadata may
    # still retain inputs, so do not put passwords or account tokens in inputs.
    print(f'::add-mask::{url}', flush=True)
    # Capture curl diagnostics to avoid accidentally printing a signed URL.
    result = subprocess.run(['curl', '--disable', '--silent', '--show-error', '--fail',
                             '--proto', '=https', '--resolve', f'{host}:443:{address}', '--connect-timeout', '30',
                             '--write-out', '%{http_code}',
                             '--max-time', '1800', '--max-filesize', str(MAX_DOWNLOAD),
                             '--output', str(destination), '--', url],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError(f'Game archive download failed (curl exit {result.returncode})')
    if result.stdout != b'200':
        raise ValueError('Direct HTTPS download must respond with HTTP 200 (redirects are not followed)')
    if not destination.is_file() or destination.stat().st_size > MAX_DOWNLOAD:
        raise ValueError('Game archive is missing or exceeds the download limit')


def safe_member(info):
    name = info.filename
    if not name or '\\' in name or ':' in name or any(ord(c) < 32 or ord(c) == 127 for c in name):
        raise ValueError('Invalid archive member name')
    stripped = name[:-1] if info.is_dir() else name
    parts = stripped.split('/')
    if not stripped or any(p in ('', '.', '..') or p.endswith((' ', '.')) for p in parts):
        raise ValueError('Unsafe archive member path')
    if not (parts[0] == 'seed' or parts == ['romfs.img']):
        raise ValueError('Archive must contain only seed/ and romfs.img at its root')
    if (parts == ['seed'] and not info.is_dir()) or (parts == ['romfs.img'] and info.is_dir()):
        raise ValueError('Archive has an invalid seed/image layout')
    if len(parts) >= 2 and parts[1].casefold() in ('profile', 'programs', 'jit', 'aoc', 'html'):
        raise ValueError('Archive must be a registered, single-program seed without custom profiles, JIT or add-ons')
    if any(p.casefold() in SECRET_NAMES or p.casefold().endswith(FORBIDDEN_SUFFIXES) or
           p.casefold().endswith(('.app', '.framework')) for p in parts):
        raise ValueError('Archive must not contain scripts, keys, signing files, or packaged apps')
    mode = stat.S_IFMT(info.external_attr >> 16)
    if mode not in (0, stat.S_IFREG, stat.S_IFDIR) or (mode == stat.S_IFDIR and not info.is_dir()) or (mode == stat.S_IFREG and info.is_dir()):
        raise ValueError('Archive contains a symbolic link or unsupported special file')
    if info.flag_bits & 1:
        raise ValueError('Encrypted ZIP files are not supported')
    return PurePosixPath(*parts)


def unpack_seed(archive, destination):
    """Validate all entries before extracting without restoring executable bits or links."""
    if archive.stat().st_size > MAX_DOWNLOAD:
        raise ValueError('Archive exceeds the download limit')
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        if len(entries) > MAX_ENTRIES:
            raise ValueError('Too many archive entries')
        paths = {}
        canonical = {}
        total = 0
        planned = []
        for info in entries:
            path = safe_member(info)
            key = unicodedata.normalize('NFC', str(path)).casefold()
            if key in paths:
                raise ValueError('Duplicate archive member path')
            paths[key] = info.is_dir()
            for prefix in (path, *path.parents):
                text = str(prefix)
                normalized = unicodedata.normalize('NFC', text).casefold()
                if normalized in canonical and canonical[normalized] != text:
                    raise ValueError('Archive contains ambiguous case or Unicode paths')
                canonical[normalized] = text
            total += info.file_size
            if total > MAX_EXPANDED:
                raise ValueError('Archive exceeds the expanded size limit')
            planned.append((info, path, key))
        # Reject a file used as the parent of another entry before extracting.
        for _, path, _ in planned:
            for parent in path.parents:
                key = unicodedata.normalize('NFC', str(parent)).casefold()
                if key in paths and not paths[key]:
                    raise ValueError('Archive file/directory collision')
        if shutil.disk_usage(destination.parent).free < total + 5 * 2**30:
            raise ValueError('Not enough runner disk space to extract and build')
        destination.mkdir(mode=0o700)
        for info, path, _ in planned:
            target = destination.joinpath(*path.parts)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as source, target.open('xb') as out:
                    shutil.copyfileobj(source, out, length=1024 * 1024)
        return destination / 'seed', destination / 'romfs.img'


def inspect_seed(seed, image, engine=ENGINE):
    # The full seed validator belongs to the synced engine. Use it after
    # extracting into a clean directory, never import anything from the ZIP.
    meta_file = seed / 'seed.json'
    if not meta_file.is_file() or meta_file.stat().st_size > 1024**2 or not image.is_file():
        raise ValueError('ZIP requires seed/seed.json and romfs.img')
    meta = json.loads(meta_file.read_text(encoding='utf-8'))
    if not isinstance(meta, dict) or meta.get('schema') != 1:
        raise ValueError('Expected NX2Apple schema-1 build seed')
    title = meta.get('title_id')
    profile = meta.get('profile_id')
    if not isinstance(title, str) or not TID.fullmatch(title) or not isinstance(profile, str) or not TID.fullmatch(profile):
        raise ValueError('Invalid registered title or profile ID')
    if title.upper() != profile.upper() or not isinstance(meta.get('base_title_id'), str) or meta['base_title_id'].upper() != title.upper():
        raise ValueError('Only one registered base game is accepted')
    version = meta.get('pkg_ver')
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError('Invalid package version')
    if (meta.get('profile_kind') != 'registered' or any(meta.get(key) for key in
            ('is_multi_program', 'programs', 'has_aoc', 'uses_jit', 'has_html')) or
            meta.get('gfx_api') not in ('nvn', 'gl', 'vulkan') or (seed / 'profile').exists()):
        raise ValueError('Only registered single-game seeds without custom profiles, add-ons, JIT or external HTML are supported')
    # Reject unrecognized metadata shapes and unsafe names used by the builder.
    # The seed's app name may be natural text, but never an embedded newline.
    for key in ('app_name', 'app_version', 'bundle_id', 'lang'):
        value = meta.get(key) or ''
        if not isinstance(value, str) or len(value) > 256 or any(ord(c) < 32 for c in value):
            raise ValueError(f'Invalid seed metadata: {key}')
    if meta.get('bundle_id') and not re.fullmatch(r'[A-Za-z0-9.-]+', meta['bundle_id']):
        raise ValueError('Invalid seed bundle identifier')
    if meta.get('chain') and (not isinstance(meta['chain'], str) or not re.fullmatch(r'(?:b-)?[0-9a-fA-F]{1,64}', meta['chain'])):
        raise ValueError('Invalid seed shader chain')
    if not (engine / 'dm/games' / profile.upper() / 'game.tsv').is_file():
        raise ValueError('Seed profile is not present in the pinned modern engine')
    if not (seed / 'ExeFS' / 'main').is_file() or not (seed / 'ExeFS' / 'main.npdm').is_file():
        raise ValueError('Seed is missing the original prepared ExeFS files')
    inspected = json.loads(run(sys.executable, engine / 'dm/tools/build_seed.py',
                               'inspect', '--json', seed, capture=True))
    if not inspected.get('valid'):
        raise ValueError('Build seed failed the pinned engine validation')
    romfs = load_romfs_image()
    if not meta.get('romfs_identity') or not romfs.same_identity(
            romfs.identity(str(image)), meta['romfs_identity']):
        raise ValueError('RomFS image must match the build seed identity')
    return meta


def validate_legacy(engine):
    if run('git', '-C', engine, 'rev-parse', 'HEAD', capture=True).strip() != LEGACY_REF:
        raise ValueError('The compatibility renderer checkout is not the pinned revision')


def legacy_environment():
    env = dict(os.environ, DM_IOS_RENDERER='legacy', DM_IOS_DEPLOYMENT_TARGET='17.0',
               DM_LEGACY_TARGET='a10x', DM_COPY_ROMFS='YES', DM_ENTITLEMENTS='')
    env.pop('XCODE_XCCONFIG_FILE', None)
    return env


def check_legacy(engine, scratch):
    validate_legacy(engine)
    env = dict(legacy_environment(), GAME='010015100B514000')
    run(sys.executable, engine / 'dm/ios/tools/build_smoke.py',
        '--output', scratch / 'legacy-smoke', env=env)


def legacy_dump(seed, image, meta, destination):
    """Rebuild from the original prepared ExeFS and ROM data, not modern shaders."""
    package = meta['pkg_ver']
    version = destination / ('base' if package == 'v0' else f'updates/{int(package[1:])}')
    version.mkdir(parents=True)
    shutil.copytree(seed / 'ExeFS', version / 'exefs')
    for name in ('control.nacp', 'icon.jpg'):
        if (seed / name).is_file():
            shutil.copyfile(seed / name, version / name)
    target = version / 'romfs.img'
    # A modern shader trailer is not a legacy shader library. Copy only the
    # base image, not the trailer. Do not mutate the input file.
    base_size = load_romfs_image().inspect_msl(image)['base_romfs_size']
    remaining = base_size
    with image.open('rb') as src, target.open('xb') as dst:
        while remaining:
            data = src.read(min(remaining, 1024 * 1024))
            if not data:
                raise ValueError('Truncated ROMFS image')
            dst.write(data)
            remaining -= len(data)
    return destination


def scrub_build_env(env):
    """The build receives data paths, not the dispatch payload or action tokens."""
    for key in list(env):
        if key in ('GITHUB_EVENT_PATH', 'GH_TOKEN', 'GITHUB_TOKEN') or key.startswith('ACTIONS_'):
            env.pop(key, None)
    return env


def build_standalone(profile, scratch, output, seed, image, meta, legacy_engine=None):
    # A separate clone avoids leaving generated game data in the main checkout.
    source = ENGINE if profile == 'A16_Optimized' else legacy_engine
    build_engine = scratch / 'game-engine'
    run('git', 'clone', '--local', '--quiet', '--no-hardlinks', source, build_engine)
    # The complete game is an unsigned single-title app, not the shared library.
    artifact = scratch / f'NX2Apple-{profile}-standalone-unsigned.ipa'
    title = meta['title_id'].upper()
    if profile == 'A16_Optimized':
        env = profile_environment(profile, scratch / 'standalone.xcconfig')
        env.update(DM_FULL_ROMFS='1', DM_COPY_ROMFS='YES', DM_ENTITLEMENTS='')
        cmd = ['--from-seed', seed, '--romfs-from', image, '--seed-cache-dir', scratch / 'seed-cache', '--framework']
    else:
        validate_legacy(build_engine)
        if not (build_engine / 'dm/games' / title / 'game.tsv').is_file():
            raise ValueError('Game profile not available in the pinned legacy renderer')
        env = legacy_environment()
        dump = legacy_dump(seed, image, meta, scratch / 'dump')
        cmd = [dump]
    run(sys.executable, build_engine / 'scripts/build_ipa_from_nsp.py', *cmd,
        '--platform', 'ios', '--romfs', 'bundle', '--gpu', 'none', '--work-dir', scratch / 'game-work',
        '--title-id', title, '-o', artifact, env=scrub_build_env(env))
    if profile == 'A16_Optimized':
        settings = json.loads(run('xcodebuild', '-project', build_engine / 'dm/ios/DmIOS.xcodeproj',
                                  '-target', 'DmIOS', '-configuration', 'Release', '-sdk', 'iphoneos',
                                  '-showBuildSettings', '-json', env=scrub_build_env(env.copy()), capture=True))
        resolved = next(row['buildSettings'] for row in settings if row['target'] == 'DmIOS')
        flags = resolved.get('OTHER_CFLAGS', '').split()
        if not all(flag in flags for flag in core_flags(profile).split()) or '-DDM_FRAMEWORK_BUILD=1' not in flags:
            raise ValueError('Standalone host did not receive the selected A16 flags')
        if str(resolved.get('LLVM_LTO')) != 'NO':
            raise ValueError('Standalone host must not enable LTO')
    verify_ipa(artifact, '26.0' if profile == 'A16_Optimized' else '17.0', game=True,
               framework=profile == 'A16_Optimized', scratch=scratch)
    return Path(shutil.move(artifact, output / artifact.name))


def verify_ipa(path, minimum, *, game=False, framework=False, scratch=None):
    """Read the actual archive metadata and main Mach-O, not a claimed target."""
    with zipfile.ZipFile(path) as z:
        apps = [n for n in z.namelist() if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', n)]
        if len(apps) != 1:
            raise ValueError('Expected exactly one application in the IPA')
        app = apps[0].rsplit('/', 1)[0]
        info = plistlib.loads(z.read(apps[0]))
        if info.get('MinimumOSVersion') != minimum:
            raise ValueError(f'Incorrect IPA deployment target: {info.get("MinimumOSVersion")}')
        executable = info.get('CFBundleExecutable', '')
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', executable):
            raise ValueError('Invalid CFBundleExecutable')
        names = set(z.namelist())
        if f'{app}/{executable}' not in names:
            raise ValueError('IPA is missing its executable')
        if game and (f'{app}/romfs.img' not in names or z.getinfo(f'{app}/romfs.img').file_size <= 0):
            raise ValueError('Standalone IPA is missing bundled game data')
        if framework and f'{app}/Frameworks/DmGame.framework/DmGame' not in names:
            raise ValueError('Standalone IPA is missing the embedded game framework')
        # Stream verification rather than loading a multi-GB archive into RAM.
        if scratch is not None:
            checked = scratch / 'verify-executable'
            with z.open(f'{app}/{executable}') as src, checked.open('wb') as dst:
                shutil.copyfileobj(src, dst)
            arches = run('xcrun', 'lipo', '-archs', checked, capture=True).split()
            if arches != ['arm64']:
                raise ValueError(f'Unexpected IPA architecture: {arches}')
            build = run('xcrun', 'vtool', '-show-build', checked, capture=True)
            if not re.search(r'^\s*minos\s+' + re.escape(minimum) + r'(?:\.0)?\s*$', build, re.M):
                raise ValueError('Mach-O minimum OS does not match the requested target')
    print(f'Verified IPA: {path.name} (iOS {minimum}, {"bundled game" if game else "shell only"})')


def archive_legacy_shell(engine, scratch, output):
    project = engine / 'dm/ios/LibraryApp'
    derived = scratch / 'legacy-library-products'
    run('xcodegen', 'generate', cwd=project)
    run('xcodebuild', '-project', project / 'NXGameLibrary.xcodeproj', '-target', 'NXGameLibrary',
        '-configuration', 'Release', '-sdk', 'iphoneos', f'CONFIGURATION_BUILD_DIR={derived}',
        'IPHONEOS_DEPLOYMENT_TARGET=17.0', 'ARCHS=arm64', 'ONLY_ACTIVE_ARCH=NO',
        'PRODUCT_BUNDLE_IDENTIFIER=org.nxnative.shell.legacy',
        'GCC_OPTIMIZATION_LEVEL=3', 'SWIFT_OPTIMIZATION_LEVEL=-O', 'LLVM_LTO=NO',
        'CODE_SIGNING_ALLOWED=NO', 'CODE_SIGNING_REQUIRED=NO', 'CODE_SIGN_IDENTITY=', 'build')
    app = derived / 'NXGameLibrary.app'
    if not app.is_dir():
        raise ValueError('Legacy library build did not produce NXGameLibrary.app')
    payload = scratch / 'legacy-package/Payload'
    payload.mkdir(parents=True)
    run('ditto', app, payload / app.name)
    artifact = output / 'NX2Apple-Universal_ARM64-shell-only-unsigned.ipa'
    run('zip', '-qry', artifact, 'Payload', cwd=payload.parent)
    verify_ipa(artifact, '17.0', scratch=scratch)
    return artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True, choices=PROFILES)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--legacy-engine', type=Path)
    args = parser.parse_args()
    try:
        url = dispatch_url()
        require_tools()
        output = args.output.resolve()
        if output.is_relative_to(ROOT):
            raise ValueError('Keep build output outside the repository')
        os.umask(0o077)
        output.mkdir(parents=True)
        with tempfile.TemporaryDirectory(prefix='nx2apple-ipa-', dir=output.parent) as temp:
            scratch = Path(temp)
            if args.profile == 'Universal_ARM64':
                if args.legacy_engine is None:
                    raise ValueError('The pinned compatibility renderer checkout is required')
                legacy_engine = args.legacy_engine.resolve()
                check_legacy(legacy_engine, scratch)
            else:
                legacy_engine = None
                # Reuse the fixture that verified the A16 core on Xcode 27.2.
                check_core(args.profile)
            if url:
                archive = scratch / 'input.zip'
                download(url, archive)
                seed, image = unpack_seed(archive, scratch / 'input')
                archive.unlink()
                meta = inspect_seed(seed, image)
                artifact = build_standalone(args.profile, scratch, output, seed, image, meta, legacy_engine)
            elif legacy_engine is not None:
                artifact = archive_legacy_shell(legacy_engine, scratch, output)
            else:
                built = archive_shell(args.profile, scratch / 'shell-build')
                artifact = output / built.name
                shutil.move(built, artifact)
            shutil.copyfile(SHELL / 'Runtime.entitlements', output / 'Runtime.entitlements')
            print(f'Unsigned artifact: {artifact.name}')
        return 0
    except (OSError, ValueError, TypeError, AttributeError, KeyError, StopIteration, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        print(f'IPA build failed: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
