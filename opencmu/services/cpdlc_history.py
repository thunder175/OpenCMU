"""Bounded observational history. Nothing here restores protocol state."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import tempfile

from .atc_interface import Message

MAX_ROWS = 512
MAX_BYTES = 2 * 1024 * 1024


class LiveHistory:
    def __init__(self, path):
        self.path = Path(path)
        self.error = self.blocked = False

    def read(self):
        try:
            with self.path.open('rb') as stream:
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError('history too large')
            data = json.loads(raw)
            if data['version'] != 1 or len(data['rows']) > MAX_ROWS:
                raise ValueError('history schema')
            rows = []
            ids = set()
            for item in data['rows']:
                message = Message(**item['message'])
                if (type(message.ident) is not int or message.ident < 1 or message.ident in ids
                        or type(message.session) is not int or message.session < 1
                        or message.direction not in ('RX', 'TX')
                        or any(not isinstance(value, str) for value in
                               (message.body, message.flight, message.status, message.date, message.utc, item['station']))):
                    raise ValueError('invalid message')
                ids.add(message.ident)
                message.unread = message.response_required = False
                wire = item['wire']
                if wire is not None and (not isinstance(wire, list) or len(wire) != 4
                                         or type(wire[0]) is not int
                                         or wire[1] is not None and type(wire[1]) is not int
                                         or not isinstance(wire[2], str) or not isinstance(wire[3], str)):
                    raise ValueError('invalid wire record')
                rows.append((message, item['station'], tuple(wire) if wire else None))
            return rows
        except FileNotFoundError:
            return []
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.error = self.blocked = True
            return []

    def write(self, messages, stations, wire):
        if self.blocked:
            return
        rows = []
        remaining = MAX_BYTES - 64
        for message in messages[-MAX_ROWS:][::-1]:
            data = json.dumps({'message': asdict(message), 'station': stations.get(message.session, ''),
                               'wire': wire.get(message.ident)}, ensure_ascii=True).encode()
            if len(data) + 1 > remaining:
                break
            remaining -= len(data) + 1
            rows.append(data)
        temp = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as stream:
                temp = Path(stream.name)
                stream.write(b'{"version":1,"rows":[' + b','.join(reversed(rows)) + b']}')
            os.replace(temp, self.path)
            self.error = False
        except OSError:
            self.error = True
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
