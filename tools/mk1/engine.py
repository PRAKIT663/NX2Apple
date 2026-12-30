"""engine.py <engine>: what the packer's tools need for a game of this size on a hosted Mac with 7 GB of memory. The output is the same.

The shader split reads every file it has no reader for whole. Mortal Kombat 1 keeps its data in one .ucas file of some 38 GB, and reading that ends the machine. Its shaders are not there to find:
Unreal keeps them in the shader code archives of the pak, which the packer decodes before the split. So a container beside such a pak is left out, and the split says so."""
import sys
from pathlib import Path
from app import Source


def split(root):
    s = Source(Path(root) / 'dm/gfx/tools/shader_split.py')
    s.swap("and p not in ea_paths and p not in pkas]\n    return big, files\n", """and p not in ea_paths and p not in pkas]
    # MK1: the data containers of a pak whose shaders are in decoded shader code archives (ue_shaders) hold compressed blocks only; one is larger than the memory
    decoded = {os.path.abspath(r) for r in romfs_v if os.path.isdir(d := os.environ.get('DM_UE_SHADERS') or os.path.join(os.path.dirname(os.path.abspath(r)), 'ue_shaders')) and any(n.endswith('.ushaderbytecode') for n in os.listdir(d))}
    skip = {p for p, _ in files if p.lower().endswith('.ucas') and any(os.path.abspath(p).startswith(r + os.sep) for r in decoded)}
    for p in sorted(skip): print(f'left out of the scan: {os.path.basename(p)}, {os.path.getsize(p) / 1e9:.1f} GB, a data container; its shaders are in the decoded archives', flush=True)
    return big, [(p, r) for p, r in files if p not in skip]
""")
    s.save()


if __name__ == '__main__': split(sys.argv[1]); print('The shader split leaves out Unreal data containers.')
