"""Reject unexpected contents before publishing the empty shell."""
from pathlib import Path
import plistlib
import sys
from zipfile import ZipFile


def check(folder):
    ipa, = folder.glob('*-shell-only-unsigned.ipa')
    app = 'Payload/DmShell.app/'
    with ZipFile(ipa) as archive:
        entries = archive.namelist()
        info = plistlib.loads(archive.read(app + 'Info.plist'))
        if not (info.get('UIFileSharingEnabled') and info.get('LSSupportsOpeningDocumentsInPlace')):
            raise ValueError('Missing Files permissions')
        if b'NXButtonPreview' not in archive.read(app + 'DmShell'):
            raise ValueError('Missing preview in shell binary')
        for name in entries:
            path = name.lower()
            if (path.endswith(('.nsp', '.nsz', '.xci', '.nca', '.keys', '.img', '.manifest.json'))
                    or '/romfs/' in path or '/frameworks/dmgame' in path):
                raise ValueError('Unexpected game data in shell')
    print(f'Checked {ipa.name}, {ipa.stat().st_size:,} bytes')


if __name__ == '__main__':
    check(Path(sys.argv[1]))
