"""Import/export only airline profile data on the local filesystem."""
import argparse
import json
from pathlib import Path
import sys

# Support direct invocation from source and from the flat deployment bundle.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from opencmu.core.configuration import save_airline, settings_snapshot
from opencmu.services.airline import AirlineProfile
from opencmu.services.airline_portable import decode_profile, encode_profile


def transfer(operation, root, path):
    snapshot, settings = settings_snapshot(root)
    if operation == 'import':
        with path.open(encoding='utf-8-sig') as stream:
            raw = stream.read(16385)
        if len(raw) > 16384:
            raise ValueError('Airline profile exceeds file size limit')
        airline = decode_profile(json.loads(raw))
        save_airline(root, snapshot, airline)
    else:
        airline = settings.get('airline', {'preset': 'generic'})
        if not isinstance(airline, dict):
            raise ValueError('Check airline configuration')
        # Normalize accepted legacy spellings before exporting strict schema values.
        from dataclasses import asdict
        values = asdict(AirlineProfile.from_settings({'airline': airline}))
        values['services'] = list(values['services'])
        output = encode_profile(values)
        with path.open('x', encoding='utf-8') as stream:
            stream.write(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['import', 'export'])
    parser.add_argument('file', type=Path)
    parser.add_argument('--settings-dir', type=Path, required=True,
                        help='Directory containing the local config.json. Close OpenCMU before import.')
    args = parser.parse_args()
    try:
        transfer(args.operation, args.settings_dir, args.file)
    except (OSError, ValueError) as error:
        parser.exit(1, f'Airline profile {args.operation} failed: {error}\n')
    if args.operation == 'import':
        print('Airline profile saved. Restart OpenCMU to apply it.')


if __name__ == '__main__':
    main()
