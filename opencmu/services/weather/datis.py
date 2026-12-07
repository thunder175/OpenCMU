"""Opt-in atis.info JSON adapter. No ATIS.guru web-page integration."""
import asyncio
import json
import re
import urllib.error
import urllib.request

from ... import __version__
from ...core.configuration import trusted_https_context
from ..hoppie import NoRedirect, ProtocolError
from .models import AIRPORT, MAX_TEXT, Report, Result, clock_hint, parse_utc, utcnow

MAX_BYTES = 65536
TIMEOUT = 6
ATIS_INFO = 'https://atis.info/api/'
TYPES = {'arr': 'ARRIVAL', 'dep': 'DEPARTURE', 'combined': 'COMBINED'}


def fetch_json(airport, root):
    if not AIRPORT.fullmatch(airport):
        raise ValueError('Invalid airport')
    request = urllib.request.Request(ATIS_INFO + airport, headers={
        'Accept': 'application/json', 'User-Agent': f'OpenCMU/{__version__} (flight simulation)',
    })
    opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPSHandler(context=trusted_https_context(root)))
    with opener.open(request, timeout=TIMEOUT) as response:
        if response.headers.get_content_type() != 'application/json':
            raise ValueError('Unexpected content type')
        payload = response.read(MAX_BYTES + 1)
        if len(payload) > MAX_BYTES:
            raise ValueError('Oversized D-ATIS response')
    return json.loads(payload)


class AtisInfo:
    name = 'ATIS.INFO'
    real_world = True

    def __init__(self, root, *, fetch=fetch_json, clock=utcnow):
        self.root, self.loader, self.clock = root, fetch, clock

    def covers(self, airport):
        return bool(AIRPORT.fullmatch(airport))

    def coverage_status(self, airport):
        return 'COVERAGE UNKNOWN'

    async def fetch(self, airport, *, guard=None):
        if guard and not guard():
            return Result('CANCELLED')
        if not self.covers(airport):
            return Result('MALFORMED')
        try:
            rows = await asyncio.wait_for(asyncio.to_thread(self.loader, airport, self.root), TIMEOUT + 1)
        except TimeoutError:
            return Result('TIMEOUT')
        except urllib.error.HTTPError as error:
            state = {401: 'AUTH FAILED', 403: 'AUTH FAILED', 404: 'NO DATA', 429: 'RATE LIMITED'}
            return Result(state.get(error.code, 'PROVIDER ERROR'))
        except (ValueError, TypeError):
            return Result('MALFORMED')
        except (OSError, ProtocolError) as error:
            return Result('TIMEOUT' if isinstance(getattr(error, 'reason', None), TimeoutError)
                          else 'PROVIDER ERROR')
        if rows == {'error': 'No results found'} or rows == []:
            return Result('NO DATA')
        if not isinstance(rows, list) or len(rows) > 16:
            return Result('MALFORMED')
        reports = []
        for row in rows:
            if not isinstance(row, dict) or row.get('airport') != airport:
                return Result('MALFORMED')
            text, code, kind = row.get('datis'), row.get('code'), row.get('type')
            if (not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT
                    or any(ord(c) < 32 and c not in '\r\n\t' for c in text)
                    or not isinstance(kind, str) or not isinstance(code, str)
                    or re.fullmatch('[A-Z]', code) is None):
                return Result('MALFORMED')
            # Captures show a time of day and an updatedAt. Their dates are not interchangeable.
            stamp = row.get('time')
            updated = row.get('updatedAt')
            reports.append(Report(self.name, airport, TYPES.get(kind, 'UNSPECIFIED'), text, self.clock(),
                                  issued_at=parse_utc(stamp), reported_time=clock_hint(stamp), code=code, real_world=True,
                                  source_updated_at=updated if parse_utc(updated) else None))
        return Result('OK', tuple(reports))
