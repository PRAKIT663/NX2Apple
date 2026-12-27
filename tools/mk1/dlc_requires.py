#!/usr/bin/env python3
"""dlc_requires.py <engine> <folder>: a second nx_extract in <folder>, which also prints, for each DLC, the game it belongs to and the update it needs (the required application version
in its .cnmt). The engine's own nx_extract and its sources are not changed. Needs the .NET SDK 10. Run the result with: dotnet <folder>/out/nx_extract.dll <keys> --contents <package>..."""
import shutil, subprocess, sys
from pathlib import Path

OLD = 'yield return new Cnmt(f.Release().AsStream());'
NEW = '''var raw = new System.IO.MemoryStream(); f.Release().AsStream().CopyTo(raw); byte[] b = raw.ToArray();
                // PackagedContentMetaHeader (0x20 bytes, type at 0xC: 0x82 = AddOnContent), then the application ID and the required application version
                if (b.Length >= 0x2C && b[0xC] == 0x82) Console.WriteLine($"requires {BitConverter.ToUInt64(b, 0):x16} {BitConverter.ToUInt64(b, 0x20):x16} {BitConverter.ToUInt32(b, 0x28)}");
                yield return new Cnmt(new System.IO.MemoryStream(b));'''


def prepare(engine, folder):
    src = Path(engine) / 'dm/tools/nx_extract'; dst = Path(folder) / 'src'; shutil.rmtree(dst, ignore_errors=True); dst.mkdir(parents=True)
    text = (src / 'Program.cs').read_text(encoding='utf-8')
    if text.count(OLD) != 1: raise SystemExit('nx_extract has changed: the line that reads a .cnmt is not where it was')
    (dst / 'Program.cs').write_text(text.replace(OLD, NEW), encoding='utf-8'); shutil.copyfile(src / 'nx_extract.csproj', dst / 'nx_extract.csproj')
    return dst


if __name__ == '__main__':
    dst = prepare(sys.argv[1], sys.argv[2]); out = Path(sys.argv[2]) / 'out'
    r = subprocess.run(['dotnet', 'build', str(dst / 'nx_extract.csproj'), '-c', 'Release', '-p:PublishAot=false', '-nologo', '-v', 'quiet', '-o', str(out)], capture_output=True, text=True)
    if r.returncode or not (out / 'nx_extract.dll').is_file(): print((r.stdout + r.stderr)[-2000:]); raise SystemExit(1)
