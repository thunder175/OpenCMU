"""Short-lived approach and contact observations. No landing classification."""
from collections import deque
from dataclasses import dataclass

from .model import FRESH_SECONDS, INVALID, MISSING, Quality, Reading, UNSUPPORTED, checked, number

APPROACH_AGL_FT = 500
PRE_SECONDS = 5.0
POST_SECONDS = 1.0
MAX_SAMPLES = 50
POST_RESERVE = 10
FIELDS = ('on_ground', 'raw_vertical_speed_fpm', 'normal_g', 'agl_ft', 'ground_speed_kt',
          'indicated_airspeed_kt', 'utc_seconds', 'latitude_deg', 'longitude_deg', 'gross_weight_kg',
          'fuel_kg', 'simulation_rate')
FIELD_INDEX = {field: index for index, field in enumerate(FIELDS)}


@dataclass(frozen=True, slots=True)
class Observation:
    received_at: float
    readings: tuple[Reading, ...]
    updated_mask: int

    def reading(self, field):
        return self.readings[FIELD_INDEX[field]]

    def updated(self, field):
        return bool(self.updated_mask & (1 << FIELD_INDEX[field]))


@dataclass(frozen=True, slots=True)
class Window:
    generation: int
    first_contact_at: float | None
    observations: tuple[Observation, ...]


class LandingCapture:
    def __init__(self):
        self.clear()

    def clear(self):
        self.samples = None
        self.contact = None
        self.latest_frame = None
        self.post_samples = 0

    def setup(self, supported, scales, generation):
        self.clear()
        self.fields = tuple((index, field, scales.get(field, 1)) for index, field in enumerate(FIELDS)
                            if field in supported)
        self.agl_scale = scales.get('agl_ft', 1)
        self.generation = generation

    def status(self, now):
        if self.samples is None or now - self.latest_frame >= FRESH_SECONDS:
            return 'INACTIVE', 0
        if self.contact is not None and now - self.contact >= POST_SECONDS:
            return 'INACTIVE', 0
        return ('POST CONTACT' if self.contact is not None else 'ARMED'), len(self.samples)

    def window(self, now):
        if self.status(now)[1]:
            return Window(self.generation, self.contact, tuple(self.samples))

    def observe(self, raw, updates, now):
        if any(type(raw.get(field)) is not int or raw[field] != 0 for field in ('paused', 'replay')):
            self.clear()
            return
        ground = raw.get('on_ground')
        if type(ground) is not int or ground not in (0, 1):
            self.clear()
            return
        post_contact = self.contact is not None
        if post_contact:
            if now - self.contact >= POST_SECONDS:
                self.clear()
                return
            if self.post_samples >= POST_RESERVE:
                return
        elif ground:
            if self.samples is None or 'on_ground' not in updates:
                self.clear()
                return
        else:
            agl = raw.get('agl_ft')
            if not number(agl, -1e9, 1e9) or not -100 <= agl * self.agl_scale <= APPROACH_AGL_FT:
                self.clear()
                return
            if self.samples is None:
                self.samples = deque(maxlen=MAX_SAMPLES)
        self.latest_frame = now

        if self.contact is None:
            while self.samples and now - self.samples[0].received_at >= PRE_SECONDS:
                self.samples.popleft()
            if ground:
                if not self.samples:
                    self.clear()
                    return
                while len(self.samples) >= MAX_SAMPLES - POST_RESERVE:
                    self.samples.popleft()
                self.contact = now

        mask = 0
        for index, field, _ in self.fields:
            if field in updates:
                mask |= 1 << index
        if not mask:
            return
        readings = [UNSUPPORTED] * len(FIELDS)
        for index, field, scale in self.fields:
            if field not in raw:
                readings[index] = MISSING
                continue
            value = raw[field]
            if field == 'on_ground':
                value = bool(value)
            elif not number(value, -1e9, 1e9):
                readings[index] = INVALID
                continue
            else:
                value *= scale
            value = checked(field, value, None)
            readings[index] = INVALID if value is None else Reading(Quality.VALID, value)
        self.samples.append(Observation(now, tuple(readings), mask))
        if post_contact:
            self.post_samples += 1
