#!/usr/bin/env python3
"""Generate per-game app icons, or keep the library icon on device-only runners."""
import json
from pathlib import Path
import subprocess
import sys


def has_ios_runtime():
    try:
        result = subprocess.run(
            ['xcrun', 'simctl', 'list', 'runtimes', '--json'],
            capture_output=True, text=True, timeout=15, check=False,
        )
        if result.returncode:
            return False
        return any(
            runtime.get('isAvailable') is True
            and runtime.get('identifier', '').startswith('com.apple.CoreSimulator.SimRuntime.iOS-')
            for runtime in json.loads(result.stdout).get('runtimes', [])
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


DEVICE_ICONS = {
    'AppIcon60x60@2x.png': 120, 'AppIcon60x60@3x.png': 180,
    'AppIcon76x76@2x.png': 152, 'AppIcon83.5x83.5@2x.png': 167,
}
GAME_ICONS = {
    **DEVICE_ICONS,
    'AppIcon20x20@1x.png': 20, 'AppIcon20x20@2x.png': 40, 'AppIcon20x20@3x.png': 60,
    'AppIcon29x29@1x.png': 29, 'AppIcon29x29@2x.png': 58, 'AppIcon29x29@3x.png': 87,
    'AppIcon40x40@1x.png': 40, 'AppIcon40x40@2x.png': 80, 'AppIcon40x40@3x.png': 120,
}
PHONE_ICON_NAMES = ('AppIcon20x20', 'AppIcon29x29', 'AppIcon40x40', 'AppIcon60x60')
IPAD_ICON_NAMES = (*PHONE_ICON_NAMES, 'AppIcon76x76', 'AppIcon83.5x83.5')


def generate_game_icons(source, gen):
    """Produce an opaque square from the framework's extracted PNG or JPEG, never the library icon."""
    from PIL import Image, ImageOps

    # Control metadata should contain a small, single-frame icon.
    with Image.open(source, formats=('PNG', 'JPEG')) as image:
        if max(image.size) > 4096 or getattr(image, 'n_frames', 1) != 1:
            raise ValueError('Expected a single game icon no larger than 4096 pixels per side')
        rgba = ImageOps.exif_transpose(image).convert('RGBA')
        artwork = ImageOps.contain(rgba, (1024, 1024), method=Image.Resampling.LANCZOS)
        opaque = Image.new('RGB', (1024, 1024), '#202020')
        offset = ((1024 - artwork.width) // 2, (1024 - artwork.height) // 2)
        opaque.paste(artwork, offset, mask=artwork.getchannel('A'))

    catalog = gen / 'Assets.xcassets'
    catalog.mkdir(parents=True, exist_ok=True)
    (catalog / 'Contents.json').write_text(json.dumps({'info': {'author': 'xcode', 'version': 1}}))
    iconset = catalog / 'AppIcon.appiconset'
    iconset.mkdir(exist_ok=True)
    opaque.save(iconset / 'AppIcon1024.png')
    (iconset / 'Contents.json').write_text(json.dumps({
        'images': [{'filename': 'AppIcon1024.png', 'idiom': 'universal', 'platform': 'ios', 'size': '1024x1024'}],
        'info': {'author': 'xcode', 'version': 1},
    }, indent=2) + '\n')
    icons = gen / 'LegacyIcons'
    icons.mkdir(exist_ok=True)
    for name, size in GAME_ICONS.items():
        opaque.resize((size, size), Image.Resampling.LANCZOS).save(icons / name)


def prepare_icons(spec, package, game_icon=''):
    """The standalone always uses explicit PNGs so stock Icon Composer cannot override the game's artwork."""
    if not game_icon and has_ios_runtime():
        return False
    spec, package = Path(spec), Path(package)
    icons = spec.parent / 'Gen' / 'LegacyIcons'
    if game_icon:
        generate_game_icons(Path(game_icon), spec.parent / 'Gen')
    else:
        icons.mkdir(parents=True, exist_ok=True)
        for name, size in DEVICE_ICONS.items():
            subprocess.run(
                ['/usr/bin/sips', '-z', str(size), str(size), str(package / 'AppIcon.png'), '--out', str(icons / name)],
                stdout=subprocess.DEVNULL, check=True,
            )
    phone = ', '.join(PHONE_ICON_NAMES) if game_icon else 'AppIcon60x60'
    ipad = ', '.join(IPAD_ICON_NAMES) if game_icon else 'AppIcon60x60, AppIcon76x76, AppIcon83.5x83.5'
    lines = []
    for line in spec.read_text().splitlines():
        stripped = line.lstrip()
        indent = line[:len(line) - len(stripped)]
        if stripped.startswith('- path: Gen/Assets.xcassets') or stripped.startswith('ASSETCATALOG_COMPILER_APPICON_NAME:'):
            continue
        if stripped.startswith('- path: ${DM_SHELL_PACKAGE}/AppIcon.icon'):
            lines.extend([indent + '- path: Gen/LegacyIcons', indent + '  buildPhase: resources'])
            continue
        lines.append(line)
        if game_icon and stripped.startswith('PRODUCT_BUNDLE_IDENTIFIER:'):
            # Preserve the generated standalone PNGs byte-for-byte for archive validation.
            lines.append(indent + 'COMPRESS_PNG_FILES: NO')
        if stripped.startswith('CFBundleDisplayName:'):
            lines.extend([
                indent + 'CFBundleIcons:',
                indent + '  CFBundlePrimaryIcon:',
                indent + f'    CFBundleIconFiles: [{phone}]',
                indent + 'CFBundleIcons~ipad:',
                indent + '  CFBundlePrimaryIcon:',
                indent + f'    CFBundleIconFiles: [{ipad}]',
            ])
    spec.write_text('\n'.join(lines) + '\n')
    return True


if __name__ == '__main__':
    if prepare_icons(*sys.argv[1:]):
        print('shell: using explicit game PNG icons' if len(sys.argv) > 3 and sys.argv[3]
              else 'shell: no iOS Simulator runtime, using the static app icon')
