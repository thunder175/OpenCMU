"""Measure telemetry overhead with local fixtures. Run under Xvfb on headless Linux."""
import argparse
import asyncio
import base64
from contextlib import asynccontextmanager
import json
from math import isclose
from pathlib import Path
import resource
from statistics import median, quantiles
import sys
import tempfile
import time
import tkinter as tk
import tracemalloc
from types import SimpleNamespace
from unittest.mock import patch

from opencmu.aircraft.xplane import XPlaneTelemetry
from opencmu.aircraft.xplane_mapping import NATIVE, mapping, normalize
from opencmu.interfaces.softcdu import Emulator
from opencmu.services.comms_journal import CommsJournal, CURRENT
from opencmu.services.telemetry.model import NullTelemetry, State
from tests.test_hardware_reliability import MockSocket, connected, mobiflight, running
from tools.benchmark_offline import cpu_window, elapsed_ms

RAW = {
    'aircraft_id': base64.b64encode(b'Aircraft/Sample/B763.acf\0').decode(),
    'icao_type': base64.b64encode(b'B763\0').decode(),
    'latitude_deg': 42.5, 'longitude_deg': -73.5, 'altitude_msl_ft': 10668,
    'ground_speed_kt': 234, 'true_airspeed_kt': 247, 'mach': .79,
    'on_ground': 0, 'parking_brake': 0, 'engine_running': [1, 1], 'engine_count': 2,
    'fuel_kg': 42000, 'gross_weight_kg': 145000, 'oat_c': -52,
    'wind_from_true_deg': 246, 'wind_speed_kt': 19, 'paused': 0, 'replay': 0,
    'utc_seconds': 44000, 'vertical_speed_fpm': 0, 'engine_fuel_flow_kgph': [.7, .7],
    'indicated_airspeed_kt': 259, 'pressure_altitude_ft': 35000, 'simulation_rate': 1,
    'flight_clock': 500, 'uptime': 1200,
}
IDS = {name: index for index, name in enumerate(RAW, 1)}
METADATA = [{'id': ident, 'name': NATIVE[name].name, 'value_type': NATIVE[name].wire_type}
            for name, ident in IDS.items()]


def no_exchange(*_):
    raise AssertionError('The telemetry benchmark is offline')


class FlightStream:
    def __init__(self, *, limit=None):
        self.limit = limit
        self.frames = self.subscriptions = self.discoveries = 0

    def discover(self):
        self.discoveries += 1
        return METADATA

    @asynccontextmanager
    async def connect(self, _url, **_options):
        yield self

    async def send(self, wire):
        message = json.loads(wire)
        assert message['type'] == 'dataref_subscribe_values'
        self.subscriptions += 1

    async def recv(self):
        if self.frames == self.limit:
            raise EOFError
        tick = self.frames
        self.frames += 1
        if self.limit is None:
            await asyncio.sleep(.1)
            tick /= 10
        else:
            # Virtual time advances without withholding the event loop from
            # transport timers, task cancellation or the journal writer.
            await asyncio.sleep(0)
        data = RAW if tick == 0 else {
            'uptime': 1200 + tick, 'flight_clock': 500 + tick, 'utc_seconds': (44000 + tick) % 86400,
            'latitude_deg': 42.5 + tick * .00001, 'fuel_kg': 42000 - tick * .45,
        }
        return json.dumps({'type': 'dataref_update_values', 'data': {IDS[k]: v for k, v in data.items()}})

    def provider(self, enabled):
        if enabled:
            return XPlaneTelemetry(lambda: None, lambda *a, **k: None,
                                   discover_refs=self.discover, connect=self.connect)
        return NullTelemetry()


def desktop(root, seconds, enabled):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    stream = FlightStream()
    start = time.perf_counter()
    window = tk.Tk()
    app = Emulator(window, loop, root, exchange=no_exchange, telemetry=stream.provider(enabled))
    try:
        window.update()
        startup = (time.perf_counter() - start) * 1000
        app.mode(2)
        idle, active = (cpu_window(window, app, seconds, active=busy) for busy in (False, True))
        render = elapsed_ms(app.session.render, 2000)
        key = elapsed_ms(lambda: app.session.key(31 if not app.cdu.scratch else 71), 2000, 6)
        draw = elapsed_ms(app.draw, 500)
        app.session.config()
        app.session.key(5)
        app.cdu.config.diagnostic_mode = True
        app.session.key(8)
        return dict(startup_ms=round(startup, 1), idle_cpu=idle, active_cpu=active, render_ms=render,
                    key_ms=key, draw_ms=draw, diagnostics_render_ms=elapsed_ms(app.session.render, 2000),
                    discovery_gets=stream.discoveries, subscriptions=stream.subscriptions, frames=stream.frames)
    finally:
        app.close()
        loop.run_until_complete(loop.shutdown_default_executor())
        loop.close()


async def captain(root, enabled):
    stream = FlightStream()
    provider = stream.provider(enabled)
    state = mobiflight.DisplayState(root=root, captain=True, telemetry=provider,
                                   journal=False, exchange=no_exchange)
    state.native = mobiflight.WAITING
    state.session.select(2)
    socket = MockSocket()
    device = SimpleNamespace(get_endpoint=lambda: 'offline')
    tasks = [mobiflight.send_display(device, state)]
    if enabled:
        tasks.append(provider.run())
    times = []
    with patch.object(mobiflight.websockets, 'connect', return_value=connected(socket)):
        async with running(*tasks):
            async with asyncio.timeout(5):
                await socket.sent.get()
                await socket.sent.get()
                for index in range(300):
                    start = time.perf_counter()
                    state.session.key(42 if index % 2 == 0 else 71)
                    state.changed.set()
                    await socket.sent.get()
                    times.append((time.perf_counter() - start) * 1000)
                    await asyncio.sleep(.005)
                state.session.select(0)
                state.changed.set()
                assert await socket.sent.get() == state.native
    return dict(median_ms=round(median(times), 4), p95_ms=round(quantiles(times, n=20)[18], 4),
                concurrent_frames=stream.frames)


async def endurance(root, hours):
    stream = FlightStream(limit=int(hours * 3600))
    journal = CommsJournal(root)
    journal.start('synthetic telemetry')
    provider = XPlaneTelemetry(lambda: None, journal.emit, clock=lambda: float(stream.frames))
    selected = mapping(METADATA)
    tracemalloc.start()
    before, _ = tracemalloc.get_traced_memory()
    start = time.perf_counter()
    try:
        await provider._receive(stream, selected)
    except EOFError:
        pass
    elapsed = time.perf_counter() - start
    retained, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    snapshot = provider.snapshot()
    await journal.close()
    assert snapshot.state == State.CONNECTED and isclose(snapshot.value('altitude_msl_ft'), 35000.0)
    path = journal.directory / CURRENT
    events = [json.loads(line) for line in path.read_bytes().splitlines()]
    kinds = [event['event'] for event in events if event['subsystem'] == 'telemetry']
    assert kinds == ['connected']
    snapshot_bytes = (sys.getsizeof(snapshot) + sys.getsizeof(dict(snapshot.readings))
                      + sum(sys.getsizeof(reading) + sys.getsizeof(reading.value)
                            for reading in snapshot.readings.values()))
    return dict(hours=hours, frames=stream.frames, acquisition_ms=round(elapsed * 1000 / stream.frames, 4),
                retained_heap_kib=round((retained - before) / 1024, 1),
                peak_heap_kib=round((peak - before) / 1024, 1), snapshot_bytes=snapshot_bytes,
                journal_bytes=path.stat().st_size, telemetry_events=len(kinds))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disabled', action='store_true')
    parser.add_argument('--seconds', type=float, default=3)
    parser.add_argument('--endurance', action='store_true')
    args = parser.parse_args()
    enabled = not args.disabled
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        metrics = dict(enabled=enabled, desktop=desktop(root/'desktop', args.seconds, enabled),
                       captain=asyncio.run(captain(root/'captain', enabled)),
                       normalize_ms=elapsed_ms(lambda: normalize(RAW), 5000, 5),
                       peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if enabled and args.endurance:
            metrics['short_haul'] = asyncio.run(endurance(root/'short', 2.5))
            metrics['long_haul'] = asyncio.run(endurance(root/'long', 12))
        print(json.dumps(metrics, indent=2))


if __name__ == '__main__':
    main()
