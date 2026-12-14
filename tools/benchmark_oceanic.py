"""Run with python -m tools.benchmark_oceanic. No network or simulator."""
import asyncio
from contextlib import suppress
import json
from pathlib import Path
import tempfile
import time
import tracemalloc
from unittest.mock import patch

from opencmu.aircraft.xplane import XPlaneTelemetry
from opencmu.aircraft.xplane_mapping import mapping
from opencmu.core.session import Session
from opencmu.services.virtual_atc import VirtualATC
from tools.benchmark_telemetry import FlightStream, no_exchange


async def measure(root, active):
    stream = FlightStream(limit=3601)
    service = VirtualATC(root/'history.json', structured_requests=True)
    service.connect('DEMO', 'SIM01')
    service.mark_read(service.messages[0])  # isolate the ordinary logon read from timed activity

    def clock():
        return stream.frames

    def publish():
        app.observe_telemetry()
        if active and stream.frames == 1:
            app.select(1)
            app.cdu.atc.go('LOGON')
            for code in (10, 7, 11):
                app.key(code)
                app.render()
            app.menu()

    service.periodic.clock = clock
    provider = XPlaneTelemetry(publish, lambda *a, **k: None, clock=clock)
    app = Session(lambda: None, root=root, atc_service=service, telemetry=provider, exchange=no_exchange)
    selected = mapping(stream.catalog(), provider.specs)
    with patch.object(service, 'save', wraps=service.save) as save:
        tracemalloc.start()
        start = time.process_time()
        with suppress(EOFError):
            await provider._receive(stream, selected)
        cpu = time.process_time() - start
        retained, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        result = dict(active=active, frames=stream.frames, subscriptions=stream.subscriptions,
                      fields=stream.fields, history_writes=save.call_count,
                      reports=service.periodic.count, cpu_seconds=round(cpu, 3),
                      retained_kib=round(retained/1024, 1), peak_kib=round(peak/1024, 1))
    await app.close()
    return result


async def main():
    for enabled in (False, True, True, False):
        with tempfile.TemporaryDirectory() as directory:
            result = await measure(Path(directory), enabled)
            print(json.dumps(result))
            assert result['reports'] == (360 if enabled else 0)
            assert result['subscriptions'] == 1 and result['history_writes'] == 0


if __name__ == '__main__':
    asyncio.run(main())
