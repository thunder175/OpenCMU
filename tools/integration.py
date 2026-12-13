"""Verify OpenCMU integration and repair the two supported MobiFlight associations."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile

PLANES = ('boeing 757', 'boeing 767')
STOCK = 'flightfactor_75_76.py'
OPENCMU = 'flightfactor_75_76_opencmu.py'
MAX_CONFIG = 1024 * 1024


def mappings(path):
    with path.open('rb') as stream:
        raw = stream.read(MAX_CONFIG + 1)
    if len(raw) > MAX_CONFIG:
        raise ValueError('Mapping file exceeds size limit')
    data = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(data, dict) or not isinstance(data.get('Mappings'), list):
        raise ValueError('Unsupported MobiFlight mapping schema')
    selected = {}
    for plane in PLANES:
        matches = [row for row in data['Mappings'] if isinstance(row, dict)
                   and str(row.get('AircraftMatchPattern', '')).strip().lower() == plane]
        if len(matches) != 1 or matches[0].get('ScriptName') not in (STOCK, OPENCMU):
            raise ValueError(f'Unknown or ambiguous {plane} association')
        selected[plane] = matches[0]
    return raw, data, selected


def atomic(path, data):
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def paths(mobiflight, xplane, settings):
    scripts = mobiflight / 'Scripts'
    return {
        'MobiFlight associations': scripts / 'ScriptMappings.json',
        'Stock FlightFactor adapter': scripts / 'Winwing' / STOCK,
        'OpenCMU FlightFactor adapter': scripts / 'Winwing' / OPENCMU,
        'OpenCMU Python runtime': settings / 'runtime' / 'opencmu' / 'interfaces' / 'mobiflight.py',
        'X-Plane 12 executable': xplane / 'X-Plane.exe',
        'FlyWithLua OpenCMU': xplane / 'Resources' / 'plugins' / 'FlyWithLua' / 'Scripts' / 'OpenCMU.lua',
    }


def repair(path, backup_dir):
    original, config, selected = mappings(path)
    if all(row['ScriptName'] == OPENCMU for row in selected.values()):
        return None
    for row in selected.values():
        row['ScriptName'] = OPENCMU
    updated = (json.dumps(config, ensure_ascii=False, indent=2) + '\n').encode()
    backup_dir.mkdir(parents=True, exist_ok=True)
    digest = sha256(updated).hexdigest()
    with tempfile.NamedTemporaryFile(prefix='mobiflight-', suffix=f'-{digest}.json',
                                     dir=backup_dir, delete=False) as stream:
        stream.write(original)
        stream.flush()
        os.fsync(stream.fileno())
        backup = Path(stream.name)
    if path.read_bytes() != original:
        raise ValueError('MobiFlight mappings changed during inspection')
    atomic(path, updated)
    return backup


def rollback(path, backup):
    expected = backup.stem.rsplit('-', 1)[-1]
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError('Mappings changed since repair')
    original, _, _ = mappings(backup)
    atomic(path, original)


def require_stopped():
    if os.name != 'nt':
        raise ValueError('Repair and rollback require Windows')
    listing = subprocess.check_output(['tasklist', '/FO', 'CSV', '/NH'], text=True, timeout=10).lower()
    if any(name in listing for name in ('x-plane.exe', 'mfconnector.exe', 'mobiflight connector.exe',
                                        'mobiflightconnector.exe')):
        raise ValueError('Close X-Plane and MobiFlight before repair')


def registered_xplane(base):
    try:
        entries = (base.parent / 'Roaming' / 'x-plane_install_12.txt').read_text(encoding='utf-8-sig').splitlines()
    except OSError:
        return None
    candidates = [Path(entry.strip()) for entry in entries if entry.strip() and
                  (Path(entry.strip()) / 'X-Plane.exe').is_file()]
    return candidates[0] if len(candidates) == 1 else None


def packaged_components():
    root = Path(__file__).resolve().parents[1]
    return {
        'OpenCMU FlightFactor adapter': (root / OPENCMU, root / 'hardware' / 'mobiflight' / OPENCMU),
        'OpenCMU Python runtime': (root / 'opencmu' / 'interfaces' / 'mobiflight.py',),
        'FlyWithLua OpenCMU': (root / 'OpenCMU.lua', root / 'hardware' / 'flywithlua' / 'OpenCMU.lua'),
    }


def component_status(label, path, references):
    if not path.is_file():
        return 'MISSING'
    reference = next((candidate for candidate in references.get(label, ()) if candidate.is_file()), None)
    return 'DIFFERS FROM PACKAGE' if reference and path.read_bytes() != reference.read_bytes() else 'FOUND'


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
    files = paths(args.mobiflight, args.xplane, args.settings_dir)
    target = files['MobiFlight associations']
    try:
        if args.action == 'verify':
            references = packaged_components()
            for label, path in files.items():
                print(label, component_status(label, path, references))
            _, _, selected = mappings(target)
            for plane, row in selected.items():
                print(plane, row['ScriptName'])
        else:
            require_stopped()
            if args.action == 'repair':
                if not all(path.is_file() for path in files.values()):
                    raise ValueError('Run verify and install missing components before repair')
                backup = repair(target, args.settings_dir / 'integration_backups')
                print(f'Backup {backup}' if backup else 'Associations already configured')
            elif args.backup is None:
                parser.error('Provide the repair backup with --backup')
            else:
                rollback(target, args.backup)
                print('Original associations restored')
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
