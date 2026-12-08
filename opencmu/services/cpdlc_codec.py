"""Experimental Hoppie simulation /data2/ codec. Not real aviation software.
No networking. Preserve opaque payloads and unknown response attributes.
"""
from dataclasses import dataclass
from typing import Optional
import re

class CodecError(ValueError): pass

MAX_MESSAGE_ID = 999_999_999
NO_RESPONSE = 'N'
ATTRIBUTES = frozenset(('WU','R','AN','NE','N','Y'))
RESPONSES = {'WU': ('WILCO','UNABLE','STANDBY'), 'R': ('ROGER','STANDBY'),
             'AN': ('AFFIRM','NEGATIVE','STANDBY'), 'NE': (), 'Y': ()}


def response_wire_text(response):
    """Expand the CDU label to the literal CPDLC reply text."""
    return 'AFFIRMATIVE' if response == 'AFFIRM' else response


@dataclass(frozen=True)
class Packet:
    min: int
    mrn: Optional[int]
    ra: str
    body: str


def decode(raw):
    if not isinstance(raw,str) or len(raw)>16000: raise CodecError('PACKET SIZE')
    parts=raw.split('/',5)
    if len(parts)!=6 or parts[:2]!=['','data2']: raise CodecError('PACKET FORMAT')
    _,_,mi,mr,ra,body=parts
    if not re.fullmatch(r'[0-9]{1,9}',mi) or (mr and not re.fullmatch(r'[0-9]{1,9}',mr)):
        raise CodecError('MESSAGE ID')
    if not re.fullmatch(r'[A-Z]{1,8}',ra): raise CodecError('RESPONSE ATTRIBUTE')
    if not body.strip() or any(ord(x)<32 and x not in '\r\n\t' for x in body): raise CodecError('MESSAGE BODY')
    return Packet(int(mi),int(mr) if mr else None,ra,body)


def encode(p):
    if not isinstance(p,Packet) or type(p.min) is not int or (p.mrn is not None and type(p.mrn) is not int) or p.ra not in ATTRIBUTES:
        raise CodecError('UNSUPPORTED PACKET')
    raw=f'/data2/{p.min}/{p.mrn if p.mrn is not None else ""}/{p.ra}/{p.body}'
    if decode(raw)!=p: raise CodecError('PACKET VALIDATION')
    return raw
