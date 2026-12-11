"""Documented native X-Plane fields and their normalized units."""
import base64
import binascii
from dataclasses import dataclass
import re

from ..services.telemetry.model import ENGINE_ARRAYS, FLAGS, MAX_ENGINES, number

METERS_TO_FEET = 1 / .3048
MS_TO_KNOTS = 3600 / 1852


@dataclass(frozen=True, slots=True)
class NativeField:
    name: str
    wire_type: str
    scale: float = 1
    fallback: str = ''
    first_index: int = 0


NATIVE = {
    'aircraft_id': NativeField('sim/aircraft/view/acf_relative_path', 'data'),
    'icao_type': NativeField('sim/aircraft/view/acf_ICAO', 'data'),
    'latitude_deg': NativeField('sim/flightmodel/position/latitude', 'double'),
    'longitude_deg': NativeField('sim/flightmodel/position/longitude', 'double'),
    'altitude_msl_ft': NativeField('sim/flightmodel/position/elevation', 'double', METERS_TO_FEET),
    'ground_speed_kt': NativeField('sim/flightmodel2/position/groundspeed', 'float', MS_TO_KNOTS),
    'true_airspeed_kt': NativeField('sim/flightmodel2/position/true_airspeed', 'float', MS_TO_KNOTS),
    'mach': NativeField('sim/flightmodel/misc/machno', 'float'),
    'on_ground': NativeField('sim/flightmodel/failures/onground_any', 'int'),
    'parking_brake': NativeField('sim/cockpit2/controls/parking_brake_ratio', 'float',
                                 fallback='sim/flightmodel/controls/parkbrake'),
    'engine_running': NativeField('sim/flightmodel/engine/ENGN_running', 'int_array',
                                  fallback='sim/flightmodel2/engines/engine_is_burning_fuel'),
    'beacon_on': NativeField('sim/cockpit2/switches/beacon_on', 'int',
                             fallback='sim/cockpit/electrical/beacon_lights_on'),
    'engine_count': NativeField('sim/aircraft/engine/acf_num_engines', 'int'),
    'fuel_kg': NativeField('sim/flightmodel/weight/m_fuel_total', 'float'),
    'gross_weight_kg': NativeField('sim/flightmodel/weight/m_total', 'float'),
    'oat_c': NativeField('sim/weather/aircraft/temperature_ambient_deg_c', 'float',
                         fallback='sim/weather/temperature_ambient_c'),
    'wind_from_true_deg': NativeField('sim/weather/aircraft/wind_now_direction_degt', 'float',
                                      fallback='sim/weather/wind_direction_degt'),
    'wind_speed_kt': NativeField('sim/weather/aircraft/wind_now_speed_msc', 'float', MS_TO_KNOTS,
                                 'sim/weather/wind_speed_kt'),
    'paused': NativeField('sim/time/paused', 'int'),
    'replay': NativeField('sim/time/is_in_replay', 'int'),
    'utc_seconds': NativeField('sim/time/zulu_time_sec', 'float'),
    'vertical_speed_fpm': NativeField('sim/flightmodel/position/vh_ind_fpm', 'float'),
    'engine_fuel_flow_kgph': NativeField('sim/cockpit2/engine/indicators/fuel_flow_kg_sec', 'float_array', 3600,
                                         'sim/flightmodel/engine/ENGN_FF_'),
    'indicated_airspeed_kt': NativeField('sim/flightmodel/position/indicated_airspeed', 'float'),
    'pressure_altitude_ft': NativeField('sim/flightmodel2/position/pressure_altitude', 'double'),
    'simulation_rate': NativeField('sim/time/sim_speed', 'int'),
    'flight_clock': NativeField('sim/time/total_flight_time_sec', 'float'),
    'uptime': NativeField('sim/time/total_running_time_sec', 'float'),
}
LANDING = {
    'raw_vertical_speed_fpm': NativeField('sim/flightmodel/position/local_vy', 'float', METERS_TO_FEET * 60),
    'normal_g': NativeField('sim/flightmodel/forces/g_nrml', 'float'),
    'agl_ft': NativeField('sim/flightmodel/position/y_agl', 'float', METERS_TO_FEET),
}


def discovery_names(specs):
    return tuple(dict.fromkeys(name for spec in specs.values() for name in (spec.name, spec.fallback) if name))


DISCOVERY_NAMES = discovery_names(NATIVE)


def mapping(records, specs=NATIVE):
    by_name = {row['name']: row for row in records if isinstance(row, dict)
               and isinstance(row.get('name'), str) and type(row.get('id')) is int and row['id'] >= 0}
    selected = {}
    for name, spec in specs.items():
        for candidate in (spec.name, spec.fallback):
            row = by_name.get(candidate)
            if row and row.get('value_type') == spec.wire_type:
                selected.setdefault(str(row['id']), name)
                break
    return selected


def native_text(raw):
    if isinstance(raw, str) and len(raw) <= 4096:
        try:
            data = base64.b64decode(raw, validate=True)
            return data.split(b'\x00', 1)[0].decode('utf-8').strip()
        except (binascii.Error, UnicodeError):
            pass
    return ''


def text_field(field, raw):
    value = native_text(raw)
    if field == 'icao_type':
        return value.upper() if re.fullmatch(r'[A-Z0-9]{2,4}', value.upper()) else None
    path = value.replace('\\', '/')
    if path and not path.startswith('/') and ':' not in path and '..' not in path.split('/'):
        return path


def _flag(value):
    return bool(value) if type(value) is int and value in (0, 1) else None


def scaled(value, factor):
    if number(value, -1e9, 1e9):
        return value if factor == 1 else value * factor


def normalize(raw, specs=NATIVE | LANDING):
    values = {}
    count = raw.get('engine_count')
    for field, value in raw.items():
        if field in ('flight_clock', 'uptime'):
            continue
        if field in ('aircraft_id', 'icao_type'):
            values[field] = text_field(field, value)
        elif field in FLAGS:
            values[field] = _flag(value)
        elif field == 'engine_count':
            values[field] = value
        elif field in ENGINE_ARRAYS:
            spec = specs[field]
            start = spec.first_index
            if (type(count) is int and isinstance(value, list)
                    and 0 <= count <= MAX_ENGINES and start + count <= len(value) <= MAX_ENGINES + start):
                members = value[start:start + count]
                if field == 'engine_running':
                    values[field] = tuple(_flag(item) for item in members)
                else:
                    values[field] = tuple(
                        None if (spec.wire_type == 'int_array' and type(item) is not int)
                        or not number(item, 0, 1e9) else scaled(item, spec.scale)
                        for item in members)
            else:
                values[field] = None
        elif specs[field].wire_type == 'int' and type(value) is not int:
            values[field] = None
        else:
            values[field] = scaled(value, specs[field].scale)
    return values
