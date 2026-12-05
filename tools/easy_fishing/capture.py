"""Import an Easy Fishing iOS shader dump through the engine's --glslc-play input."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path, PurePosixPath
import re
import struct
import zipfile


def prepare(capture, destination):
    """Wrap captured control/code pairs in single-stage GLSLC containers; retain their exact bytes."""
    with zipfile.ZipFile(capture) as archive:
        parts = defaultdict(dict)
        total = 0
        for entry in archive.infolist():
            path = PurePosixPath(entry.filename)
            if entry.is_dir() or '__MACOSX' in path.parts or path.name.startswith('.'):
                continue
            if not re.fullmatch(r'[0-9a-f]{16}\.(ctl|code)', path.name):
                continue
            total += entry.file_size
            if total > 128 << 20 or entry.file_size > 16 << 20:
                raise ValueError('Shader capture exceeds the size limit.')
            if path.suffix in parts[path.stem]:
                raise ValueError('Duplicate shader capture member.')
            parts[path.stem][path.suffix] = entry
        if not parts:
            raise ValueError('No shader pairs in the capture.')
        destination.mkdir()
        for key, entries in sorted(parts.items()):
            if entries.keys() != {'.ctl', '.code'}:
                raise ValueError('Incomplete shader control/code pair.')
            ctl, code = (archive.read(entries[ext]) for ext in ('.ctl', '.code'))
            if (len(ctl) != 0x880 or ctl[:4] != bytes.fromhex('34127698')
                    or len(code) < 4 or code[:4] not in (bytes.fromhex('78563412'), bytes.fromhex('79563412'))
                    or sha256(ctl + code).hexdigest()[:16] != key):
                raise ValueError('Shader bytes do not match the Easy Fishing NVN1 capture format or key.')
            # One section per observed stage. A device dump records no stage pairing.
            header = bytearray(0x120)
            header[:4] = bytes.fromhex('91688619')
            size = len(ctl) + len(code)
            struct.pack_into('<I', header, 0x44, len(header) + size)
            struct.pack_into('<I', header, 0x4c, 1)
            struct.pack_into('<3I', header, 0x90, size, len(header), 0)
            struct.pack_into('<4I', header, 0xc0, 0, len(ctl), len(code), len(ctl))
            (destination / (key + '.glslc')).write_bytes(header + ctl + code)
    return set(parts)


def verify(framework, image, romfs_image, captured):
    """Check the final shader map and the Metal libraries inside the device image."""
    observed = set(Path(__file__).with_name('boot_shader_keys.txt').read_text().split())
    # These two keys first appeared after 115 seconds, after the shorter capture ended.
    late = {'c78b48f1bed80a09', '9e7b1b95dc986b8b'}
    required = (observed - late) | captured
    with (framework / 'dm/shader_map.tsv').open() as stream:
        mapped = {row.split('\t')[3] for row in stream if row.count('\t') >= 4 and not row.startswith('#')}
    info = romfs_image.inspect_msl(image)
    if not info['has_trailer'] or info['gfx_api'] != 'nvn':
        raise ValueError('Missing Easy Fishing NVN shader trailer.')
    valid = set()
    with image.open('rb') as stream:
        start = info['msl_offset']
        listing = romfs_image._validate_and_list_slice(stream, start, info['msl_size'], 'shader trailer')
        for key in mapped & (observed | captured):
            entry = listing.get(f"{info['chain']}/{key}_b.metallib")
            if entry is None:
                continue
            is_dir, offset, size = entry
            if not is_dir and size > 4:
                stream.seek(start + offset)
                if stream.read(4) == b'MTLB':
                    valid.add(key)
    if required - valid:
        raise ValueError(f'{len(required - valid)} required Easy Fishing shader libraries are absent.')
    print(f'Verified {len(valid & observed)}/{len(observed)} previously missing A16 shader keys in the map and device image.', flush=True)
