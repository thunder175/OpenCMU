"""MobiFlight entry point. Package lives outside the recursive Scripts scan."""
import asyncio
import os
import sys
from pathlib import Path


def main():
    script_dir = Path(__file__).resolve().parent
    root = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'OpenCMU' / 'runtime'
    if not (root / 'opencmu' / '__init__.py').is_file():
        raise SystemExit(f'OpenCMU runtime missing: {root / "opencmu"}. See README.txt.')
    os.environ['OPENCMU_MF_SCRIPT_DIR'] = str(script_dir)
    sys.path.insert(0, str(root))
    from opencmu.interfaces.mobiflight import main as run
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
