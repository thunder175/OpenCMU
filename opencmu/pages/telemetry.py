"""Shared 24-column read-only aircraft telemetry diagnostics."""
from pathlib import PurePosixPath

from ..display.units import pounds
from ..services.telemetry.model import Quality

TELEMETRY = 'CONFIG TELEMETRY'
TITLES = ('AIRCRAFT STATUS', 'POS / ENVIRONMENT', 'AIRCRAFT STATE', 'FLIGHT PARAMETERS')
QUALITY_LABELS = {Quality.UNSUPPORTED: 'UNSUP', Quality.UNAVAILABLE: '----'}


def display(snapshot, field, spec='', *, unit=None):
    reading = snapshot.readings[field]
    if reading.quality != Quality.VALID:
        return QUALITY_LABELS.get(reading.quality, reading.quality.value)
    value = reading.value
    if type(value) is bool:
        return 'YES' if value else 'NO'
    return unit(value) if unit else format(value, spec)


def utc(snapshot):
    value = snapshot.value('utc_seconds')
    if value is None:
        return display(snapshot, 'utc_seconds')
    seconds = int(value)
    return f'{seconds // 3600:02}:{seconds % 3600 // 60:02}:{seconds % 60:02}Z'


def engine_state(snapshot):
    value = snapshot.value('engine_running')
    if value is None:
        return display(snapshot, 'engine_running')
    return ''.join('Y' if running else '-' for running in value) or 'NONE'


def render_telemetry(frame, snapshot, page, capture=('OFF', 0)):
    frame.heading(TITLES[page], f'{page + 1}/{len(TITLES)}')
    if page == 0:
        age = snapshot.age()
        provider = {'NATIVE WEB API': 'NATIVE API'}.get(snapshot.provider, snapshot.provider)
        aircraft = snapshot.value('aircraft_id')
        ident = PurePosixPath(aircraft).name[:24] if aircraft else display(snapshot, 'aircraft_id')
        flag = {True: 'Y', False: 'N', None: '?'}
        flags = ' / '.join(flag[snapshot.value(field)] for field in ('paused', 'replay'))
        stats = f'{snapshot.supported_count} SUP {snapshot.unavailable_count} NA'
        lines = (
            ('SIMULATOR', 'PROVIDER', snapshot.simulator, provider),
            ('STATUS', 'AGE', snapshot.state, f'{min(int(age), 999)}S' if age is not None else '----'),
            ('ICAO TYPE', 'MAP', display(snapshot, 'icao_type'), snapshot.mapping),
            ('AIRCRAFT ID', '', ident, ''),
            ('FIELDS', 'PAUSE / REPLAY', stats, flags),
        )
        if snapshot.error:
            frame.put(11, snapshot.error[:24], size=1, color='a')
    elif page == 1:
        lines = (
            ('LAT DEG', 'LON DEG', display(snapshot, 'latitude_deg', '+.4f'), display(snapshot, 'longitude_deg', '+.4f')),
            ('ALT MSL FT', 'GS KT', display(snapshot, 'altitude_msl_ft', '.0f'), display(snapshot, 'ground_speed_kt', '.0f')),
            ('TAS KT', 'MACH', display(snapshot, 'true_airspeed_kt', '.0f'), display(snapshot, 'mach', '.3f')),
            ('OAT C', 'SIM UTC', display(snapshot, 'oat_c', '+.1f'), utc(snapshot)),
            ('WIND FROM T', 'WIND KT', display(snapshot, 'wind_from_true_deg', '.0f'), display(snapshot, 'wind_speed_kt', '.0f')),
        )
        if snapshot.provider == 'OFFLINE FIXTURE':
            frame.pair(11, 'UTC DATE UNKNOWN', 'FIXTURE', size=1)
        else:
            frame.center(11, 'SIM UTC DATE UNKNOWN', size=1)
    elif page == 2:
        flow = snapshot.value('engine_fuel_flow_kgph')
        lines = (
            ('ON GROUND', 'PARK BRAKE', display(snapshot, 'on_ground'), display(snapshot, 'parking_brake', '.2f')),
            ('ENGINES', 'RUNNING Y/-', display(snapshot, 'engine_count'), engine_state(snapshot)),
            ('FOB LB', 'GROSS WT LB', display(snapshot, 'fuel_kg', unit=pounds),
             display(snapshot, 'gross_weight_kg', unit=pounds)),
            ('TOTAL FLOW LB/H', 'SIM RATE', pounds(sum(flow)) if flow is not None else display(snapshot, 'engine_fuel_flow_kgph'),
             display(snapshot, 'simulation_rate', '.0f')),
            ('BEACON', '', display(snapshot, 'beacon_on'), ''),
        )
    else:
        phase, count = capture
        engine_readings = (snapshot.readings[name] for name in ('engine_n1_pct', 'engine_n2_pct'))
        engine_states = tuple(f'{len(item.value)} ENG' if item.quality == Quality.VALID else
                              QUALITY_LABELS.get(item.quality, item.quality.value) for item in engine_readings)
        lines = (
            ('VERTICAL FPM', 'IAS KT', display(snapshot, 'vertical_speed_fpm', '+.0f'), display(snapshot, 'indicated_airspeed_kt', '.0f')),
            ('PRESS ALT FT', 'CONTEXT', display(snapshot, 'pressure_altitude_ft', '.0f'), str(snapshot.generation)),
            ('RAW VERT FPM', 'NORMAL G', display(snapshot, 'raw_vertical_speed_fpm', '+.0f'),
             display(snapshot, 'normal_g', '.2f')),
            ('LAND CAPTURE', 'SAMPLES', phase, str(count)),
            ('N1', 'N2', *engine_states),
        )
    if page >= 2 and snapshot.provider == 'OFFLINE FIXTURE':
        frame.center(11, 'OFFLINE FIXTURE', size=1)
    for index, (left, right, value, other) in enumerate(lines, 1):
        frame.pair(index * 2 - 1, left, right, size=1)
        frame.pair(index * 2, value, other)
