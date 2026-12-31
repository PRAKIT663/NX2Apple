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


def allocator(root):
    """Unreal's allocator of Mortal Kombat 1: a table with the name getter in slot 24, which the engine has no layout for, so the game kept its own and stood still on an iPad (alloc.py).
    What each function does was read from the game's code (check run 52987227208 of 2026-12-31), by its arguments, its results and the functions it calls:
      3 Malloc(size, align), 5 TryMalloc (jumps to 3), 6 Realloc, 7 TryRealloc (jumps to 6), 8 Free, 10 QuantizeSize, 11 GetAllocationSize, 14 Trim(bool), 15 / 16 / 17 the thread caches,
      18-19 empty, 21 DumpAllocatorStats, 22 / 23 always true, 24 the name.
    It is Hogwarts Legacy's 4.27 table (getter 23) with two functions more and one cache function less:
      4 (size, align) -> a block, through Malloc's slow path. The host gives a zeroed block of the same heap, which holds whether or not the caller counts on zeroes
      9 (one pointer), after Free as 4 is after Malloc, writing one word at the pointer as Free does for a freed small block. The host frees it only when it is the start of a block of the heap,
        and says so in the log when it is not: then the reading was wrong, and nothing is written
      12 / 13 a question and a value for a block, false in Hogwarts Legacy's allocator and true here. The guest's 13 looks the block up in pools that do not exist now, so both answer false"""
    s = Source(Path(root) / 'dm/tools/ue_malloc.py')
    s.swap("26: 'Unreal Engine 5.5 / 5.6'}", "26: 'Unreal Engine 5.5 / 5.6', 24: 'Mortal Kombat 1'}"); s.save()
    s = Source(Path(root) / 'dm/host/hle_uemalloc.c')
    s.swap('UE4_24, UE4_27_ASYNC_TRIM };', 'UE4_24, UE4_27_ASYNC_TRIM, MK1 };')
    s.after("    [UE4_27_ASYNC_TRIM] = { 23, 25, 3, 4, 5, 6, 7, 8, 9, { 12, 13, 16 }, { 14, 15 } },\n",
            "    [MK1] = { 24, 26, 3, 5, 6, 7, 8, 10, 11, { 14, 15, 16 }, { 17, 21 } },   // and slots 4, 9, 12, 13 (fill)\n")
    s.after("static void m_Nothing(void *self) { (void)self; }   // TLS cache setup/mark calls and DumpAllocatorStats\n", MK1_SLOTS)
    s.after("slots[k_lay[L].nothing[s]] = (void *)m_Nothing;\n",
            "    if (L == MK1) { slots[4] = (void *)mk1_Malloc; slots[9] = (void *)mk1_Free; slots[12] = (void *)mk1_No; slots[13] = (void *)mk1_NoValue; }\n")
    s.save()


MK1_SLOTS = """// Mortal Kombat 1's own slots (tools/mk1/engine.py says how each was read)
static void *mk1_Malloc(void *self, size_t n, uint32_t a) { void *p = m_Malloc(self, n, a); memset(p, 0, n); return p; }
static void mk1_Free(void *self, void *p) {
    if (p && !malloc_size(p)) { static _Atomic int once; if (!atomic_exchange(&once, 1)) LOG("[RED] Unreal heap: slot 9 got %p, which is no block of the heap; left alone", p); return; }
    m_Free(self, p);
}
static bool mk1_No(void *self) { (void)self; return false; }
static bool mk1_NoValue(void *self, void *p, uint64_t *out) { (void)self; (void)p; if (out) *out = 0; return false; }
"""


if __name__ == '__main__': split(sys.argv[1]); allocator(sys.argv[1]); print("The shader split leaves out Unreal data containers, and the host has the layout of the game's allocator.")
