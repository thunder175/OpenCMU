"""Pure FlightFactor MENU overlay and exclusive key routing proposal.
No dependency on the installed stock script, GUI, or simulator.
Only use overlay with a terminal that owns input routing.
"""
from dataclasses import dataclass
import json
from ..display.renderer import Frame, ROWS, COLS


def decode(raw):
    try:
        msg = json.loads(raw)
        cells = msg['Data']
        if msg['Target'] != 'Display' or not isinstance(cells,list) or len(cells) != ROWS*COLS:
            return None
        if not all(isinstance(c,list) and (not c or (len(c)>=3 and isinstance(c[0],str) and len(c[0])==1)) for c in cells):
            return None
        return msg
    except (ValueError, TypeError, KeyError):
        return None


def row_text(cells,row):
    return ''.join(c[0] if c else ' ' for c in cells[row*COLS:(row+1)*COLS])


@dataclass(frozen=True)
class Overlay:
    native: str
    display: str
    enabled: bool

    def route(self, key, latest_native):
        """Return native, ACARS, ATC, CONFIG or stale; never forward an injected key.
        Caller must pass the last displayed overlay and latest native snapshot.
        """
        if not self.enabled or key not in (2,3,10):
            return 'native'
        if latest_native != self.native:
            return 'stale'
        return {2:'acars',3:'atc',10:'config'}[key]


def enhance(raw):
    """Fail closed if page identity or unused positions cannot be established."""
    msg = decode(raw)
    fallback = Overlay(raw,raw,False)
    if msg is None: return fallback
    cells=msg['Data']
    # Verified against the physical FF767 captain CDU capture, 2026-12-04.
    # Only enable for this known layout. Unknown status variants fail closed.
    if row_text(cells,0) != '        MCDU MENU       ': return fallback
    if row_text(cells,2) != '<FMC  <ACT>             ': return fallback
    if row_text(cells,10) != '               SETTINGS>': return fallback
    # All other content rows were empty in the observed frame. Scratchpad
    # row 13 is preserved; do not infer any unverified native prompt positions.
    if any(c for r in range(1,13) if r not in (2,10)
           for c in cells[r*COLS:(r+1)*COLS]): return fallback
    for row,col,label in ((4,0,'<ACARS'),(6,0,'<ATC'),(8,COLS-len('CONFIG>'),'CONFIG>')):
        for i,ch in enumerate(label): cells[row*COLS+col+i]=[ch,'g',0]
    return Overlay(raw,json.dumps(msg),True)


def synthetic_menu():
    """Offline preview reproducing the observed native MENU layout."""
    f=Frame(); f.put(0,'MCDU MENU',8); f.pair(2,'<FMC  <ACT>'); f.pair(10,'','SETTINGS>')
    return f.encode()


def capture_menu(raw, *, manual=False):
    """Redact scratchpad; manual mode bypasses only the title check."""
    msg=decode(raw)
    if msg is None:
        return None
    if not manual and row_text(msg['Data'],0).strip()!='MCDU MENU':
        return None
    # Keep only menu display cells, not arbitrary envelope fields.
    cells=msg['Data'][:13*COLS]+[[] for _ in range(COLS)]
    return json.dumps({'Target':'Display','Data':cells}, indent=2)
