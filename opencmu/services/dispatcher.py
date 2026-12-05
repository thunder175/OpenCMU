"""Separate inbound simulation traffic without interpreting unsupported messages.

One transport owns polling. The local ATC test service never consumes network
messages. Unknown/external types are retained as inert records for diagnostics.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

ACARS_KINDS = frozenset({'TELEX', 'INFO', 'INFOREQ'})
MAX_RECORDS = 200


class MessageDispatcher:
    def __init__(self, root, acars_record):
        self.path = Path(root) / 'unhandled_network.json'
        self.acars_record = acars_record
        self.held = []
        self.storage_error = False
        self._writable = True
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
            required = ('owner', 'peer', 'kind', 'body', 'mode', 'utc')
            if not isinstance(data, list) or any(
                not isinstance(row, dict) or any(not isinstance(row.get(k), str) for k in required)
                for row in data
            ):
                raise ValueError('Invalid inbox')
            self.held = data[-MAX_RECORDS:]
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            # Preserve malformed/unreadable files instead of overwriting them.
            self._writable = False
            self.storage_error = True

    def dispatch(self, records, *, owner, mode):
        """Route each inbound record exactly once, preserving order per inbox.

        Return counts (ACARS, held). No network actions, responses, or local ATC
        state transitions are permitted here. No protocol-specific body parsing.
        """
        acars = held = 0
        for peer, kind, body in records:
            normalized = kind.upper()
            if normalized in ACARS_KINDS:
                self.acars_record('RX', peer, normalized, body)
                acars += 1
            else:
                self.held.append(dict(owner=owner, peer=peer, kind=normalized,
                                      body=str(body)[:16000], mode=mode,
                                      utc=datetime.now(timezone.utc).isoformat(timespec='seconds')))
                held += 1
        if held:
            self.held = self.held[-MAX_RECORDS:]
            self._save()
        return acars, held

    def _save(self):
        if not self._writable:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.held, ensure_ascii=True, indent=2), encoding='utf-8')
            tmp.replace(self.path)
            self.storage_error = False
        except OSError:
            # Records remain in memory if the local write fails.
            self.storage_error = True
