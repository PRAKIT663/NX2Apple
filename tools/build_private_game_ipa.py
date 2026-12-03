#!/usr/bin/env python3
"""Package user-owned files in a manually dispatched private GitHub Actions build.

Only the slim IPA, entitlements and matching RomFS image leave temporary storage.
The regular local-game and shell packager entry points retain their existing guards.
"""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
from urllib.parse import unquote, urlsplit
import zipfile

from tools import build_ios_ipa as ipa

SECRET_NAMES = ('GAME_URL', 'KEYS_URL', 'UPDATE_URL')
PACKAGE_SUFFIXES = ('.nsp', '.xci', '.nsz', '.xcz', '.nup')


class PrivateBuildError(ValueError):
    """Messages safe to report without revealing source URLs or game/keys contents."""


def require_private_dispatch():
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('GITHUB_EVENT_NAME') != 'workflow_dispatch':
        raise PrivateBuildError('Private game builds require a manual GitHub Actions dispatch.')
    try:
        event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
        private = event['repository']['private'] is True
    except (OSError, KeyError, TypeError, ValueError):
        private = False
    if not private:
        raise PrivateBuildError('Private game builds require a private repository.')


def download(name, url, target):
    """Use only HTTPS (including redirects), and never print curl's URL or error output."""
    try:
        parsed = urlsplit(url)
        if parsed.scheme.lower() != 'https' or not parsed.hostname:
            raise ValueError
        result = subprocess.run([
            'curl', '-q', '--silent', '--fail', '--location', '--globoff',
            '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '30',
            '--retry', '2', '--output', str(target), '--url', url,
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        if result.returncode or not target.is_file() or target.stat().st_size == 0:
            raise ValueError
        return Path(unquote(parsed.path)).suffix.lower()
    except (OSError, ValueError):
        target.unlink(missing_ok=True)
        raise PrivateBuildError(f'{name}: download failed or returned an empty file. Use a direct HTTPS download URL.') from None


def download_package(name, url, folder, stem):
    pending = folder / f'{stem}.download'
    hint = download(name, url, pending)
    # Signed URLs need not contain the filename. Match the pinned engine's header
    # checks, preserving a compressed suffix when it is present in the URL path.
    with pending.open('rb') as file:
        header = file.read(0x104)
    if header[:4] == b'NUP\x01':
        suffix = '.nup'
    elif header[:4] == b'PFS0':
        suffix = '.nsz' if hint == '.nsz' else '.nsp'
    elif header[0x100:] == b'HEAD':
        suffix = '.xcz' if hint == '.xcz' else '.xci'
    else:
        raise PrivateBuildError(f'{name}: expected an NSP, XCI, NSZ, XCZ or NUP file, not a download page.')
    package = pending.with_suffix(suffix)
    pending.rename(package)
    return package


def download_inputs(root, urls):
    root.mkdir()
    # Fixed filenames prevent a signed URL or remote filename from entering logs or paths.
    game = download_package('GAME_URL', urls['GAME_URL'], root, 'game')
    keys = root / 'prod.keys' if urls.get('KEYS_URL') else None
    if keys:
        download('KEYS_URL', urls['KEYS_URL'], keys)
    update = None
    if urls.get('UPDATE_URL'):
        update = download_package('UPDATE_URL', urls['UPDATE_URL'], root, 'update')
    if game.suffix == '.nup':
        if update:
            raise PrivateBuildError('NUP inputs must include their updates in the same container (omit UPDATE_URL).')
        return [game]
    if not keys:
        raise PrivateBuildError('KEYS_URL is required for NSP/XCI/NSZ/XCZ inputs.')
    if update and update.suffix == '.nup':
        raise PrivateBuildError('UPDATE_URL must be a compatible NSP/XCI/NSZ/XCZ package.')
    return [root, '--keys', keys]


def matching_image(work, manifest):
    """The engine may extract several versions. Select by the framework's identity, not mtime."""
    if not manifest.get('romfs_identity'):
        raise PrivateBuildError('The game framework has no RomFS identity.')
    romfs = ipa.load_romfs_image()
    # packed_romfs() can select a modified RomFS.defaults.img for some profiles.
    for image in sorted((work / 'extract').glob('*/RomFS*.img')):
        if image.is_file() and not image.is_symlink():
            if romfs.same_identity(romfs.identity(str(image)), manifest['romfs_identity']):
                return image
    raise PrivateBuildError('No extracted RomFS image matches the built game framework.')


def check_slim_ipa(path, framework):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if f'Payload/DmShell.app/Frameworks/{framework.name}/{framework.stem}' not in names:
            raise PrivateBuildError('The IPA does not contain the requested game framework.')
        for name in names:
            parts = PurePosixPath(name.lower()).parts
            if (any(part in ('romfs', 'romfs.img', 'romfs.defaults.img', 'prod.keys', 'aoc') for part in parts)
                    or PurePosixPath(name.lower()).suffix in PACKAGE_SUFFIXES):
                raise PrivateBuildError('Unexpected game data or input files inside the slim IPA.')


def build(profile, work, output, urls):
    """Use the existing NSP-to-framework (and seed) pipeline, then archive the slim shell."""
    if work.exists() or output.exists():
        raise PrivateBuildError('Private build directories must not already exist.')
    work.mkdir(mode=0o700)
    try:
        tmp = work / 'tmp'
        tmp.mkdir()
        os.environ['TMPDIR'] = str(tmp)
        os.environ['XDG_CACHE_HOME'] = str(work / 'cache')
        print('Downloading private game inputs...', flush=True)
        inputs = download_inputs(work / 'inputs', urls)
        root = work / 'build'
        root.mkdir()
        print('Building the game seed and framework...', flush=True)
        # Raw extractor output can contain details of local keys/game files. Keep
        # this log private on the runner and discard it with the work directory.
        with (work / 'framework.log').open('w') as log:
            framework, manifest = ipa.compile_game_framework(profile, root, *inputs, log=log)
        shutil.rmtree(work / 'inputs')
        if any((root / 'work' / 'aoc').glob('*.img')):
            raise PrivateBuildError('This single-image IPA build does not support add-on content.')
        image = matching_image(root / 'work', manifest)
        print('Preparing the matching RomFS image and slim IPA...', flush=True)
        ipa.prepare_device_data(root, framework.parent, manifest, image, consume_image=True)
        path = ipa.archive_shell(profile, root, framework)
        check_slim_ipa(path, framework)
        path.rename(path.with_name(f'NX2Apple-{profile}-standalone-slim-unsigned.ipa'))
        # Publish only the two intended artifact directories, outside the work tree.
        output.mkdir(mode=0o700)
        try:
            (root / 'artifacts').rename(output / 'artifacts')
            (root / 'DeviceData').rename(output / 'DeviceData')
        except BaseException:
            shutil.rmtree(output)
            raise
        print('Build complete: unsigned slim IPA and separate RomFS image.', flush=True)
    finally:
        shutil.rmtree(work)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True, choices=ipa.PROFILES)
    parser.add_argument('--work', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    # Do not propagate source URLs to build tools, Xcode, or their logs.
    urls = {name: os.environ.pop(name, '') for name in SECRET_NAMES}
    try:
        require_private_dispatch()
        if not urls['GAME_URL']:
            raise PrivateBuildError('GAME_URL is required for the private game build.')
        runner_temp = Path(os.environ['RUNNER_TEMP']).resolve()
        work, output = args.work.resolve(), args.output.resolve()
        if (any(p == runner_temp or not p.is_relative_to(runner_temp) or p.is_relative_to(ipa.ROOT)
                for p in (work, output)) or work.is_relative_to(output) or output.is_relative_to(work)):
            raise PrivateBuildError('Use separate work/output directories under RUNNER_TEMP, outside the checkout.')
        os.umask(0o077)
        ipa.require_tools()
        build(args.profile, work, output, urls)
        return 0
    except PrivateBuildError as exc:
        print(f'Private game build failed: {exc}', file=sys.stderr)
    except (OSError, ValueError, KeyError, StopIteration, subprocess.CalledProcessError, zipfile.BadZipFile):
        # Do not emit arbitrary errors from tools processing the private inputs.
        print('Private game build failed. Check the reported stage, configured inputs, and available runner disk space.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
