"""Verify Stray v0's single-stage vertex padding from its pinned shader inventory."""
from collections import defaultdict
import csv
import hashlib
import io
from pathlib import Path
import struct


TITLE = '010075101EF84000'
MAP_BLOB = '9c3ce08fa64c0364cdfa04bcae4bdc8d317016ee'


def require(condition):
    if not condition:
        raise ValueError('Stray v0 shader coverage could not be verified.')


def data_rows(path):
    return [row for row in path.read_bytes().splitlines() if not row.startswith(b'#')]


def inventory(data):
    git_header = f'blob {len(data)}\0'.encode()
    require(hashlib.sha1(git_header + data).hexdigest() == MAP_BLOB)
    lines = (line for line in io.StringIO(data.decode()) if not line.startswith('#'))
    packages = defaultdict(list)
    vertices = set()
    for row in csv.DictReader(lines, delimiter='\t'):
        name, index, stage, key, source = (row[field] for field in
            ('package', 'index', 'stage', 'dm_ctl_sha16', 'source'))
        require(Path(name).name == name and int(index) == len(packages[name]))
        packages[name].append((stage, key))
        if stage == 'vertex':
            require(('#UE' in source or '#RAW@' in source) and '#var' not in source)
            vertices.add(key)
    require(len(vertices) == 2317)
    return packages, vertices


def pixel_mask(stream, expected_key):
    header = stream.read(0x38)
    require(len(header) == 0x38 and header[:8] == b'BTCDBTCD')
    require(header[8:16].hex() == expected_key)
    control_size, code_size = struct.unpack_from('<II', header, 0x28)
    require(0x760 <= control_size <= 2**24 and 0x68 <= code_size <= 2**26)
    code, control = stream.read(code_size), stream.read(control_size)
    require(len(code) == code_size and len(control) == control_size)
    require(control[:4] == bytes.fromhex('34127698') and control[4:8] != bytes.fromhex('c9000000'))
    declared = int.from_bytes(control[0x20:0x24], 'little')
    hashed_length = declared if 0x760 <= declared < 0x880 else 0x880
    require(len(control) >= hashed_length)
    require(hashlib.sha256(control[:hashed_length] + code).hexdigest()[:16] == expected_key)
    # The 32 generic inputs have one byte each in Maxwell's shader program header.
    return sum(1 << i for i, field in enumerate(code[0x48:0x68]) if field)


def checked_pairs(reference, partial):
    # Require the map and facts from this run to agree with the independent profile.
    for name in ('shader_map.tsv', 'shader_facts.tsv'):
        require(data_rows(reference / name) == data_rows(partial / 'tables' / name))
    require(data_rows(reference / 'shader_pairs.tsv') == [])
    packages, vertices = inventory((reference / 'shader_map.tsv').read_bytes())
    masks = {}
    union = 0
    for name, records in packages.items():
        if records[0][0] != 'pixel':
            continue
        with (partial / 'pkg' / name).open('rb') as stream:
            for stage, key in records:
                require(stage == 'pixel' and key not in masks)
                masks[key] = pixel_mask(stream, key)
                union |= masks[key]
            require(not stream.read(1))
    require(len(masks) == 7752 and union)
    # This base profile uses one cover. Verify it spans every input, then apply the
    # renderer's lexical tie-break among equally complete pixel shaders.
    complete = [key for key, mask in masks.items() if mask == union]
    require(complete)
    pixel = min(complete)
    pairs = [f'{vertex}\t{pixel}'.encode() for vertex in sorted(vertices)]
    require(pairs == data_rows(partial / 'tables/shader_pairs.tsv'))
    return b'\n'.join(pairs) + b'\n'
