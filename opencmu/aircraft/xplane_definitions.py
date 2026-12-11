"""Validate private, per-ACF native acquisition overlays."""
import re

from ..services.telemetry.model import ENGINE_ARRAYS, FLAGS, MAX_ENGINES
from .xplane_mapping import LANDING, METERS_TO_FEET, MS_TO_KNOTS, NATIVE, NativeField, discovery_names

MAX_DEFINITIONS = 32
ENGINE_FIELDS = frozenset(('engine_n1_pct', 'engine_n2_pct'))
# Identity and discontinuity controls remain tied to the native source.
FIELD_UNITS = {
    'latitude_deg': 'deg', 'longitude_deg': 'deg', 'altitude_msl_ft': 'ft',
    'ground_speed_kt': 'kt', 'true_airspeed_kt': 'kt', 'mach': 'ratio',
    'on_ground': 'bool', 'beacon_on': 'bool', 'parking_brake': 'ratio', 'engine_running': 'bool',
    'engine_count': 'count', 'fuel_kg': 'kg', 'gross_weight_kg': 'kg', 'oat_c': 'C',
    'wind_from_true_deg': 'deg', 'wind_speed_kt': 'kt', 'utc_seconds': 's',
    'vertical_speed_fpm': 'fpm', 'indicated_airspeed_kt': 'kt', 'pressure_altitude_ft': 'ft',
    'engine_fuel_flow_kgph': 'kg/h', 'engine_n1_pct': 'percent', 'engine_n2_pct': 'percent',
    'raw_vertical_speed_fpm': 'fpm', 'normal_g': 'g', 'agl_ft': 'ft',
}
CONVERSIONS = {
    ('m', 'ft'): METERS_TO_FEET,
    ('m/s', 'kt'): MS_TO_KNOTS,
    ('m/s', 'fpm'): METERS_TO_FEET * 60,
    ('lb', 'kg'): .45359237,
    ('kg/s', 'kg/h'): 3600,
    ('lb/h', 'kg/h'): .45359237,
    ('ratio', 'percent'): 100,
    ('percent', 'ratio'): .01,
}
NATIVE_NAMES = frozenset(discovery_names(NATIVE | LANDING))
DATAREF_NAME = re.compile(r'[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\Z')


def aircraft_key(path):
    if not isinstance(path, str):
        return ''
    path = path.replace('\\', '/').strip()
    if (not path or len(path) > 256 or path.startswith('/') or ':' in path or
            any(part in ('', '.', '..') for part in path.split('/')) or not path.isprintable()):
        return ''
    return path.casefold() if path.casefold().endswith('.acf') else ''


def _spec(field, row):
    unit = FIELD_UNITS.get(field)
    if unit is None or not isinstance(row, dict) or unit != row.get('unit'):
        return None
    name, kind, native_unit = row.get('dataref'), row.get('type'), row.get('native_unit')
    if (not isinstance(name, str) or len(name) > 160 or not DATAREF_NAME.fullmatch(name)
            or name in NATIVE_NAMES or not isinstance(native_unit, str)):
        return None
    start = row.get('first_index', 0)
    if field == 'engine_running':
        types = ('int_array',)
    elif field in ENGINE_ARRAYS:
        types = ('int_array', 'float_array')
    elif field in FLAGS or field == 'engine_count':
        types = ('int',)
    else:
        types = ('int', 'float', 'double')
    if (kind not in types or type(start) is not int or not 0 <= start < MAX_ENGINES
            or start and field not in ENGINE_ARRAYS):
        return None
    if 'limitations' in row and (not isinstance(row['limitations'], str) or len(row['limitations']) > 512):
        return None
    scale = 1 if native_unit == unit else CONVERSIONS.get((native_unit, unit))
    if scale is not None:
        return NativeField(name, kind, scale, first_index=start)


def definitions(value):
    """Return valid field definitions and a flag for ignored configuration."""
    if not isinstance(value, list) or len(value) > MAX_DEFINITIONS:
        return {}, True
    output = {}
    bad = False
    for row in value:
        key = aircraft_key(row.get('acf_path')) if isinstance(row, dict) else ''
        fields = row.get('fields') if key else None
        if not key or key in output or not isinstance(fields, dict) or len(fields) > len(FIELD_UNITS):
            bad = True
            continue
        selected = {}
        names = set()
        for field, spec in fields.items():
            entry = _spec(field, spec)
            if entry is None or entry.name in names:
                bad = True
            else:
                selected[field] = entry
                names.add(entry.name)
        output[key] = selected
    return output, bad
