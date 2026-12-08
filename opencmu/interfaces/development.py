"""Desktop-only synthetic scenarios using the existing runtime services."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone

from ..services.airline import AirlineProfile
from ..services.cpdlc_lab import ProtocolLabATC, ResponseValidationPeer
from ..services.hoppie import Link
from ..services.live_atc import LiveATC
from ..services.mock_atc import MockNetworkATC
from ..services.simbrief import SimBrief
from ..services.telemetry.fixtures import FixtureTelemetry
from ..services.weather.fixtures import FixtureWeather

TRANSPORTS = ('Protocol Lab', 'Local ATC', 'Mock ATC', 'Response Validation Mock')
AIRLINES = ('Configured airline', 'Pagani fixture', 'Raw loadsheet fixture')
PEERS = ('OCMUT1', 'OCMUT2')
OFP = {
    'atc': {'callsign': 'PGI42'}, 'aircraft': {'icaocode': 'B763', 'reg': 'N000SIM'},
    'origin': {'icao_code': 'KJFK'}, 'destination': {'icao_code': 'KORD'},
    'alternate': {'icao_code': 'KMDW'}, 'general': {'route': 'DCT TEST'},
    'params': {'units': 'lbs'}, 'fuel': {'plan_ramp': '42000', 'enroute_burn': '28000'},
    'weights': {'payload': '40000', 'est_zfw': '200000', 'est_tow': '240000', 'est_ldw': '212000'},
}


def fixture_flight(directory):
    def make(root, config, wake):
        return SimBrief(directory, {'pilot_id': '1'}, wake, fetch=lambda _: deepcopy(OFP))
    return make


def no_ofp_fetch(params):
    raise OSError('Offline configuration has no flight service')


def disabled_flight(directory):
    def make(root, config, wake):
        return SimBrief(directory, None, wake, fetch=no_ofp_fetch)
    return make


def fixture_airline(label):
    if label == 'Pagani fixture':
        values = {'preset': 'pagani-air-cargo'}
    elif label == 'Raw loadsheet fixture':
        values = {'preset': 'custom', 'name': 'Offline Raw Loadsheet',
                  'load_control': 'SIMLOAD', 'loadsheet_request': 'SIM REQ LOAD'}
    else:
        return None
    return AirlineProfile.from_settings({'airline': values})


ACTIONS = {
    'Fetch synthetic OFP': 'fetch_ofp', 'Receive generic TELEX': 'telex',
    'Receive synthetic weather': 'weather', 'Receive generic loadsheet': 'raw_sheet',
    'Receive PAC loadsheet': 'pac_sheet', 'Receive revised loadsheet': 'revised',
    'Receive conflicting loadsheet': 'conflicting_sheet', 'Receive flight-not-found': 'no_flight',
    'Accept simulated ATC logon': 'accept', 'Reject simulated ATC logon': 'reject',
    'Receive simulated CPDLC message': 'uplink', 'Generate multiple pending dialogues': 'multiple',
    'Replay duplicate uplink': 'replay', 'Inject conflicting uplink': 'conflict',
    'Simulate service unavailable': 'unavailable', 'Interrupt / restore connection': 'interrupt',
    'Withhold next response acknowledgement': 'uncertain', 'Simulate peer closure': 'close_peer',
}


class FixtureRelayLink(Link):
    """Exercise the shared queue and dispatcher without live relay pacing."""

    display_mode = 'OFFLINE FIXTURE'

    async def request(self, kind, peer='SERVER', packet='', *, guard=None):
        self.last_request = 0
        return await super().request(kind, peer, packet, guard=guard)


class DevelopmentLab:
    def __init__(self, transport, root, wake):
        if transport not in TRANSPORTS:
            raise ValueError('Unknown offline transport')
        self.transport = transport
        self.weather_fixture = FixtureWeather()
        self.telemetry = FixtureTelemetry(wake)
        self.service = None
        self.link = None
        self.peer = None
        self.last_packet = None
        if transport == 'Response Validation Mock':
            self.peer = ResponseValidationPeer(*PEERS)
            self.link = FixtureRelayLink(wake, root=root, credential='FAKE', exchange=self.exchange)
            self.link.mode = 'live'  # Exercise actual Link handling with a fixture exchange only.
            self.service = LiveATC(self.link, validation_peers=PEERS)
        elif transport == 'Mock ATC':
            self.service = MockNetworkATC(structured_requests=True)

    def exchange(self, code, owner, kind, station, body):
        if kind == 'inforeq':
            return [('SERVER', 'INFO', 'SIMULATION WEATHER FIXTURE - ' + body.upper())]
        return self.peer.exchange(code, owner, kind, station, body)

    def bind(self, session):
        self.session = session
        self.link = session.link
        self.service = session.cdu.atc.service

    def make_protocol_lab(self, link):
        if self.transport == 'Protocol Lab':
            return ProtocolLabATC(other_records=link.receive, structured_requests=True)
        return self.service

    def fetch_ofp(self):
        self.session.flight.simbrief.start()
        return 'Synthetic OFP available through FLT INIT / SIMBRIEF. Use REVIEW and ADOPT.'

    def receive(self, station, kind, body):
        if not self.link.active or self.link.busy:
            return 'Connect the simulated ACARS link and wait for it to become idle.'
        self.link.receive([(station, kind, body)])
        return 'Synthetic record delivered to the shared dispatcher.'

    def telex(self):
        return self.receive('SIMDISP', 'telex', 'SYNTHETIC DISPATCH MESSAGE / TEST ONLY')

    def weather_scenario(self, scenario):
        self.weather_fixture.scenario = scenario
        self.link.weather.cache.clear()
        self.link.weather.reset()
        airport = 'EGLL' if scenario == 'international' else 'ZZZZ' if scenario == 'unsupported' else 'KJFK'
        cdu = self.session.cdu
        cdu.select(2)
        cdu.go('ATIS')
        cdu.fields['atis'] = airport
        return f'Fixture ready at {airport}. Review source and type, then select SEND.'

    def weather(self):
        origin = self.session.cdu.fields['origin'] or 'KJFK'
        return self.receive('SERVER', 'info', f'METAR {origin} 121200Z 00000KT 10SM CLR SIM FIXTURE')

    def sheet(self, body, *, structured=False):
        service = self.link.loadsheet
        if not service or service.structured != structured:
            return 'Choose the matching airline fixture in Development Lab Advanced options.'
        if not service.identity or service.status in ('IDLE', 'FAILED', 'SENDING'):
            return 'Send and confirm a LOADSHEET request, then wait for REQUESTED.'
        return self.receive(service.profile.load_control, 'telex', body)

    def raw_sheet(self):
        return self.sheet('SYNTHETIC RAW LOADSHEET\nREVIEW AS TELEX')

    def pac_sheet(self, edition=1, payload=40000):
        c = self.session.cdu
        if c.fields['flight'] != self.link.active or not c.fields['origin'] or not c.fields['destination']:
            return 'Set matching active flight, origin and destination. Adopt the fixture before connecting.'
        now = datetime.now(timezone.utc)
        months = ('JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC')
        date = f'{now.day:02d}{months[now.month-1]}'
        return self.sheet(
            f'LOADSHEET FINAL {now:%H%M}Z EDNO {edition} {self.link.active}/{date} '
            f"{c.fields['origin']} {c.fields['destination']} B763 N000SIM CREW 3 "
            f'ZFW 200000 MAX 240000 TOF 40000 TOW 240000 MAX 300000 TIF 28000 '
            f'LAW 212000 MAX 260000 PAYLOAD {payload} LB WEIGHTS IN LB -- PAC LOAD CONTROL --',
            structured=True)

    def revised(self):
        return self.pac_sheet(2, 41000)

    def conflicting_sheet(self):
        return self.pac_sheet(2, 42000)

    def no_flight(self):
        return self.sheet('PAC LOAD CONTROL NO PAC FLIGHT FOUND FOR THIS CALLSIGN.', structured=True)

    def validation_poll(self):
        self.link.last_request = 0
        error = self.link.submit('poll')
        return error or 'Synthetic poll queued.'

    def accept(self, yes=True):
        if self.peer:
            if self.service.state != 'LOGON RELAYED' or self.link.busy:
                return 'Wait for LOGON RELAYED at the configured test peer.'
            self.peer.uplink(self.service.peer, 'NE', 'LOGON ACCEPTED' if yes else 'LOGON REJECTED')
            return self.validation_poll()
        if isinstance(self.service, ProtocolLabATC) and self.service.accept(yes):
            return 'Synthetic logon reply delivered.'
        return 'Start a test logon in Protocol Lab or Response Validation Mock.'

    def reject(self):
        return self.accept(False)

    def uplink(self, count=1):
        if not self.service.active or self.link.busy:
            return 'Establish a simulated ATC session first.'
        if self.peer:
            for i in range(count):
                self.last_packet = self.peer.uplink(self.service.peer, ('WU', 'R', 'AN')[i % 3],
                                                    f'SYNTHETIC DIALOGUE {i+1}')
            return self.validation_poll()
        scenarios = ('basic', 'roger', 'affirm') if isinstance(self.service, ProtocolLabATC) else ('basic', 'long', 'basic')
        sent = [self.service.inject(scenarios[i]) for i in range(count)]
        return 'Synthetic uplink fixture submitted.' if all(sent) else 'ATC transport unavailable.'

    def multiple(self):
        return self.uplink(3)

    def replay(self):
        if self.peer and self.last_packet and self.service.active and not self.link.busy:
            self.peer.queue(self.service.peer, self.last_packet)
            return self.validation_poll()
        replay = getattr(self.service, 'replay', None)
        if replay and replay():
            return 'Replay submitted.'
        return 'No synthetic uplink to replay on this transport.'

    def conflict(self):
        if self.peer and self.last_packet and self.service.active and not self.link.busy:
            self.peer.queue(self.service.peer, replace(self.last_packet, body='CONFLICTING FIXTURE'))
            return self.validation_poll()
        if isinstance(self.service, ProtocolLabATC) and self.service.last_record:
            station, raw = self.service.last_record
            self.service.ingest_poll(f'ok {{{station} cpdlc {{{raw} CONFLICTING FIXTURE}}}}')
            return 'Conflicting packet submitted.'
        if isinstance(self.service, MockNetworkATC) and self.service.last_envelope:
            server = self.service.server
            server.queue.append(replace(self.service.last_envelope, body='CONFLICTING FIXTURE'))
            self.service.pump()
            return 'Conflicting mock envelope submitted.'
        return 'Use an active fixture transport with a prior uplink.'

    def unavailable(self):
        if self.peer and self.service.active and not self.link.busy:
            self.peer.uplink(self.service.peer, 'NE', 'CPDLC SERVICE UNAVAILABLE')
            return self.validation_poll()
        return 'Service-unavailable protocol is available in Response Validation Mock.'

    def interrupt(self):
        if self.peer and self.link.active and not self.link.busy:
            if self.link.status != 'LINK DEGRADED':
                self.peer.lose_next_poll = True
            return self.validation_poll()
        if isinstance(self.service, MockNetworkATC):
            return 'Mock link restored.' if self.service.toggle_link() else 'Mock link interrupted.'
        if isinstance(self.service, ProtocolLabATC):
            self.service.online = not self.service.online
            return 'Lab link restored.' if self.service.online else 'Lab link interrupted.'
        if self.link.busy:
            return 'Wait for the simulated link to become idle.'
        self.link.clear_connection()
        return 'Synthetic ACARS disconnected. Reconnect from LINK STATUS.'

    def uncertain(self):
        if self.peer:
            self.peer.lose_next_response_ack = True
        elif isinstance(self.service, ProtocolLabATC):
            self.service.lose_next_ack = True
        elif isinstance(self.service, MockNetworkATC):
            self.service.server.lose_next_reply = True
        else:
            return 'Select a mock transport that supports acknowledgement testing.'
        return 'The next synthetic send can lose its acknowledgement.'

    def close_peer(self):
        if self.peer and self.service.can_confirm_closure:
            self.peer.logons.pop(self.service.peer, None)
            return 'Mock peer closure verified independently. Select PEER CLOSED and CONFIRM on the CDU.'
        if isinstance(self.service, ProtocolLabATC) and self.service.finish():
            return 'Synthetic peer confirmed closure.'
        return 'Request an end or enter recovery before testing peer closure.'

    def diagnostics(self):
        return (f'Offline transport: {self.transport}\nACARS: {self.link.status}\n'
                f'ATC: {getattr(self.service, "state", "ACTIVE" if self.service.active else "OFF")}\n'
                f'Duplicates: {getattr(self.service, "duplicates", 0)}\n'
                f'Rejected: {getattr(self.service, "rejected", 0)}')
