"""Compare a full offline native flight on the current and v0.9.0 runtimes.

Run as a module from the current checkout. For the baseline, run this file by
absolute path with the v0.9.0 checkout on PYTHONPATH.
"""
import argparse
import asyncio
import json
from pathlib import Path
from statistics import median, quantiles
from tempfile import TemporaryDirectory
import time
import tracemalloc

from opencmu import __version__
from opencmu.aircraft.xplane import XPlaneTelemetry
from opencmu.aircraft.xplane_mapping import mapping
from opencmu.core.session import Session
from opencmu.services.hoppie import Link
from tools.benchmark_telemetry import FlightStream, RAW


class GateToGate(FlightStream):
    def __init__(self, hours):
        super().__init__(limit=int(hours * 3600) + 1)
        self.tick = 0
        self.reads = self.bytes = 0
        self.previous = {}

    async def recv(self):
        if self.frames == self.limit:
            raise EOFError
        await asyncio.sleep(0)
        tick = self.tick = self.frames
        self.frames += 1
        # Five seconds parked, fifteen taxiing, one long cruise, then rollout and shutdown.
        touchdown, on_block = self.limit - 32, self.limit - 18
        airborne = 20 <= tick < touchdown
        speed = 440 if airborne else 80 if touchdown <= tick < touchdown + 6 else 12
        parked = tick < 5 or tick >= on_block
        stopped = tick < 7 or tick >= on_block + 8
        update = dict(utc_seconds=(86390 + tick) % 86400, flight_clock=500 + tick, uptime=1200 + tick,
                      on_ground=int(not airborne), ground_speed_kt=0 if parked else speed / (3600 / 1852),
                      parking_brake=int(parked), beacon_on=int(not stopped),
                      engine_running=[int(not stopped)] * 2, fuel_kg=42000 - tick * .45)
        data = RAW | update if tick == 0 else {key: value for key, value in update.items()
                                                if self.previous.get(key) != value}
        self.previous = update
        msg = json.dumps({'type': 'dataref_update_values',
                          'data': {self.ids[tag]: value for tag, value in data.items() if tag in self.ids}})
        self.bytes += len(msg)
        self.reads += 1
        return msg


async def trial(root, hours):
    stream = GateToGate(hours)
    network = []

    def exchange(*args):
        network.append(args)
        raise AssertionError('Benchmark must stay offline')

    def provider(_settings, wake, event):
        return XPlaneTelemetry(wake, event, clock=lambda: stream.tick)

    link = Link(lambda: None, root=root, exchange=exchange)
    options = {'record_root': root} if __version__ != '0.9.0' else {}
    session = Session(lambda: None, link=link, telemetry_factory=provider, **options)
    session.select(2)
    session.cdu.fields.update(flight='SIM123', origin='KSEA', destination='KPDX')
    session.cdu.go('FLIGHT LOG')
    current = getattr(session, 'lifecycle', None)
    if current:
        current.start('SIM123', 'KSEA', 'KPDX')
        await session.flight_store.flush()
    native = session.telemetry
    stream.discoveries += 1
    selected = mapping(stream.catalog(), native.specs)
    tracemalloc.start()
    before, _ = tracemalloc.get_traced_memory()
    cpu = time.process_time()
    try:
        await native._receive(stream, selected)
    except EOFError:
        pass
    if current:
        assert list(current.record.events) == ['OUT', 'OFF', 'ON', 'IN']
        assert current.record.events['OUT'].at == 86397
        assert current.record.events['IN'].at == 86390 + stream.limit - 18
        assert await session.flight_store.flush()
    cpu = time.process_time() - cpu
    retained, peak = (value - before for value in tracemalloc.get_traced_memory())
    tracemalloc.stop()
    times = []
    for _ in range(200):
        before = time.perf_counter_ns()
        session.render()
        times.append((time.perf_counter_ns() - before) / 1e6)
    result = dict(hours=hours, read_only_discovery_requests=stream.discoveries,
                  native_subscriptions=stream.subscriptions, fields=stream.fields,
                  frames=stream.reads, native_wire_bytes=stream.bytes,
                  external_requests=len(network), cpu_seconds=round(cpu, 4),
                  retained_kib=round(retained / 1024, 2), peak_kib=round(peak / 1024, 2),
                  cdu_median_ms=round(median(times), 4), cdu_p95_ms=round(quantiles(times, n=20)[18], 4),
                  record_writes=session.flight_store.write_count if current else 0,
                  record_bytes=session.flight_store.path.stat().st_size if current else 0)
    if current:
        await session.close()
    return result


async def main(repeats):
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for run in range(repeats):
            for hours in (2.5, 12):
                print(json.dumps({'version': __version__, 'run': run + 1,
                                  **await trial(root / f'{run}-{hours}', hours)}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeats', type=int, default=2)
    asyncio.run(main(parser.parse_args().repeats))
