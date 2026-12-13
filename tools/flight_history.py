"""Inspect private completed-flight records by internal leg ID."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from opencmu.core.configuration import ROOT
from opencmu.services.flight_store import archived_flight, encode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--settings-dir', type=Path, default=ROOT)
    parser.add_argument('leg', nargs='?')
    args = parser.parse_args()
    if args.leg:
        try:
            print(encode(archived_flight(args.settings_dir, args.leg)).decode())
        except (ValueError, OSError, TypeError, KeyError) as error:
            parser.error(str(error))
    else:
        for path in sorted((args.settings_dir / 'flight_history').glob('*.json')):
            print(path.stem)


if __name__ == '__main__':
    main()
