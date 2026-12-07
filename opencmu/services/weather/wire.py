"""ATIS-specific Hoppie framing. The general ACARS parser remains separate."""
import re

from .diagnostics import wire_shape

ATIS_PACKET = re.compile(r'vatatis ([A-Z]{4}(?:_(?:[AD]|ATIS))?)', re.I)
NO_DATA = re.compile(r'(?:THIS ATIS IS NOT AVAILABLE|NO (?:VATSIM )?ATIS'
                     r'(?: (?:AVAILABLE|FOUND|INFORMATION FOUND))?)(?: FOR (?P<airport>[A-Z]{4}))?[.!]?')
AUTH = re.compile(r'\b(?:invalid logon|authentication failed|not authorized)\b', re.I)


class AtisEnvelope(list):
    def __init__(self, rows, shape):
        super().__init__(rows)
        self.weather_shape = shape


def decode_reply(raw, selector, groups, error_type, *, secret=""):
    shape = wire_shape(raw, selector, secret=secret)

    def reject(reason):
        error = error_type(reason)
        error.weather_shape = shape
        raise error

    if any(ord(char) < 32 and char not in '\r\n\t' for char in raw):
        reject('MALFORMED ATIS ENVELOPE')
    text = raw.lstrip().lstrip('\ufeff').lstrip()
    status = re.match(r'^(ok|error)(?=\s|\{|$)', text, re.I)
    if not status:
        if AUTH.fullmatch(text.strip().rstrip('.!')):
            reject('WEATHER AUTH FAILED')
        reject('MALFORMED ATIS ENVELOPE')
    body = text[status.end():].lstrip()
    echo = re.compile(r'^(?:REQUEST[ :]+)?VATATIS\s+' + re.escape(selector) + r'(?=$|\s|[}:])', re.I)
    unwrap = re.compile(r'^(?:(?:SERVER\s+)?(?:INFO|INFOREQ)|ACARS\s+INFO)\s*\{', re.I)

    def fields(value, depth=0):
        if depth > 4:
            reject('MALFORMED ATIS ENVELOPE')
        view = value.strip()
        echoed = echo.match(view)
        if echoed:
            suffix = view[echoed.end():]
            rest = suffix.lstrip()
            if (not rest or rest.startswith((':', '{')) or '\n' in suffix[:len(suffix)-len(rest)]
                    or '\r' in suffix[:len(suffix)-len(rest)]
                    or NO_DATA.fullmatch(' '.join(rest.upper().split()))):
                return fields(rest.lstrip(':').lstrip(), depth + 1) if rest else []
        wrapped = unwrap.match(view)
        if wrapped:
            view = view[wrapped.end()-1:]
        if view.startswith('{'):
            try:
                payloads = groups(view, separated=True)
            except error_type:
                reject('MALFORMED ATIS ENVELOPE')
            return [entry for payload in payloads for entry in fields(payload, depth+1)]
        if not view:
            return []
        return [value]

    if status[1].lower() == 'error' and AUTH.search(body):
        reject('WEATHER AUTH FAILED')
    payloads = fields(body)
    if not payloads:
        reject('EMPTY INFO RESPONSE')
    if status[1].lower() == 'error' and (
            len(payloads) != 1 or not NO_DATA.fullmatch(' '.join(payloads[0].upper().split()))):
        reject('SERVER REJECTED')
    return AtisEnvelope([('SERVER', 'INFO', payload) for payload in payloads], shape)
