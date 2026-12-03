#!/usr/bin/env python3
"""Private manual workflow for modern iOS 26 shell and separate game data.

Accept only a trusted prepared build seed and matching RomFS image. Compile
the real DmShellGame framework, embed it in the modern shell, and publish
the shader-bearing device image separately. The two CPU profiles share one
pinned Metal 4 engine, frontend and deployment target.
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
    from .build_ios_ipa import DEVICE_ICON_FILES, ENGINE, ROOT, SHELL, PROFILES, archive_shell, build_game, check_core, load_romfs_image, manifest_for, require_tools, run, standalone_metadata, validate_standalone_info
else:
    from build_ios_ipa import DEVICE_ICON_FILES, ENGINE, ROOT, SHELL, PROFILES, archive_shell, build_game, check_core, load_romfs_image, manifest_for, require_tools, run, standalone_metadata, validate_standalone_info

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


def validate_downloaded_archive(path):
    """Validate the downloaded content, rather than trusting the URL suffix."""
    with path.open('rb') as source:
        header = source.read(4)
    if header == b'PFS0':
        raise ValueError(
            'Raw NSP/PFS0 package detected. Hosted builds require a prepared seed ZIP '
            'containing seed/ and matching romfs.img; console keys are not accepted.'
        )
    if header not in (b'PK\x03\x04', b'PK\x05\x06') or not zipfile.is_zipfile(path):
        raise ValueError(
            'Download is not a valid prepared seed ZIP. Check that the direct URL '
            'returns the archive itself, not a download page, raw package or key file.'
        )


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
    validate_downloaded_archive(archive)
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
    if not (seed / 'ExeFS' / 'main').is_file():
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


def scrub_build_env(env):
    """The build receives data paths, not the dispatch payload or action tokens."""
    for key in list(env):
        if key in ('GITHUB_EVENT_PATH', 'GH_TOKEN', 'GITHUB_TOKEN') or key.startswith('ACTIONS_'):
            env.pop(key, None)
    return env


def verify_shell_ipa(path, *, framework=None, scratch=None):
    """Verify the real package, and refuse to ship a game image inside the IPA."""
    with zipfile.ZipFile(path) as z:
        apps = [n for n in z.namelist() if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', n)]
        if apps != ['Payload/DmShell.app/Info.plist']:
            raise ValueError('Expected exactly the modern DmShell application in the IPA')
        app = 'Payload/DmShell.app'
        info = plistlib.loads(z.read(apps[0]))
        if info.get('MinimumOSVersion') != '26.0' or info.get('CFBundleExecutable') != 'DmShell':
            raise ValueError('Incorrect shell deployment target or executable')
        names = set(z.namelist())
        if f'{app}/DmShell' not in names:
            raise ValueError('IPA is missing the shell executable')
        if any(p.casefold() in ('romfs.img', 'romfs') for name in names for p in name.split('/')):
            raise ValueError('Game data must be published separately, not included in the IPA')
        binaries = [f'{app}/DmShell']
        if framework is not None:
            manifest = manifest_for(framework)
            expected, _ = standalone_metadata(framework)
            validate_standalone_info(info, expected)
            game_frameworks = {name.split('/')[3] for name in names
                               if name.startswith(f'{app}/Frameworks/DmGame') and len(name.split('/')) > 3}
            if game_frameworks != {framework.name}:
                raise ValueError('Standalone IPA must contain exactly one game framework')
            for icon in DEVICE_ICON_FILES:
                if f'{app}/{icon}' not in names:
                    raise ValueError(f'Standalone IPA is missing game icon resource: {icon}')
            fw = f'{app}/Frameworks/{framework.name}'
            executable = f'{fw}/{manifest["framework_executable"]}'
            if executable not in names or f'{fw}/game.manifest.json' not in names:
                raise ValueError('IPA is missing the compiled DmShellGame framework')
            if json.loads(z.read(f'{fw}/game.manifest.json')) != manifest:
                raise ValueError('IPA framework manifest does not match the build')
            binaries.append(executable)
        elif 'DMStandaloneTitleID' in info or any(name.startswith(f'{app}/Frameworks/DmGame') for name in names):
            raise ValueError('Empty-shell IPA unexpectedly contains a game framework')
        if scratch is not None:
            for index, name in enumerate(binaries):
                checked = scratch / f'verify-executable-{index}'
                with z.open(name) as src, checked.open('xb') as dst:
                    shutil.copyfileobj(src, dst)
                if run('xcrun', 'lipo', '-archs', checked, capture=True).split() != ['arm64']:
                    raise ValueError('IPA executable is not an arm64 device binary')
                build = run('xcrun', 'vtool', '-show-build', checked, capture=True)
                if not re.search(r'^\s*minos\s+26\.0(?:\.0)?\s*$', build, re.M):
                    raise ValueError('Mach-O minimum OS does not match iOS 26.0')
    print(f'Verified modern shell IPA: {path.name}')


def build_split_game(profile, scratch, output, seed, image, meta):
    # Only the scratch engine receives generated game inputs and build outputs.
    engine = scratch / 'game-engine'
    run('git', 'clone', '--local', '--quiet', '--no-hardlinks', ENGINE, engine)
    work = scratch / 'game-build'
    work.mkdir()
    framework = build_game(profile, work, seed, image, engine=engine, gpu='none',
                           base_env=scrub_build_env(os.environ.copy()))
    manifest = manifest_for(framework)
    title = manifest['title_id'].upper()
    if title != meta['title_id'].upper():
        raise ValueError('Compiled game title does not match the input seed')
    romfs = work / 'DeviceData' / 'games' / title / 'romfs.img'
    if not romfs.is_file():
        raise ValueError('Missing separate device game image')
    built = archive_shell(profile, scratch / 'shell-build', framework, engine=engine, standalone=True)
    verify_shell_ipa(built, framework=framework, scratch=scratch)
    artifact = output / 'ipa' / f'NX2Apple-{title}-{profile}-slim-unsigned.ipa'
    data = output / 'romfs' / title / 'romfs.img'
    data.parent.mkdir(parents=True)
    shutil.move(built, artifact)
    shutil.move(romfs, data)
    print(f'Game data: {title}/romfs.img (place in Documents/games/{title}/)')
    return artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True, choices=PROFILES)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        url = dispatch_url()
        require_tools()
        output = args.output.resolve()
        if output.is_relative_to(ROOT):
            raise ValueError('Keep build output outside the repository')
        os.umask(0o077)
        (output / 'ipa').mkdir(parents=True)
        # Keep all scratch files below the same runner-owned directory that
        # the workflow removes in its always() cleanup step.
        with tempfile.TemporaryDirectory(prefix='nx2apple-ipa-', dir=output) as temp:
            scratch = Path(temp)
            if url:
                archive = scratch / 'input.download'
                download(url, archive)
                seed, image = unpack_seed(archive, scratch / 'input')
                archive.unlink()
                meta = inspect_seed(seed, image)
                check_core(args.profile)
                artifact = build_split_game(args.profile, scratch, output, seed, image, meta)
            else:
                check_core(args.profile)
                built = archive_shell(args.profile, scratch / 'shell-build')
                verify_shell_ipa(built, scratch=scratch)
                artifact = output / 'ipa' / built.name
                shutil.move(built, artifact)
            shutil.copyfile(SHELL / 'Runtime.entitlements', output / 'ipa/Runtime.entitlements')
            print(f'Unsigned artifact: {artifact.name}')
        return 0
    except (OSError, ValueError, TypeError, AttributeError, KeyError, StopIteration, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        print(f'IPA build failed: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
