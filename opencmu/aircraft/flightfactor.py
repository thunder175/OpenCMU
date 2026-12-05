"""Load the installed, unmodified stock FlightFactor script."""
import importlib.util
import sys
import os
from pathlib import Path
STOCK_SCRIPT = Path(os.environ.get("OPENCMU_MF_SCRIPT_DIR", str(Path(__file__).resolve().parents[2]))) / "flightfactor_75_76.py"
if not STOCK_SCRIPT.is_file():
    raise FileNotFoundError(
        f"OpenCMU requires the original FlightFactor script at: {STOCK_SCRIPT}"
    )
_spec = importlib.util.spec_from_file_location("flightfactor_75_76", STOCK_SCRIPT)
if _spec is None or _spec.loader is None:
    raise ImportError(f"Unable to load FlightFactor script: {STOCK_SCRIPT}")
ff = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ff
_spec.loader.exec_module(ff)

