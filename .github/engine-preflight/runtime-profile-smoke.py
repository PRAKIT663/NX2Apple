"""Synthetic metadata-only check for the intermediate runtime-profile patch."""
from pathlib import Path
import subprocess
import sys
import tempfile


def main(engine):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        fixture = root / '0100000000000000'
        fixture.mkdir()
        values = {
            'title_id': '0100000000000000', 'program_id': '0100000000000000',
            'name': 'Synthetic Fixture', 'modules': 'main sdk',
            'romfs_marker': 'marker', 'mem_reserve': '0x100000000',
            'mem_alias': '0x10000000', 'mem_stack': '0x10000000',
            'app_pool': '0x10000000', 'core_preempt': 'on',
            'fps_target': '30',
        }
        (fixture / 'game.tsv').write_text(
            ''.join(f'{key}\t{value}\n' for key, value in values.items()))
        output = root / 'profile.tsv'
        subprocess.run([sys.executable, str(engine / 'dm/games/game.py'),
                        'profile', str(fixture), str(output)], check=True)
        rows = dict(line.split('\t', 1) for line in output.read_text().splitlines()
                    if line and not line.startswith('#'))
        expected = {'title_id': values['title_id'],
                    'program_id': '0x0100000000000000', 'name': values['name'],
                    'modules': values['modules'], 'core_preempt': '1',
                    'fps_target': '30', 'device_api': '0.0', 'shared_font': 'auto'}
        for key, value in expected.items():
            if rows.get(key) != value:
                raise AssertionError(f'{key}: expected {value!r}, got {rows.get(key)!r}')
        print('Synthetic runtime profile metadata smoke test passed.')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
