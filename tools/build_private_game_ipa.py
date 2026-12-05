#!/usr/bin/env python3
"""Package user-owned files in a manually dispatched GitHub Actions build.

Only two password-protected AES-256 ZIPs leave temporary storage.
The regular local-game and shell packager entry points retain their existing guards.
"""
import argparse
import os
import re
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
from urllib.parse import unquote, urlsplit
import zipfile

from tools import build_ios_ipa as ipa

SECRET_NAMES = ('GAME_URL', 'KEYS_URL', 'UPDATE_URL')
PASSWORD_SECRET = 'ARTIFACT_PASSWORD'
PACKAGE_SUFFIXES = ('.nsp', '.xci', '.nsz', '.xcz', '.nup')


class PrivateBuildError(ValueError):
    """Messages safe to report without revealing source URLs or game/keys contents."""


def require_dispatch():
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('GITHUB_EVENT_NAME') != 'workflow_dispatch':
        raise PrivateBuildError('Game builds require a manual GitHub Actions dispatch.')


def read_artifact_password():
    # A fixed fallback password would make a public artifact effectively public.
    # Do not put this value in command arguments, logs, or subprocess environments.
    password = os.environ.pop(PASSWORD_SECRET, '')
    if len(password) < 16 or not password.strip():
        raise PrivateBuildError('Set ARTIFACT_PASSWORD to a strong, unique password (at least 16 characters) before building games.')
    return password.encode('utf-8')


def load_aes_zip():
    try:
        import pyzipper
    except ImportError:
        raise PrivateBuildError('Install the AES ZIP dependencies from tools/requirements-ipa.txt.') from None
    return pyzipper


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


def write_encrypted_zip(source, destination, password):
    """Stream the intended artifact files into an AES-256 ZIP with ZIP64 support."""
    if not password:
        raise PrivateBuildError('An artifact password is required.')
    if destination.exists() or destination.is_symlink():
        raise PrivateBuildError('Artifact ZIP destination must not already exist.')
    aes_zip = load_aes_zip()
    try:
        files = []
        for path in sorted(source.rglob('*')):
            if path.is_symlink():
                raise PrivateBuildError('Unexpected symlink in the artifact data.')
            if path.is_file():
                files.append(path)
        if not files:
            raise PrivateBuildError('No files to package in the encrypted artifact.')
        # IPA is already a ZIP and a large RomFS should not be compressed again.
        # AES-256 is required rather than the legacy ZipCrypto format.
        with aes_zip.AESZipFile(destination, 'x', compression=aes_zip.ZIP_STORED,
                                encryption=aes_zip.WZ_AES, allowZip64=True) as archive:
            archive.setpassword(password)
            archive.setencryption(aes_zip.WZ_AES, nbits=256)
            for path in files:
                archive.write(path, path.relative_to(source).as_posix())
        with aes_zip.AESZipFile(destination) as archive:
            members = archive.infolist()
            if len(members) != len(files) or any(
                    not entry.flag_bits & 1 or entry.wz_aes_strength != 3 for entry in members):
                raise PrivateBuildError('Artifact ZIP validation failed: every file must use AES-256 encryption.')
    except PrivateBuildError:
        destination.unlink(missing_ok=True)
        raise
    except Exception:
        destination.unlink(missing_ok=True)
        raise PrivateBuildError('Failed to create a password-protected AES-256 artifact ZIP.') from None


def stage_encrypted_artifacts(profile, root, output, password):
    """Stage only encrypted ZIPs. Never publish the original game files."""
    output.mkdir(mode=0o700)
    try:
        ipa_dir, romfs_dir = output / 'artifacts', output / 'DeviceData'
        ipa_dir.mkdir()
        romfs_dir.mkdir()
        write_encrypted_zip(root / 'artifacts', ipa_dir / f'NX2Apple-{profile}-standalone-slim-unsigned-encrypted.zip', password)
        write_encrypted_zip(root / 'DeviceData', romfs_dir / f'NX2Apple-{profile}-romfs-encrypted.zip', password)
    except BaseException:
        shutil.rmtree(output)
        raise


def report_framework_failure(log_path, exc):
    """Emit fixed labels only. Tool errors, paths and raw log lines stay private."""
    with log_path.open('rb') as stream:
        stream.seek(max(0, os.fstat(stream.fileno()).st_size - 131072))
        tail = stream.read().lower()
    lines = [line.strip() for line in tail.splitlines() if line.strip()]
    final = lines[-1] if lines else b''
    categories = {
        'disk space': (b'no space left', b'not enough space', b'not enough disk', b'insufficient space',
                       b'insufficient disk', b'gib free', b'gb free'),
        'package selection or version': (b'no base game', b'no update', b'title id', b'build id mismatch', b'base game'),
        'missing build tool': (b'tools not found', b'command not found'),
        'missing file or executable': (b'no such file or directory',),
        'Metal toolchain': (b'allow-other-metal', b'metal compiler', b'metal toolchain'),
        'shader processing': (b'shader', b'spir-v', b'metallib'),
        'module processing': (b'rewrite', b'fixups', b'heap check', b'address regions'),
        'Xcode build': (b'xcodebuild', b'build failed', b'linker command failed'),
        'input validation': (b'key generation', b'decrypt', b'invalid nca', b'corrupt', b'extract.log', b'hactool'),
    }
    category = next((label for label, markers in categories.items()
                     if any(marker in final for marker in markers)), 'unclassified')
    if b"the profile's tables hold every file's shaders" in final:
        category = 'unreadable shader inputs'
    elif b'the shader split found no shaders' in final:
        category = 'zero shaders found'
    elif b'the split shader tables differ from game profile' in tail:
        category = 'shader reference mismatch'
        for line in lines:
            match = re.fullmatch(rb'(shader_map\.tsv|shader_facts\.tsv|shader_pairs\.tsv): ([0-9,]+) row\(s\) only in the profile, ([0-9,]+) only in the split', line)
            if match:
                table, reference, generated = (part.decode('ascii') for part in match.groups())
                print(f'Shader comparison: {table}, reference-only={reference}, generated-only={generated}', flush=True)
    if category == 'missing file or executable':
        for table in (b'shader_map.tsv', b'shader_facts.tsv', b'shader_pairs.tsv'):
            if final.rstrip(b"'\": ").endswith(b'/' + table):
                category = 'missing shader table ' + table.decode('ascii')
                break
    stages = (b'build id lookup', b'decompress nsz', b'survey: code modules', b'heap check',
              b'address regions', b'shader split', b'ue shader decode', b'ios shaders',
              b'pipeline prebuild', b'pipeline archive', b'prepare xcode', b'app build', b'ipa pack')
    stage = max(stages, key=tail.rfind)
    last_marker = stage.decode('ascii') if stage in tail else 'unavailable'
    free_mib = shutil.disk_usage(log_path.parent).free // (1024 ** 2)
    code = exc.returncode if isinstance(exc, subprocess.CalledProcessError) else 'n/a'
    print(f'Framework diagnostic: category={category}, last recognized marker={last_marker}, '
          f'exit={code}, runner free MiB={free_mib}', file=sys.stderr, flush=True)


def build(profile, work, output, urls, password):
    """Use the existing NSP-to-framework (and seed) pipeline, then archive the slim shell."""
    if not password:
        raise PrivateBuildError('An artifact password is required.')
    load_aes_zip()  # Fail before downloading anything if the dependency is missing.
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
        framework_log = work / 'framework.log'
        try:
            def compile_once():
                with framework_log.open('w') as log:
                    return ipa.compile_game_framework(profile, root, *inputs, '--package', 'v0', log=log)

            try:
                framework, manifest = compile_once()
            except subprocess.CalledProcessError:
                if os.environ.get('GITHUB_REF') != 'refs/heads/experiment/stray-100-a16':
                    raise
                with framework_log.open('rb') as log:
                    log.seek(max(0, os.fstat(log.fileno()).st_size - 131072))
                    if b'the split shader tables differ from game profile 010075101ef84000' not in log.read().lower():
                        raise
                from tools.stray_shader_cover import TITLE, checked_pairs
                game_dir = Path('dm/games') / TITLE
                pairs = checked_pairs(Path('stray-profile') / game_dir, root / 'work/shader/pkg.partial')
                target = ipa.ENGINE / game_dir / 'shader_pairs.tsv'
                if target.read_bytes() != (Path('stray-profile') / game_dir / target.name).read_bytes():
                    raise PrivateBuildError('Unexpected existing Stray pair reference.')
                # Only the temporary engine checkout receives the independently verified table.
                pending = target.with_suffix('.tmp')
                pending.write_bytes(b'# Stray v0 single-stage vertex padding pairs\n' + pairs)
                pending.replace(target)
                print('Verified Stray v0 pixel-input coverage. Rechecking all shader tables.', flush=True)
                framework, manifest = compile_once()
        except (OSError, ValueError, KeyError, StopIteration, subprocess.CalledProcessError) as exc:
            try:
                report_framework_failure(framework_log, exc)
            except OSError:
                print('Framework diagnostics unavailable.', file=sys.stderr)
            raise
        shutil.rmtree(work / 'inputs')
        if any((root / 'work' / 'aoc').glob('*.img')):
            raise PrivateBuildError('This single-image IPA build does not support add-on content.')
        image = matching_image(root / 'work', manifest)
        print('Preparing the matching RomFS image and standalone game identity...', flush=True)
        ipa.prepare_device_data(root, framework.parent, manifest, image, consume_image=True)
        # Keep the archive log on the runner too: Actions logs are public on
        # public repositories, and must not expose game or extracted data.
        with (work / 'shell.log').open('w') as log:
            path = ipa.archive_shell(profile, root, framework, standalone=True, log=log)
        check_slim_ipa(path, framework)
        # Free extracted versions, seeds, Xcode archives and staging copies
        # before encryption needs space for the two final ZIP files.
        for item in root.iterdir():
            if item.name not in ('artifacts', 'DeviceData'):
                if item.is_dir() and not item.is_symlink():
                    shutil.rmtree(item)
                else:
                    item.unlink()
        print('Encrypting the two separate artifact ZIPs...', flush=True)
        stage_encrypted_artifacts(profile, root, output, password)
        print('Build complete: AES-256 encrypted slim IPA and separate RomFS ZIPs.', flush=True)
    finally:
        shutil.rmtree(work)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-artifact-password', action='store_true',
                        help='validate the password configuration before installing build tools')
    parser.add_argument('--profile', choices=ipa.PROFILES)
    parser.add_argument('--work', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    # Do not propagate source URLs or the ZIP password to build tools or logs.
    urls = {name: os.environ.pop(name, '') for name in SECRET_NAMES}
    try:
        require_dispatch()
        password = read_artifact_password()
        if args.check_artifact_password:
            print('Artifact password configured. Game outputs will be protected with AES-256.')
            return 0
        if args.profile is None or args.work is None or args.output is None:
            parser.error('--profile, --work and --output are required for building')
        if not urls['GAME_URL']:
            raise PrivateBuildError('GAME_URL is required for the game build.')
        runner_temp = Path(os.environ['RUNNER_TEMP']).resolve()
        work, output = args.work.resolve(), args.output.resolve()
        if (any(p == runner_temp or not p.is_relative_to(runner_temp) or p.is_relative_to(ipa.ROOT)
                for p in (work, output)) or work.is_relative_to(output) or output.is_relative_to(work)):
            raise PrivateBuildError('Use separate work/output directories under RUNNER_TEMP, outside the checkout.')
        os.umask(0o077)
        ipa.require_tools()
        build(args.profile, work, output, urls, password)
        return 0
    except (PrivateBuildError, ipa.StandaloneIdentityError) as exc:
        print(f'Game build failed: {exc}', file=sys.stderr)
    except (OSError, ValueError, KeyError, StopIteration, subprocess.CalledProcessError, zipfile.BadZipFile):
        # Do not emit arbitrary errors from tools processing the private inputs.
        print('Game build failed. Check the reported stage, configured inputs, and available runner disk space.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
