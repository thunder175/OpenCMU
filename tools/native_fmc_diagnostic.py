"""Run with python -m tools.native_fmc_diagnostic. Capture synthetic installation trials only."""
import argparse
import asyncio
import json
from pathlib import Path
import re
from time import monotonic

from opencmu.aircraft import xplane

MAX_BYTES = 10 * 1024 * 1024
MAX_SECONDS = 900
UTC = 'sim/time/zulu_time_sec'


class Evidence:
    def __init__(self, file, limit=MAX_BYTES):
        self.file = file
        self.limit = limit
        self.count = 0

    def write(self, **row):
        data = (json.dumps(row, allow_nan=False) + '\n').encode()
        if self.count + len(data) > self.limit:
            return False
        self.file.write(data)
        self.count += len(data)
        return True


def read_manifest(path):
    if path.stat().st_size > 8192:
        raise ValueError('manifest too large')
    obj = json.loads(path.read_text(encoding='utf-8'))
    header = {}
    for key in ('aircraft', 'aircraft_version', 'plugin', 'plugin_version', 'sim_version', 'scenario'):
        value = obj[key]
        if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9 ._+()-]{1,80}', value):
            raise ValueError('invalid manifest field ' + key)
        header[key] = value
    if header['aircraft'] not in ('FF757', 'FF767', 'Sparky747'):
        raise ValueError('unsupported aircraft')
    refs = obj['refs']
    if not isinstance(refs, dict) or len(refs) > 16:
        raise ValueError('expected up to 16 candidate datarefs')
    for name, unit in refs.items():
        if not re.fullmatch(r'[a-zA-Z0-9_]+(?:/[a-zA-Z0-9_]+)+', name):
            raise ValueError('expected exact dataref name')
        if not isinstance(unit, str) or not re.fullmatch(r'[A-Za-z0-9 /_-]{1,32}', unit):
            raise ValueError('invalid unit')
    return header, refs | {UTC: 's UTC'}


async def stream(socket, selected, evidence, start, clock=monotonic):
    await socket.send(json.dumps({'type': 'dataref_subscribe_values', 'req_id': 1,
                                 'params': {'datarefs': [{'id': int(i)} for i in selected]}}))
    while True:
        frame = json.loads(await socket.recv())
        if frame.get('type') == 'result' and frame.get('success') is not True:
            raise ValueError('subscription rejected')
        if frame.get('type') != 'dataref_update_values':
            continue
        values = {selected[i]: v for i, v in frame['data'].items() if i in selected}
        if values and not evidence.write(kind='sample', elapsed=clock()-start, values=values):
            return 'size limit'


async def capture(header, refs, evidence, seconds):
    from websockets.asyncio.client import connect
    start = monotonic()
    evidence.write(kind='manifest', version_source='operator installation record', **header)
    try:
        async with asyncio.timeout(seconds):
            records = await asyncio.to_thread(xplane.discover, tuple(refs))
            selected = {}
            for row in records:
                if row['name'] in refs:
                    selected[str(row['id'])] = row['name']
                    evidence.write(kind='discovered', name=row['name'], type=row['value_type'],
                                   declared_unit=refs[row['name']])
            for name in refs.keys() - set(selected.values()):
                evidence.write(kind='missing', name=name)
            if not selected:
                return 'no available fields'
            async with connect(f'ws://{xplane.HOST}:{xplane.PORT}{xplane.API}', proxy=None,
                               max_size=xplane.WIRE_LIMIT, close_timeout=1) as socket:
                return await stream(socket, selected, evidence, start)
    except TimeoutError:
        return 'time limit'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--seconds', type=int, default=MAX_SECONDS)
    args = parser.parse_args()
    if not 1 <= args.seconds <= MAX_SECONDS:
        parser.error('duration must be 1 to 900 seconds')
    header, refs = read_manifest(args.manifest)
    with args.output.open('xb') as file:
        evidence = Evidence(file)
        try:
            reason = asyncio.run(capture(header, refs, evidence, args.seconds))
        except (KeyboardInterrupt, Exception) as exc:
            evidence.write(kind='stop', reason=type(exc).__name__)
            raise
        evidence.write(kind='stop', reason=reason)
        print(reason, evidence.count, 'bytes')


if __name__ == '__main__':
    main()
