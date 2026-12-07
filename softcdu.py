"""OpenCMU SoftCDU launcher: standalone or shared hardware runtime."""
import os
import sys
from pathlib import Path


def main():
    if sys.version_info < (3, 11):
        raise SystemExit('OpenCMU needs Python 3.11 or newer.')
    here = Path(__file__).resolve().parent
    local = Path(os.environ.get('LOCALAPPDATA', str(Path.home())))
    candidates = (here, local / 'OpenCMU' / 'runtime')
    for root in candidates:
        if (root / 'opencmu' / '__init__.py').is_file():
            sys.path.insert(0, str(root))
            break
    else:
        raise SystemExit('OpenCMU package not found. Expected opencmu beside '
                         f'this launcher or in {candidates[1]}.')
    try:
        from opencmu.interfaces.softcdu import main as run
    except ModuleNotFoundError as error:
        if error.name in ('tkinter', '_tkinter'):
            raise SystemExit('OpenCMU needs Tkinter. Install or enable Tcl/Tk for your Python installation.') from None
        raise
    run()


if __name__ == '__main__':
    main()
