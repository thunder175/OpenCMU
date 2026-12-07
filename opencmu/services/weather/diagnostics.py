"""Opt-in, bounded weather diagnostics with no arbitrary provider text."""
import json
from logging import Logger
from logging.handlers import RotatingFileHandler
import re
from urllib.parse import quote, quote_plus

from .models import utcnow

MAX_LOG_BYTES = 128 * 1024
PUBLIC_WORDS = frozenset(
    'OK ERROR SERVER ACARS INFO INFOREQ VATATIS THIS ATIS IS NOT AVAILABLE NO DATA FOUND '
    'FOR STATIONS STATION MULTIPLE MATCHING MORE THAN ONE PLEASE SPECIFY ARRIVAL DEPARTURE '
    'COMBINED INFORMATION'.split()
)


def wire_shape(raw, selector, *, secret=""):
    """Keep bounded framing and known weather terms. Mask all other tokens."""
    prefix = raw[:4096]
    if secret:
        for representation in {secret, quote(secret, safe=''), quote_plus(secret)}:
            prefix = re.sub(re.escape(representation), '…', prefix, flags=re.I)
    prefix = re.sub(r'(?im)^.*(?:https?://|\b(?:logon|password|token|apikey|authorization)\s*[=:]).*$', '…', prefix)
    prefix = re.sub(r'(?im)^.*(?:\bTELEX\b|\bCPDLC\b|/data2/).*$','…', prefix)[:2048]
    airport = selector[:4]
    public = PUBLIC_WORDS | {airport, airport+'_A', airport+'_D', airport+'_ATIS',
                             airport+'_A_ATIS', airport+'_D_ATIS'}
    tokens = re.findall(r'[A-Za-z0-9_]+|[^A-Za-z0-9_\s{}\[\]:,;|]+|[\s{}\[\]:,;|]', prefix)
    return ''.join(token if token.upper() in public or re.fullmatch(r'[\s{}\[\]:,;|]', token)
                   else '…' for token in tokens)


def diagnostics_for(root, values):
    if not isinstance(values, dict) or values.get('diagnostics') is not True:
        return None
    return WeatherDiagnostics(root / 'weather-diagnostics.jsonl')


class WeatherDiagnostics:
    def __init__(self, path):
        self.path = path

    def emit(self, event, **fields):
        handler = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(self.path, maxBytes=MAX_LOG_BYTES, backupCount=1, encoding='utf-8')
            logger = Logger('opencmu.weather')
            logger.addHandler(handler)
            logger.info(json.dumps({'utc': utcnow().isoformat(), 'event': event, **fields}, ensure_ascii=True))
        except (OSError, ValueError):
            pass
        finally:
            if handler:
                handler.close()
