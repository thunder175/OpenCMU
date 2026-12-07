"""Hoppie weather reply framing. The general ACARS parser remains separate."""
import re

from .diagnostics import wire_shape
from .models import MAX_TEXT

WEATHER_PACKET = re.compile(r'(vatatis|metar|taf) ([A-Z]{4}(?:_(?:[AD]|ATIS))?)', re.I)
INFO_PREFIX = r'(?:(?:SERVER\s+)?(?:INFO|INFOREQ)|ACARS\s+INFO)'
INFO_WRAPPER = re.compile(r'^' + INFO_PREFIX + r'\s*\{', re.I)
NO_DATA = re.compile(r'(?:THIS ATIS IS NOT AVAILABLE|NO (?:VATSIM )?ATIS'
                     r'(?: (?:AVAILABLE|FOUND|INFORMATION FOUND))?)(?: FOR (?P<airport>[A-Z]{4}))?[.!]?')
AUTH = re.compile(r'\b(?:invalid logon|authentication failed|not authorized)\b', re.I)


class WeatherEnvelope(list):
    def __init__(self, rows, shape):
        super().__init__(rows)
        self.weather_shape = shape


def decode_reply(raw, command, selector, groups, error_type, *, secret=""):
    shape = wire_shape(raw, selector, secret=secret)
    malformed = 'MALFORMED ATIS ENVELOPE' if command == 'vatatis' else 'MALFORMED WX ENVELOPE'

    def reject(reason):
        error = error_type(reason)
        error.weather_shape = shape
        raise error

    if any(ord(char) < 32 and char not in '\r\n\t' for char in raw):
        reject(malformed)
    text = raw.lstrip().lstrip('\ufeff').lstrip()
    status = re.match(r'^(ok|error)(?=\s|\{|$)', text, re.I)
    if not status:
        if AUTH.fullmatch(text.strip().rstrip('.!')):
            reject('WEATHER AUTH FAILED')
        reject(malformed)
    body = text[status.end():].lstrip()
    echo = re.compile(r'^(?:REQUEST[ :]+)?' + re.escape(command) + r'\s+' + re.escape(selector)
                      + r'(?=$|\s|[}:])', re.I)

    def fields(value, depth=0, grouped=False):
        if depth > 4:
            reject(malformed)
        view = value.strip()
        echoed = echo.match(view)
        if echoed:
            suffix = view[echoed.end():]
            rest = suffix.lstrip()
            if (not rest or rest.startswith((':', '{')) or '\n' in suffix[:len(suffix)-len(rest)]
                    or '\r' in suffix[:len(suffix)-len(rest)]
                    or NO_DATA.fullmatch(' '.join(rest.upper().split()))):
                return fields(rest.lstrip(':').lstrip(), depth + 1) if rest else []
        wrapped = INFO_WRAPPER.match(view)
        if not wrapped and re.match(r'^' + INFO_PREFIX + r'\b', view, re.I):
            reject(malformed)
        if wrapped or (view.startswith('{') and (command == 'vatatis' or not grouped)):
            try:
                payloads = groups(view[wrapped.end()-1:] if wrapped else view, separated=True)
            except error_type:
                reject(malformed)
            if wrapped:
                return [payload for payload in payloads if payload.strip()]
            return [entry for payload in payloads for entry in fields(payload, depth+1, grouped=True)]
        if not view:
            return []
        return [value]

    if status[1].lower() == 'error' and AUTH.search(body):
        reject('WEATHER AUTH FAILED')
    payloads = fields(body)
    if not payloads:
        reject('EMPTY INFO RESPONSE')
    if command != 'vatatis' and len(payloads) != 1:
        reject(malformed)
    if any(len(payload) > MAX_TEXT for payload in payloads):
        reject('RESPONSE TOO LARGE')
    if status[1].lower() == 'error' and (
            command != 'vatatis' or len(payloads) != 1
            or not NO_DATA.fullmatch(' '.join(payloads[0].upper().split()))):
        reject('SERVER REJECTED')
    return WeatherEnvelope([('SERVER', 'INFO', payload) for payload in payloads], shape)
