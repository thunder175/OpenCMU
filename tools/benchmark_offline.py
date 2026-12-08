"""Measure a checkout with synthetic CDU work only. Run with a display or Xvfb."""
import argparse
import asyncio
import json
from pathlib import Path
import platform
import resource
import subprocess
import sys
import tempfile
import time
import tracemalloc


def sloc(paths):
    return sum(sum(bool(line.strip()) and not line.lstrip().startswith(('#', '--'))
                   for line in path.read_text(encoding='utf-8-sig').splitlines()) for path in paths)


def elapsed_ms(action, repetitions, precision=3):
    start = time.perf_counter()
    for _ in range(repetitions):
        action()
    return round((time.perf_counter() - start) * 1000 / repetitions, precision)


def cpu_window(root, app, seconds, *, active):
    start = time.monotonic()
    cpu = time.process_time()
    next_key = start
    while time.monotonic() - start < seconds:
        now = time.monotonic()
        if active and now >= next_key:
            app.key(31 if not app.cdu.scratch else 71)
            next_key += .05
        root.update()
        time.sleep(.002)
    return round(100 * (time.process_time() - cpu) / (time.monotonic() - start), 2)


def measure(root, seconds, messages):
    sys.path.insert(0, str(root))
    start = time.perf_counter()
    import tkinter as tk

    from opencmu.interfaces.softcdu import Emulator
    from opencmu.services.hoppie import Link
    from opencmu.services.live_atc import LiveATC

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    with tempfile.TemporaryDirectory() as folder:
        window = tk.Tk()
        app = Emulator(window, loop, Path(folder))
        window.update()
        startup = (time.perf_counter() - start) * 1000
        app.mode(2)
        idle = cpu_window(window, app, seconds, active=False)
        active = cpu_window(window, app, seconds, active=True)
        render = elapsed_ms(app.session.render, 2000)
        key = elapsed_ms(lambda: app.session.key(31 if not app.cdu.scratch else 71), 2000, precision=6)
        draw = elapsed_ms(app.draw, 500)
        app.close()
        loop.close()

        link = Link(lambda: None, root=Path(folder))
        link.mode = 'live'
        link.active, link.status = 'BENCH42', 'LINK READY'
        atc = LiveATC.from_config(link, {'profile': 'live-sim'})
        atc.peer = atc.station = 'SIMA'
        atc.flight, atc.active, atc.state, atc.session_id = link.active, True, 'LOGON ACCEPTED', 1
        tracemalloc.start()
        before = tracemalloc.get_traced_memory()[0]
        for min_id in range(1, messages + 1):
            atc.receive('BENCH42', 'SIMA', f'/data2/{min_id}//NE/SYNTHETIC INFORMATION {min_id}')
            atc.mark_read(atc.messages[-1])
        growth, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        return dict(startup_ms=round(startup, 1), idle_cpu_percent=idle, active_cpu_percent=active,
                    cdu_render_ms=render, cdu_key_ms=key, tk_draw_ms=draw,
                    pc_rss_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    endurance_heap_growth_kib=round((growth - before) / 1024, 1),
                    endurance_heap_peak_kib=round(peak / 1024, 1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--seconds', type=float, default=3)
    parser.add_argument('--messages', type=int, default=10000)
    args = parser.parse_args()
    root = args.root.resolve()
    subprocess.run([sys.executable, 'tools/build_release.py'], cwd=root, check=True, stdout=subprocess.DEVNULL)
    archives = sorted((root / 'dist').glob('OpenCMU_*_alpha.zip'), key=lambda p: p.stat().st_mtime_ns)
    start = time.perf_counter()
    tests = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-q'],
                           cwd=root, capture_output=True, text=True)
    if tests.returncode:
        raise SystemExit(tests.stderr)
    tests_seconds = time.perf_counter() - start
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode().strip('\0').split('\0')
    groups = {directory: [root / path for path in tracked if path.startswith(directory + '/')]
              for directory in ('opencmu', 'hardware', 'tests', 'tools', 'docs')}
    metrics = {
        'os': platform.platform(), 'machine': platform.machine(), 'python': platform.python_version(),
        'phase_seconds': args.seconds, 'endurance_messages': args.messages,
        'production_python_sloc': sloc(groups['opencmu'] + [root / 'softcdu.py']),
        'hardware_python_lua_sloc': sloc(p for p in groups['hardware'] if p.suffix in ('.py', '.lua')),
        'test_and_fixture_sloc': sloc(groups['tests']),
        'tool_python_sloc': sloc(p for p in groups['tools'] if p.suffix == '.py'),
        'documentation_bytes': sum(p.stat().st_size for p in groups['docs'] if p.suffix in ('.md', '.txt'))
                              + sum((root / p).stat().st_size for p in tracked if '/' not in p and p.endswith('.md')),
        'dependencies': sloc([root / 'requirements.txt']),
        'deployment_zip_bytes': archives[-1].stat().st_size,
        'regression_seconds': round(tests_seconds, 2),
        'regression_summary': next((line for line in tests.stderr.splitlines() if line.startswith('Ran ')), ''),
    }
    metrics.update(measure(root, args.seconds, args.messages))
    print(json.dumps(metrics, indent=2))


if __name__ == '__main__':
    main()
