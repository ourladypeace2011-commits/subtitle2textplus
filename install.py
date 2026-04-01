"""
Installer — copies Subtitle2TextPlus into DaVinci Resolve's script directory.
Run: python install.py
"""

import os
import platform
import shutil
from pathlib import Path

IS_WIN = platform.system() == 'Windows'
IS_MAC = platform.system() == 'Darwin'

SCRIPT_DIR = Path(__file__).parent


def get_resolve_scripts_path() -> Path:
    if IS_WIN:
        base = Path(os.environ.get('APPDATA', ''))
        return base / 'Blackmagic Design' / 'DaVinci Resolve' / 'Support' / 'Fusion' / 'Scripts' / 'Edit'
    elif IS_MAC:
        base = Path.home() / 'Library' / 'Application Support'
        return base / 'Blackmagic Design' / 'DaVinci Resolve' / 'Fusion' / 'Scripts' / 'Edit'
    else:
        base = Path.home() / '.local' / 'share'
        return base / 'DaVinciResolve' / 'Fusion' / 'Scripts' / 'Edit'


def install():
    target_dir = get_resolve_scripts_path() / 'Subtitle2TextPlus'
    target_dir.mkdir(parents=True, exist_ok=True)

    # Copy main script
    src = SCRIPT_DIR / 'subtitle2textplus.py'
    dst = target_dir / 'subtitle2textplus.py'
    shutil.copy2(src, dst)
    print(f'  Copied → {dst}')

    # Create launcher script (what Resolve calls)
    launcher = target_dir.parent / 'Subtitle2TextPlus.py'
    launcher.write_text(
        'import sys\n'
        f'sys.path.insert(0, r"{target_dir}")\n'
        'from subtitle2textplus import run\n'
        'run(fusion)\n',
        encoding='utf-8',
    )
    print(f'  Launcher → {launcher}')

    print()
    print('Done! Open DaVinci Resolve →')
    print('  Workspace → Scripts → Edit → Subtitle2TextPlus')


if __name__ == '__main__':
    print('=== Subtitle2TextPlus Installer ===')
    print()

    resolve_path = get_resolve_scripts_path()
    print(f'Target: {resolve_path}')
    print()

    reply = input('Install? [Y/n] ').strip().lower()
    if reply in ('', 'y', 'yes'):
        install()
    else:
        print('Cancelled.')
