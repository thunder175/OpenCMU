import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

class DeploymentTest(unittest.TestCase):
    def test_external_runtime_and_stock_lookup(self):
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp:
            local = Path(temp)
            runtime = local / 'OpenCMU' / 'runtime'
            winwing = local / 'MobiFlight' / 'MobiFlight Connector' / 'Scripts' / 'Winwing'
            winwing.mkdir(parents=True)
            shutil.copytree(source / 'opencmu', runtime / 'opencmu', ignore=shutil.ignore_patterns('__pycache__'))
            launcher = winwing / 'flightfactor_75_76_opencmu.py'
            shutil.copy2(source / 'hardware' / 'mobiflight' / launcher.name, launcher)
            (winwing / 'flightfactor_75_76.py').write_text('MARKER = "stock found"\n')
            # Probe the actual launcher and stock loader, without opening simulator sockets.
            (runtime / 'opencmu' / 'interfaces' / 'mobiflight.py').write_text('from ..aircraft.flightfactor import ff\nfrom .. import __version__\nasync def main():\n    print(ff.MARKER, __version__)\n')
            names = [p.name for p in winwing.parent.rglob('*.py')]
            self.assertEqual(len(names), len(set(names)))
            env = dict(os.environ, LOCALAPPDATA=str(local))
            result = subprocess.run([sys.executable, str(launcher)], env=env, cwd=local, capture_output=True, text=True, check=True)
            self.assertIn(f"stock found {(source / 'VERSION').read_text().strip()}", result.stdout)
            shutil.rmtree(runtime)
            result = subprocess.run([sys.executable, str(launcher)], env=env, cwd=local, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('OpenCMU runtime missing', result.stderr)
