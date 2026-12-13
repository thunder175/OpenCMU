"""Command-line access to OpenCMU installation maintenance."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from opencmu.services.integration import registered_xplane, repair_installation, rollback_installation, verify_installation


def main():
    local = Path(os.environ.get('LOCALAPPDATA', Path.home()))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('verify', 'repair', 'rollback'))
    parser.add_argument('--mobiflight', type=Path, default=local / 'MobiFlight' / 'MobiFlight Connector')
    parser.add_argument('--xplane', type=Path, default=registered_xplane(local))
    parser.add_argument('--settings-dir', type=Path, default=local / 'OpenCMU')
    parser.add_argument('--backup', type=Path)
    args = parser.parse_args()
    if args.xplane is None:
        parser.error('Specify the X-Plane installation with --xplane')
    roots = args.mobiflight, args.xplane, args.settings_dir
    try:
        if args.action == 'verify':
            for label, status in verify_installation(*roots):
                print(label, status)
        elif args.action == 'repair':
            backup = repair_installation(*roots)
            print(f'Backup {backup}' if backup else 'Associations already configured')
        elif args.backup is None:
            parser.error('Provide the repair backup with --backup')
        else:
            rollback_installation(*roots, args.backup)
            print('Original associations restored')
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
