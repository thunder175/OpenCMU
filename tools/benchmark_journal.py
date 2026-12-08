"""Offline journal flight, Tk and mocked captain publication measurements."""
import argparse
import asyncio
import json
from pathlib import Path
import resource
from statistics import median, quantiles
import tempfile
import time
import tkinter as tk
import tracemalloc
from types import SimpleNamespace
from unittest.mock import patch

from opencmu.interfaces.softcdu import Emulator
from opencmu.services.comms_journal import CommsJournal, CURRENT, FILE_LIMIT, PENDING_LIMIT, PREVIOUS
from opencmu.services.hoppie import Link, TransmissionCancelled
from opencmu.services.live_atc import LiveATC
from tests.test_hardware_reliability import MockSocket, connected, mobiflight, running
from tools.benchmark_offline import elapsed_ms

STATIONS = ('SIMA', 'SIMB', 'SIMC', 'SIMD', 'SIME', 'SIMF', 'SIMG', 'SIMH')


def blocked_exchange(*args):
    raise AssertionError('Benchmark attempted external traffic')


async def until(predicate):
    async with asyncio.timeout(4):
        while not predicate():
            await asyncio.sleep(.001)


class FixtureLink(Link):
    records = ()

    async def request(self, kind, peer='SERVER', packet='', *, guard=None):
        if guard and not guard():
            raise TransmissionCancelled
        return self.records if kind == 'poll' else []


async def simulate_flight(root, *, minutes, sectors, enabled):
    link = FixtureLink(lambda: None, root=root, exchange=blocked_exchange,
                       journal_root=root if enabled else None)
    link.mode = 'live'
    atc = LiveATC(link)
    peer = STATIONS[0]
    wire_id = 10
    polls = 0

    async def action(name, *args):
        failure = link.submit(name, *args)
        assert failure == '', failure
        await until(lambda: not link.busy)

    async def poll(*records):
        nonlocal polls
        link.records = records
        await action('poll')
        polls += 1

    async def uplink(body, ra='NE', mrn=''):
        nonlocal wire_id
        wire_id += 1
        await poll((peer, 'CPDLC', f'/data2/{wire_id}/{mrn}/{ra}/{body}'))

    start = time.perf_counter()
    async with running(link.run()):
        await action('connect', 'SIM42')
        assert atc.connect(peer, 'SIM42')
        await until(lambda: not link.busy)
        await uplink('LOGON ACCEPTED', mrn=atc.logon_id)
        await action('telex', 'DISPATCH', 'DEPARTURE SIMULATION POSITION REPORT', 'aoc')
        for minute in range(1, minutes + 1):
            if minute % (minutes // sectors) == 0 and minute != minutes and atc.peer != STATIONS[sectors - 1]:
                target = STATIONS[STATIONS.index(peer) + 1]
                await uplink(f'HANDOVER @{target}@')
                await until(lambda: atc.handoff.phase == 'AWAITING REPLY' and not link.busy)
                peer = target
                await uplink('LOGON ACCEPTED', mrn=atc.logon_id)
            elif minute % 20 == 0:
                await uplink('MAINTAIN FL350. ADVISE WHEN READY FOR LOWER', 'WU')
                message = atc.messages[-1]
                atc.mark_read(message)
                assert atc.respond(message, 'WILCO')
                await until(lambda: not link.busy)
            elif minute % 55 == 0:
                await poll(('DISPATCH', 'TELEX', 'SIMULATION ARRIVAL INFORMATION ' + 'X' * 400))
            else:
                await poll()
        await action('telex', 'DISPATCH', 'ARRIVAL SIMULATION IN RANGE', 'aoc')
        assert atc.disconnect()
        await until(lambda: not link.busy)
        await action('disconnect')
    metrics = {'simulated_minutes': minutes, 'polls': polls, 'elapsed_ms': round(
        (time.perf_counter() - start) * 1000, 1)}
    journal = link.journal
    if journal:
        current, previous = journal.directory / CURRENT, journal.directory / PREVIOUS
        lines = [json.loads(line) for line in current.read_bytes().splitlines()]
        assert not any(row['event'] == 'poll' or row.get('component') == 'poll' for row in lines)
        metrics.update(events=len(lines), current_bytes=current.stat().st_size,
                       previous_bytes=previous.stat().st_size if previous.exists() else 0,
                       peak_pending_bytes=journal.peak_pending_bytes, dropped=journal.dropped)
        assert metrics['current_bytes'] <= FILE_LIMIT and metrics['previous_bytes'] <= FILE_LIMIT
        assert metrics['current_bytes'] + metrics['previous_bytes'] <= 2 * FILE_LIMIT
        assert journal.peak_pending_bytes <= PENDING_LIMIT and not journal.dropped
        assert lines[0]['event'] == 'startup' and lines[-1]['event'] == 'shutdown'
    return metrics


def softcdu(root, seconds, enabled):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    start = time.perf_counter()
    window = tk.Tk()
    app = Emulator(window, loop, root, live=True, credential='FIXTURE', exchange=blocked_exchange,
                   journal=enabled)
    try:
        window.update()
        startup = (time.perf_counter() - start) * 1000
        app.mode(2)

        def cpu_window(active):
            start = time.monotonic()
            cpu = time.process_time()
            ticks = 0
            while time.monotonic() - start < seconds:
                now = time.monotonic()
                if active and now >= start + .05 * ticks:
                    app.key(31 if not app.cdu.scratch else 71)
                    if ticks % 5 == 0:
                        app.link.journal_event('acars', 'message', body='SIMULATED STATUS UPDATE')
                    ticks += 1
                window.update()
                time.sleep(.002)
            return round(100 * (time.process_time() - cpu) / (time.monotonic() - start), 2)

        return dict(startup_ms=round(startup, 1), idle_cpu=cpu_window(False), active_cpu=cpu_window(True),
                    render_ms=elapsed_ms(app.session.render, 2000),
                    key_ms=elapsed_ms(lambda: app.session.key(31 if not app.cdu.scratch else 71), 2000, 6),
                    draw_ms=elapsed_ms(app.draw, 500))
    finally:
        app.close()
        loop.close()


async def mock_captain(root, enabled):
    state = mobiflight.DisplayState(root=root, captain=True, journal=enabled, exchange=blocked_exchange)
    state.native = mobiflight.WAITING
    state.session.select(2)
    socket = MockSocket()
    device = SimpleNamespace(get_endpoint=lambda: 'offline')
    samples = []
    with patch.object(mobiflight.websockets, 'connect', return_value=connected(socket)):
        async with running(state.link.run(), mobiflight.send_display(device, state)):
            async with asyncio.timeout(5):
                await socket.sent.get()
                await socket.sent.get()
                for index in range(300):
                    start = time.perf_counter()
                    state.session.key(42 if index % 2 == 0 else 71)
                    if index % 10 == 0:
                        state.link.journal_event('cpdlc', 'message', direction='RX', body='FIXTURE UPLINK')
                    state.changed.set()
                    await socket.sent.get()
                    samples.append((time.perf_counter() - start) * 1000)
                state.session.select(0)
                state.changed.set()
                assert await socket.sent.get() == state.native
    return dict(median_ms=round(median(samples), 4), p95_ms=round(quantiles(samples, n=20)[18], 4))


async def burst(root):
    journal = CommsJournal(root)
    start = time.perf_counter()
    journal.start('synthetic burst')
    for _ in range(32):
        for _ in range(8):
            journal.emit('acars', 'message', body='R' * 2048)
        await until(lambda: journal.pending_bytes < 32 * 1024)
    await journal.close()
    elapsed = time.perf_counter() - start
    size = (journal.directory / CURRENT).stat().st_size
    assert not journal.dropped and journal.status == 'CLOSED'
    return dict(bytes=size, peak_pending_bytes=journal.peak_pending_bytes,
                mib_per_second=round(size / elapsed / 1024**2, 2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disabled', action='store_true')
    parser.add_argument('--seconds', type=float, default=3)
    args = parser.parse_args()
    enabled = not args.disabled
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        metrics = {'journal_enabled': enabled}
        metrics['softcdu'] = softcdu(root / 'desktop', args.seconds, enabled)
        metrics['mock_captain'] = asyncio.run(mock_captain(root / 'captain', enabled))
        metrics['short_haul'] = asyncio.run(simulate_flight(root / 'flights', minutes=150, sectors=2, enabled=enabled))
        tracemalloc.start()
        before, _ = tracemalloc.get_traced_memory()
        metrics['long_haul'] = asyncio.run(simulate_flight(root / 'flights', minutes=720, sectors=8, enabled=enabled))
        retained, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        metrics.update(long_haul_retained_heap_kib=round((retained - before) / 1024, 1),
                       long_haul_peak_heap_kib=round(peak / 1024, 1),
                       peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if enabled:
            metrics['write_burst'] = asyncio.run(burst(root / 'burst'))
        print(json.dumps(metrics, indent=2))


if __name__ == '__main__':
    main()
