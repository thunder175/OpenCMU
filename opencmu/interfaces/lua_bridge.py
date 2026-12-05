"""Existing version-0.5 FlyWithLua ring-buffer protocol; no application pages."""
import asyncio, json, logging, urllib.request
import websockets
from ..aircraft.flightfactor import ff
MODE_REF = "opencmu/cdu/mode"
SEQ_REF = "opencmu/cdu/sequence"
SLOT_REFS = [f"opencmu/cdu/event{i:02d}" for i in range(1,17)]
REFS = [MODE_REF, SEQ_REF, *SLOT_REFS]
MODE_NAMES = {0:"FMC", 1:"ATC", 2:"AOC"}
LOG = logging.getLogger("OpenCMU")

def get_json(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.load(response)


def find_refs():
    data = get_json(ff.BASE_REST_URL)["data"]
    ids = {x["name"]:int(x["id"]) for x in data if x["name"] in REFS}
    if set(ids) != set(REFS):
        raise LookupError("Missing bridge datarefs: " + ", ".join(sorted(set(REFS)-set(ids))))
    return ids


class Bridge:
    """Ordered events in a 16-slot ring; each value encodes sequence and key.
    Baseline on reconnect, never replay historical key presses.
    """
    def __init__(self,state):
        self.state = state
        self.last = None
        self.values = {}

    def update(self, changes):
        self.values.update(changes)
        if not all(r in self.values for r in REFS):
            return False
        mode = int(self.values[MODE_REF]); seq = int(self.values[SEQ_REF])
        if mode not in MODE_NAMES or not 0 <= seq <= 100000:
            raise ValueError("Invalid bridge state")
        app = self.state.app
        before = (app.mode, self.state.current())
        if self.last is None or seq < self.last:
            self.last = seq
            app.select(mode)
        elif seq > self.last:
            if seq - self.last > 16:
                self.last = seq
                app.select(mode)
                app.notice = "KEY INPUT OVERRUN"
                LOG.warning("OpenCMU key buffer overrun; stale keys discarded")
            else:
                events = []
                for n in range(self.last+1, seq+1):
                    encoded = int(self.values[SLOT_REFS[(n-1)%16]])
                    if encoded // 100 != n:
                        # A partial update may arrive before the corresponding slot.
                        return True
                    events.append(encoded % 100)
                for code in events:
                    if code in (90,91,92): app.select(code-90)
                    elif code == 93:
                        app.select(2)
                        if app.screen != "SYSTEM CONFIG": app.go("SYSTEM CONFIG")
                        LOG.warning("OpenCMU CONFIG event received")
                    else: app.key(code)
                self.last = seq
        else:
            # Mode changes may arrive before the sequence update. Wait for the
            # ordered mode event instead of resetting a page early.
            pass
        after = (app.mode, self.state.current())
        if before != after:
            self.state.changed.set()
            if before[0] != after[0]:
                if hasattr(self.state, "menu_changed"): self.state.menu_changed.set()
                LOG.warning("Captain display mode: %s",self.state.mode)
        return True


async def watch_mode(state):
    while True:
        try:
            ids = await asyncio.to_thread(find_refs)
            names = {str(v):k for k,v in ids.items()}
            bridge = Bridge(state)
            async with websockets.connect(ff.BASE_WEBSOCKET_URI, open_timeout=5) as ws:
                await ws.send(json.dumps({"type":"dataref_subscribe_values","req_id":1,
                    "params":{"datarefs":[{"id":v} for v in ids.values()]}}))
                ready = False
                while True:
                    raw = await ws.recv() if ready else await asyncio.wait_for(ws.recv(),5)
                    msg = json.loads(raw)
                    if msg.get("type") == "result" and msg.get("success") is False:
                        raise RuntimeError(f"Subscription rejected: {msg}")
                    if msg.get("type") != "dataref_update_values": continue
                    complete = bridge.update({names[k]:v for k,v in msg.get("data",{}).items() if k in names})
                    if complete and not ready:
                        ready = True
                        state.bridge_ready = True
                        state.menu_changed.set()
                        LOG.warning("OpenCMU bridge connected via WebSocket")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            state.bridge_ready = False
            state.menu_changed.set()
            state.app.select(0)
            state.changed.set()
            LOG.warning("OpenCMU bridge unavailable; using native display: %s",exc)
            await asyncio.sleep(2)


