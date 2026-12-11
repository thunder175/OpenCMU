"""TELEX addressing and bounded, private recipient history."""
import json
import os
import re
import tempfile
from pathlib import Path

from .comms_journal import exclusive_owner
from .weather.models import bulletin_product

CALL = re.compile(r'[A-Z0-9]{1,8}\Z')
SYSTEM_SENDERS = frozenset(('ACARS', 'CPDLC', 'DEMO', 'HOPPIE', 'SERVER', 'SYSTEM'))
LOADSHEET_HEADER = re.compile(r'\s*(?:LOAD\s*SHEET\b|PAC LOAD CONTROL\b)', re.IGNORECASE)
RECENT_LIMIT = 5
MAX_HISTORY_BYTES = 512


def normalize_recipient(value):
    if not isinstance(value, str) or not value.isascii():
        return ''
    value = value.strip().upper()
    return value if CALL.fullmatch(value) else ''


def reply_recipient(message, load_control=''):
    if (not message or message.get('direction') != 'RX' or message.get('kind', '').upper() != 'TELEX'
            or message.get('weather') or message.get('system') or message.get('loadsheet')):
        return ''
    address = normalize_recipient(message.get('peer'))
    body = message.get('body') or ''
    if (not address or address in SYSTEM_SENDERS
            or LOADSHEET_HEADER.match(body) or bulletin_product(body)
            # Older records have no classification for a raw load-control reply.
            or ('loadsheet' not in message and address == load_control)):
        return ''
    return address


def unique_recipients(values):
    addresses = (normalize_recipient(value) for value in values)
    return tuple(dict.fromkeys(address for address in addresses if address))[:RECENT_LIMIT]


class RecentRecipients:
    def __init__(self, root=None):
        self.path = Path(root) / 'telex_recipient_history.json' if root is not None else None
        self.unsaved = ()
        self.entries = ()
        if self.path:
            try:
                self.entries = self.read()
            except OSError:
                pass

    def read(self):
        try:
            with self.path.open('rb') as stream:
                raw = stream.read(MAX_HISTORY_BYTES + 1)
            data = json.loads(raw) if len(raw) <= MAX_HISTORY_BYTES else None
        except (FileNotFoundError, ValueError, RecursionError):
            return ()
        return unique_recipients(data) if isinstance(data, list) else ()

    def accepted(self, recipient):
        address = normalize_recipient(recipient)
        if not address:
            return
        self.entries = unique_recipients((address, *self.entries))
        if not self.path:
            return
        self.unsaved = unique_recipients((address, *self.unsaved))
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with exclusive_owner(self.path.with_suffix('.lock')):
                # Merge recent successful sends with the latest profile on disk.
                entries = unique_recipients((*self.unsaved, *self.read()))
                self.save(entries)
                self.entries, self.unsaved = entries, ()
        except OSError:
            # The network accepted the message, even if local storage is unavailable.
            pass

    def save(self, entries):
        temp = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='ascii', dir=self.path.parent,
                                             delete=False) as stream:
                temp = Path(stream.name)
                json.dump(entries, stream)
                stream.write('\n')
            os.replace(temp, self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
