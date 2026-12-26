"""Shared gate-to-gate flight records and OOOI lifecycle."""
from dataclasses import dataclass, field, replace
from enum import StrEnum
from math import cos, hypot, radians
import re
from uuid import uuid4
from .telemetry.model import State
from .va_reporting import BookingIdentity

DAY = 86400
EVENTS = ('OUT', 'OFF', 'ON', 'IN')


class Phase(StrEnum):
    IDLE = 'NO ACTIVE FLIGHT'
    PREFLIGHT = 'PREDEPARTURE'
    TAXI_OUT = 'OUT CAPTURED'
    AIRBORNE = 'AIRBORNE'
    TAXI_IN = 'LANDED / TAXI IN'
    AT_GATE = 'IN CAPTURED'
    CLOSED = 'LEG CLOSED INCOMPLETE'
    COMPLETE = 'FLIGHT COMPLETE'


def utc_text(seconds, *, precise=False):
    if seconds is None:
        return '----'
    hours, remainder = divmod(int(seconds) % DAY, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f'{hours:02d}{minutes:02d}{seconds:02d}Z' if precise else f'{hours:02d}{minutes:02d}Z'


@dataclass(frozen=True, slots=True)
class Event:
    at: float
    confirmed: float | None
    method: str
    provider: str
    fuel_kg: float | None = None
    position: tuple[float, float] | None = None
    landing: dict | None = None


@dataclass(slots=True)
class FlightRecord:
    identifier: str
    flight: str
    origin: str
    destination: str
    aircraft: str = ''
    events: dict[str, Event] = field(default_factory=dict)
    reports: dict[str, str] = field(default_factory=dict)
    complete: bool = False
    report_recipient: str = ''
    ofp_flight: str = ''
    ofp_leg: str = ''
    va_booking: BookingIdentity | None = None

    @property
    def archive_status(self):
        return 'COMPLETE' if self.complete and all(name in self.events for name in EVENTS) else 'INCOMPLETE'

    @property
    def reports_open(self):
        return any(state in ('PENDING', 'SENDING') for state in self.reports.values())

    @property
    def ofp_mismatch(self):
        return bool(self.ofp_flight and self.ofp_flight != self.flight)

    @property
    def phase(self):
        if self.complete:
            return Phase.COMPLETE if 'IN' in self.events else Phase.CLOSED
        if 'IN' in self.events:
            return Phase.AT_GATE
        if 'ON' in self.events:
            return Phase.TAXI_IN
        if 'OFF' in self.events:
            return Phase.AIRBORNE
        return Phase.TAXI_OUT if 'OUT' in self.events else Phase.PREFLIGHT

    def elapsed(self, first, last):
        if first in self.events and last in self.events:
            return self.events[last].at - self.events[first].at

    def fuel_used(self, first, last):
        if first in self.events and last in self.events:
            before, after = self.events[first].fuel_kg, self.events[last].fuel_kg
            if before is not None and after is not None:
                return before - after


class Lifecycle:
    def __init__(self, changed=None, *, on_record=None, archive=None):
        self.record = None
        self.archive = archive
        self.changed = changed or (lambda: None)
        self.on_record = on_record or (lambda record: None)

    def record_changed(self):
        self.on_record(self.record)
        self.changed()

    @property
    def phase(self):
        return self.record.phase if self.record else Phase.IDLE

    def start(self, flight, origin, destination, *, ofp_flight='', ofp_leg='', va_booking=None):
        if self.record and not self.record.complete:
            raise ValueError('FINISH CURRENT LEG')
        if self.record and self.record.reports_open:
            raise ValueError('PROGRESS REPORTS PENDING')
        if not re.fullmatch(r'[A-Z0-9]{2,12}', flight or ''):
            raise ValueError('ENTER FLIGHT NUMBER')
        if not all(re.fullmatch(r'[A-Z0-9]{4}', airport or '') for airport in (origin, destination)):
            raise ValueError('ENTER ORIGIN AND DEST')
        if self.archive and self.record and self.record.complete:
            self.archive(self.record)
        self.record = FlightRecord(uuid4().hex, flight, origin, destination, ofp_flight=ofp_flight,
                                   ofp_leg=ofp_leg, va_booking=va_booking)
        self.record_changed()

    def note_ofp_mismatch(self, callsign, source):
        record = self.record
        if record and not record.complete and record.flight == callsign and not record.ofp_mismatch:
            record.ofp_flight = source
            self.record_changed()

    def capture(self, name, event, *, correction=False, observed=False):
        record = self.record
        if (record is None or name not in EVENTS
                or record.complete and not correction and (not observed or record.phase != Phase.COMPLETE)):
            raise ValueError('NO ACTIVE EVENT')
        index = EVENTS.index(name)
        if correction:
            if name not in record.events:
                raise ValueError('EVENT NOT CAPTURED')
        elif name in record.events:
            raise ValueError('EVENT ALREADY CAPTURED')
        elif not observed and any(key not in record.events for key in EVENTS[:index]):
            raise ValueError('EVENT OUT OF ORDER')
        previous = next((record.events[key] for key in reversed(EVENTS[:index]) if key in record.events), None)
        following = next((record.events[key] for key in EVENTS[index + 1:] if key in record.events), None)
        if (previous and event.at < previous.at) or (following and event.at > following.at):
            raise ValueError('TIME OUT OF SEQUENCE')
        record.events[name] = event
        record.events = {key: record.events[key] for key in EVENTS if key in record.events}
        self.record_changed()

    def finish(self):
        if self.phase != Phase.AT_GATE:
            raise ValueError('IN NOT CAPTURED')
        self.record.complete = True
        self.record_changed()

    def close_incomplete(self):
        if not self.record or self.record.complete or self.phase == Phase.AT_GATE:
            raise ValueError('NO INCOMPLETE LEG')
        self.record.complete = True
        self.record_changed()


@dataclass(frozen=True, slots=True)
class Rules:
    out_brake: bool = True
    out_beacon: bool = True
    in_brake: bool = True
    in_beacon: bool = True

    @classmethod
    def load(cls, settings):
        values = settings if isinstance(settings, dict) else {}
        return cls(**{key: values[key] for key in ('out_brake', 'out_beacon', 'in_brake', 'in_beacon')
                      if type(values.get(key)) is bool})


@dataclass(slots=True)
class Candidate:
    sample: float
    event: Event


MAX_GAP = 2.5
MAX_ARRIVAL_GAP = 8
POSITION_TOLERANCE_NM = .01
STOPPED = .5
MOVING = 1.5
TAXI_IN_SPEED = 30
OUT_SECONDS = 3
OFF_SECONDS = 3
ON_SECONDS = 5
AIR_AGAIN_SECONDS = 3
IN_SECONDS = 5


class Detector(Lifecycle):
    """Consumes publications from the existing telemetry provider."""
    def __init__(self, changed=None, *, rules=None, on_record=None, archive=None, journal=None, enhanced=False):
        super().__init__(changed, on_record=on_record, archive=archive)
        self.journal = journal or (lambda *args, **kw: None)
        self.enhanced = enhanced
        self.observed_ground = False
        self.air_since = None
        self.event_kind = None
        self.rules = rules or Rules()
        self.context = None
        self.previous_snapshot = self.reconnect_from = None
        self.last = None
        self.utc = None
        self.ground = None
        self.parked = False
        self.taxi_observed = False
        self.candidate = None
        self.air_again = None
        self.confirming_in = None
        self.ground_since = None
        self.arrival_sample = None
        self.interruption = None
        self.arrival_for_review = None
        self.suspended = False
        self.status = 'WAITING FOR LEG'

    def _status(self, status):
        if self.status != status:
            self.status = status
            if self.enhanced or status in ('WAITING FOR TELEMETRY', 'RESUME REQUIRED', 'AIRCRAFT MISMATCH'):
                self.journal('oooi', 'detector_state', outcome=status, throttle=True)
            self.changed()

    def new_segment(self):
        self.last = None
        self.air_since = None
        self.event_kind = None
        self.ground = None
        self.parked = False
        self.taxi_observed = False
        self.candidate = self.air_again = self.confirming_in = self.ground_since = None
        self.arrival_sample = self.interruption = None

    def interrupt_arrival(self):
        if self.candidate and (self.event_kind in ('ON', 'IN') or self.phase in (Phase.AIRBORNE, Phase.TAXI_IN)):
            name = 'IN' if self.event_kind == 'IN' or self.phase == Phase.TAXI_IN else 'ON'
            self.arrival_for_review = name, self.candidate.event.at
        self.new_segment()

    def resume_arrival(self, snapshot, utc):
        previous = self.arrival_sample
        if (previous is None or not self.ground or self.air_again is not None
                or snapshot.value('on_ground') is not True):
            return False
        elapsed = snapshot.sampled_at - previous.sampled_at
        simulated = utc - self.utc
        paused = self.interruption == State.PAUSED
        if paused:
            if not 0 <= simulated <= 2:
                return False
        elif not (elapsed <= MAX_ARRIVAL_GAP and 0 <= simulated <= elapsed + 2):
            return False
        lat, lon = snapshot.value('latitude_deg'), snapshot.value('longitude_deg')
        old_lat, old_lon = previous.value('latitude_deg'), previous.value('longitude_deg')
        if None in (lat, lon, old_lat, old_lon):
            return False
        east = ((lon - old_lon + 180) % 360 - 180) * cos(radians((lat + old_lat) / 2))
        motion = 0.0
        if self.event_kind == 'IN' or self.phase == Phase.TAXI_IN:
            brake = snapshot.value('parking_brake')
            if (snapshot.value('ground_speed_kt') > STOPPED
                    or (self.rules.in_brake and (brake is None or brake < .95))):
                return False
        elif not paused:
            speed = max(previous.value('ground_speed_kt'), snapshot.value('ground_speed_kt'))
            motion = (speed + 15) * simulated / 3600
        if 60 * hypot(lat - old_lat, east) > POSITION_TOLERANCE_NM + motion:
            return False
        self.candidate = replace(self.candidate, sample=snapshot.sampled_at)
        self.ground_since = self.confirming_in = self.interruption = None
        return True

    def start(self, flight, origin, destination, *, ofp_flight='', ofp_leg='', va_booking=None):
        super().start(flight, origin, destination, ofp_flight=ofp_flight, ofp_leg=ofp_leg,
                      va_booking=va_booking)
        self.journal('oooi', 'initialized', flight=flight)
        self.observed_ground = False
        self.new_segment()
        self.context = self.utc = self.arrival_for_review = None
        self.previous_snapshot = self.reconnect_from = None
        self.suspended = False
        self._status('WAITING FOR TELEMETRY')

    def resume(self, snapshot):
        if not self.record or self.record.complete or self.phase == Phase.AT_GATE:
            raise ValueError('NO ACTIVE LEG')
        if not self.suspended:
            raise ValueError('REVIEW AUTO STATUS')
        if not self.valid(snapshot):
            raise ValueError('TELEMETRY UNAVAILABLE')
        aircraft = snapshot.value('aircraft_id')
        if self.record.aircraft and self.record.aircraft != aircraft:
            raise ValueError('AIRCRAFT MISMATCH')
        self.context = (snapshot.provider, snapshot.generation)
        self.previous_snapshot = self.reconnect_from = None
        self.suspended = False
        self.new_segment()
        self.journal('oooi', 'manual_resume', flight=self.record.flight)
        self._status('WAITING FOR NEW SAMPLE')

    @staticmethod
    def valid(snapshot):
        return (snapshot.state == State.CONNECTED and snapshot.sampled_at is not None
                and snapshot.value('paused') is False and snapshot.value('replay') is False
                and bool(snapshot.value('aircraft_id'))
                and snapshot.value('utc_seconds') is not None
                and snapshot.value('on_ground') is not None
                and snapshot.value('ground_speed_kt') is not None)

    @staticmethod
    def event(snapshot, utc):
        lat, lon = snapshot.value('latitude_deg'), snapshot.value('longitude_deg')
        position = (lat, lon) if lat is not None and lon is not None else None
        return Event(utc, None, 'AUTO', snapshot.provider, snapshot.value('fuel_kg'), position)

    def detected(self, name, utc):
        event = replace(self.candidate.event, confirmed=utc)
        self.candidate = self.air_again = self.confirming_in = None
        self.arrival_sample = None
        if self.arrival_for_review and self.arrival_for_review[0] == name:
            self.arrival_for_review = None
        self.capture(name, event, observed=True)
        self.journal('oooi', 'captured', flight=self.record.flight, component=name, outcome='AUTO')
        self._status('IN CAPTURED' if name == 'IN' else 'AUTO ARMED')

    @staticmethod
    def continuous_reconnect(before, after):
        if (before is None or before.provider != after.provider or before.mapping != after.mapping
                or before.value('aircraft_id') != after.value('aircraft_id')):
            return False
        elapsed = after.sampled_at - before.sampled_at
        if not 0 < elapsed <= 15:
            return False
        for name in ('uptime', 'flight_clock'):
            old, new = before.value(name), after.value(name)
            if old is None or new is None or not 0 < new - old <= elapsed + 3:
                return False
        utc = (after.value('utc_seconds') - before.value('utc_seconds')) % DAY
        if utc > elapsed + 3 or before.value('on_ground') != after.value('on_ground'):
            return False
        lat, lon = after.value('latitude_deg'), after.value('longitude_deg')
        old_lat, old_lon = before.value('latitude_deg'), before.value('longitude_deg')
        if None in (lat, lon, old_lat, old_lon):
            return False
        east = ((lon - old_lon + 180) % 360 - 180) * cos(radians((lat + old_lat) / 2))
        speed = max(before.value('ground_speed_kt'), after.value('ground_speed_kt'))
        return 60 * hypot(lat - old_lat, east) <= .02 + (speed + 15) * elapsed / 3600

    def observe(self, snapshot, landing_window=None):
        record = self.record
        if not record or record.complete or 'IN' in record.events:
            return
        phase = record.phase
        context = (snapshot.provider, snapshot.generation)
        if not self.valid(snapshot):
            if snapshot.state in (State.DISCONNECTED, State.STALE):
                self.reconnect_from = self.previous_snapshot
            elif snapshot.state == State.CONNECTING and self.reconnect_from is not None:
                self._status('WAITING FOR TELEMETRY')
                return
            elif snapshot.state in (State.CHANGED, State.REPLAY, State.UNAVAILABLE):
                self.reconnect_from = None
                self.previous_snapshot = None
                self.observed_ground = False
            if self.candidate and self.arrival_sample and context == self.context and snapshot.state in (
                    State.PAUSED, State.CONNECTED, State.STALE, State.DISCONNECTED):
                if self.interruption is None:
                    timely_pause = (snapshot.state == State.PAUSED and snapshot.sampled_at is not None
                                    and 0 < snapshot.sampled_at - self.last <= MAX_GAP)
                    self.interruption = State.PAUSED if timely_pause else State.STALE
                elif snapshot.state != State.PAUSED:
                    self.interruption = snapshot.state
            else:
                self.interrupt_arrival()
            if not self.suspended:
                self._status('WAITING FOR TELEMETRY')
            return
        aircraft = snapshot.value('aircraft_id')
        if not self.suspended and self.context != context and self.continuous_reconnect(self.reconnect_from, snapshot):
            self.context = context
            self.journal('oooi', 'automatic_resume', flight=self.record.flight)
        self.reconnect_from = None
        if (self.suspended or (self.context is not None and self.context != context)
                or (self.record.aircraft and aircraft != self.record.aircraft)):
            self.suspended = True
            self.interrupt_arrival()
            self._status('AIRCRAFT MISMATCH' if self.record.aircraft and aircraft != self.record.aircraft
                         else 'RESUME REQUIRED')
            return
        if not self.record.aircraft:
            self.record.aircraft = aircraft
            self.record_changed()
        self.context = context
        now = snapshot.sampled_at
        if self.last is not None and now <= self.last:
            return
        continuity = self.last is not None and now - self.last <= MAX_GAP and self.interruption is None
        raw_utc = snapshot.value('utc_seconds')
        anchor = self.utc
        if anchor is None and self.record.events:
            anchor = next(reversed(self.record.events.values())).at
        utc = raw_utc if anchor is None else raw_utc + DAY * round((anchor - raw_utc) / DAY)
        if (continuity and self.utc is not None
                and not 0 <= utc - self.utc <= (now - self.last) * 128 + 3):
            self.suspended = True
            self.interrupt_arrival()
            self._status('RESUME REQUIRED')
            return
        if not continuity and not self.resume_arrival(snapshot, utc):
            self.interrupt_arrival()
        previous_ground = self.ground
        self.last, self.utc = now, utc
        self.previous_snapshot = snapshot
        self.ground = snapshot.value('on_ground')
        speed = snapshot.value('ground_speed_kt')
        if self.record.events and utc < next(reversed(self.record.events.values())).at:
            self.interrupt_arrival()
            self._status('UTC BEFORE LAST EVENT')
            return
        if phase in (Phase.PREFLIGHT, Phase.TAXI_OUT):
            self._departure(snapshot, speed, previous_ground, landing_window)
        elif phase == Phase.AIRBORNE:
            if self.event_kind == 'IN' and not self.ground:
                self.event_kind = None
                self.taxi_observed = False
                self.candidate = self.confirming_in = None
            if self.event_kind == 'IN':
                self._in(snapshot, speed)
            else:
                self._on(snapshot, speed, previous_ground, landing_window)
        else:
            self._in(snapshot, speed)
        self.arrival_sample = (snapshot if self.candidate and self.ground
                               and (self.event_kind in ('ON', 'IN') or self.phase in (Phase.AIRBORNE, Phase.TAXI_IN)) else None)

    def _departure(self, snapshot, speed, previous_ground, landing_window):
        if not self.ground:
            if not self.observed_ground:
                return
            if self.event_kind != 'OFF':
                self.candidate = None
                self.event_kind = 'OFF'
            if self.air_since is None:
                self.air_since = self.last
            self._off(snapshot, speed, previous_ground)
            return
        if self.event_kind == 'ON' or (self.air_since is not None and self.last - self.air_since >= OFF_SECONDS):
            self.event_kind = 'ON'
            self._on(snapshot, speed, previous_ground, landing_window)
            return
        self.air_since = None
        self.observed_ground = True
        if self.event_kind == 'OFF':
            self.candidate = None
        self.event_kind = None
        if self.phase == Phase.PREFLIGHT:
            self._out(snapshot, speed)
        else:
            self._off(snapshot, speed, previous_ground)

    def _out(self, snapshot, speed):
        brake, beacon = snapshot.value('parking_brake'), snapshot.value('beacon_on')
        if not self.ground:
            self.parked = False
        elif speed <= STOPPED and (not self.rules.out_brake or brake is not None and brake >= .95):
            if not self.parked:
                self.journal('oooi', 'parked_baseline', flight=self.record.flight, throttle=True)
            self.parked = True
        eligible = (self.ground and self.parked and speed >= MOVING
                    and (not self.rules.out_brake or brake is not None and brake <= .05)
                    and (not self.rules.out_beacon or beacon is True))
        if not eligible:
            self.candidate = None
            self._status('WAITING FOR MOVEMENT' if self.parked else 'WAITING FOR PARKED BASELINE')
        else:
            if self.candidate is None:
                self.candidate = Candidate(self.last, self.event(snapshot, self.utc))
                self._status('OUT CONFIRMING')
            if self.last - self.candidate.sample >= OUT_SECONDS:
                self.detected('OUT', self.utc)

    def _off(self, snapshot, speed, previous_ground):
        if self.ground:
            self.candidate = None
            self._status('WAITING FOR TAKEOFF')
        elif previous_ground is True and speed >= MOVING:
            self.candidate = Candidate(self.last, self.event(snapshot, self.utc))
            self._status('OFF CONFIRMING')
        elif self.candidate and self.last - self.candidate.sample >= OFF_SECONDS:
            self.detected('OFF', self.utc)
        elif self.candidate is None:
            self._status('TAKEOFF NOT OBSERVED')

    def _on(self, snapshot, speed, previous_ground, landing_window):
        if not self.ground:
            self.ground_since = None
            if self.candidate is not None:
                self.air_again = self.last if self.air_again is None else self.air_again
                if self.last - self.air_again < AIR_AGAIN_SECONDS:
                    return
            self.candidate = self.air_again = None
            self._status('WAITING FOR LANDING')
            return
        if self.air_again is not None and self.last - self.air_again >= AIR_AGAIN_SECONDS:
            self.candidate = None
        if self.ground_since is None:
            self.ground_since = self.last
        if self.candidate is None and previous_ground is False:
            event = self.event(snapshot, self.utc)
            self.arrival_for_review = None
            self.candidate = Candidate(self.last, self.touchdown(event, landing_window))
            self._status('LANDING PROVISIONAL')
        self.air_again = None
        if (self.candidate and speed <= TAXI_IN_SPEED
                and self.last - self.candidate.sample >= ON_SECONDS and self.last - self.ground_since >= 2):
            self._observe_taxi(snapshot, speed)
            self.detected('ON', self.utc)
        elif self.candidate is None:
            if self.phase == Phase.AIRBORNE and speed <= TAXI_IN_SPEED:
                self._observe_taxi(snapshot, speed)
                if self.taxi_observed and speed <= STOPPED:
                    self.event_kind = 'IN'
                    self._in(snapshot, speed)
                    return
            self._status('REVIEW ON TIME' if self.arrival_for_review else 'LANDING NOT OBSERVED')

    def touchdown(self, event, landing_window):
        window = landing_window() if landing_window else None
        if (window is None or window.generation != self.context[1] or window.first_contact_at is None
                or not 0 <= self.last - window.first_contact_at <= 1):
            return event
        samples, contact_at = window.observations, window.first_contact_at
        contact = next((item for item in samples if item.received_at == contact_at
                        and item.updated('on_ground') and item.reading('on_ground').value is True), None)
        if contact is None:
            return event
        raw = contact.reading('utc_seconds').value
        at = event.at if raw is None else raw + DAY * round((event.at - raw) / DAY)
        if not max((item.at for item in self.record.events.values()), default=at) <= at <= event.at:
            at = event.at
        descent = next((item.reading('raw_vertical_speed_fpm').value for item in reversed(samples)
                        if 0 < contact_at - item.received_at <= 1
                        and item.updated('raw_vertical_speed_fpm')
                        and item.reading('raw_vertical_speed_fpm').value is not None), None)
        loads = (item.reading('normal_g').value for item in samples if item.received_at >= contact_at
                 and item.updated('normal_g') and item.reading('normal_g').value is not None)
        landing = {'descent_fpm': descent, 'observed_peak_g': max(loads, default=None)}
        lat, lon = contact.reading('latitude_deg').value, contact.reading('longitude_deg').value
        position = (lat, lon) if lat is not None and lon is not None else event.position
        fuel = contact.reading('fuel_kg').value
        return replace(event, at=at, fuel_kg=event.fuel_kg if fuel is None else fuel,
                       position=position, landing=landing)

    def recover(self, record):
        self.record = record
        self.previous_snapshot = self.reconnect_from = None
        if record is not None:
            self.suspended = not record.complete and 'IN' not in record.events
            if self.suspended:
                self.status = 'RESUME REQUIRED'

    def manual(self, name, text):
        if not self.record or name not in EVENTS:
            raise ValueError('NO ACTIVE EVENT')
        match = re.fullmatch(r'([01][0-9]|2[0-3])([0-5][0-9])([0-5][0-9])?Z?', text)
        if not match:
            raise ValueError('ENTER HHMM[SS]Z')
        hour, minute, second = (int(unit or 0) for unit in match.groups())
        raw = hour * 3600 + minute * 60 + second
        existing = self.record.events
        prior = next((existing[key] for key in reversed(EVENTS[:EVENTS.index(name)]) if key in existing), None)
        correction = name in existing
        if correction:
            anchor = existing[name].at
            at = raw + DAY * round((anchor - raw) / DAY)
        elif prior is not None:
            at = raw + DAY * (prior.at // DAY)
            if at < prior.at:
                # Only a near-midnight backward clock denotes next day.
                if prior.at - at < DAY / 2:
                    raise ValueError('TIME OUT OF SEQUENCE')
                at += DAY
        else:
            following = next((existing[key] for key in EVENTS[EVENTS.index(name) + 1:] if key in existing), None)
            anchor = following.at if following else self.utc
            at = raw if anchor is None else raw + DAY * round((anchor - raw) / DAY)
        self.capture(name, Event(at, self.utc if self.utc is not None and self.utc >= at else None,
                                 'CORR' if correction else 'MAN', 'CDU'), correction=correction, observed=True)
        self.journal('oooi', 'captured', flight=self.record.flight, component=name,
                     outcome='CORR' if correction else 'MAN')
        if self.arrival_for_review and self.arrival_for_review[0] == name:
            self.arrival_for_review = None
        self.new_segment()
        if not self.suspended:
            self._status('MANUAL ENTRY RECORDED')

    def finish(self):
        super().finish()
        self.journal('oooi', 'completed', flight=self.record.flight)

    def _observe_taxi(self, snapshot, speed):
        brake = snapshot.value('parking_brake')
        if speed > STOPPED or (self.rules.in_brake and brake is not None and brake <= .05):
            self.taxi_observed = True

    def _in(self, snapshot, speed):
        if not self.ground:
            self.taxi_observed = False
            self.candidate = self.confirming_in = None
            self.air_again = self.last if self.air_again is None else self.air_again
            if self.last - self.air_again >= AIR_AGAIN_SECONDS:
                self.record.events.pop('ON')
                self.event_kind = 'ON'
                self.observed_ground = True
                self.air_since = self.last
                self.air_again = None
                self.record_changed()
                self._status('WAITING FOR LANDING')
            return
        self.air_again = None
        self._observe_taxi(snapshot, speed)
        if not self.taxi_observed:
            self._status('REVIEW IN TIME' if self.arrival_for_review else 'ON BLOCK NOT OBSERVED')
            return
        brake = snapshot.value('parking_brake')
        if speed > STOPPED or (self.rules.in_brake and (brake is None or brake < .95)):
            self.candidate = self.confirming_in = None
            self._status('WAITING FOR ON BLOCK')
            return
        if self.candidate is None:
            if self.arrival_for_review and self.arrival_for_review[0] == 'IN':
                self.arrival_for_review = None
            self.candidate = Candidate(self.last, self.event(snapshot, self.utc))
        beacon = snapshot.value('beacon_on')
        count, engines = snapshot.value('engine_count'), snapshot.value('engine_running')
        if not count or engines is None or len(engines) != count:
            self.confirming_in = None
            self._status('ENGINE STATUS UNAVAILABLE')
        elif any(engines) or (self.rules.in_beacon and beacon is not False):
            self.confirming_in = None
            self._status('WAITING FOR SHUTDOWN')
        elif self.confirming_in is None:
            self.confirming_in = self.last
            self._status('IN CONFIRMING')
        elif self.last - self.confirming_in >= IN_SECONDS:
            self.detected('IN', self.utc)
