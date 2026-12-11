"""Deterministic telemetry scenarios for the offline Development Lab."""
from time import monotonic

from .model import FIELDS, FRESH_SECONDS, State, TelemetryStore

FLIGHT_STATES = {
    'Cold and dark': (True, 1, 0, 0, 13, 0),
    'Predeparture': (True, 1, 0, 0, 13, 0),
    'Pushback and taxi': (True, 0, 5, 5, 13, 2),
    'Takeoff': (True, 0, 152, 154, 13, 2),
    'Climb': (False, 0, 331, 342, 18500, 2),
    'Cruise': (False, 0, 453, 468, 35000, 2),
    'Descent': (False, 0, 392, 395, 24000, 2),
    'Approach': (False, 0, 172, 170, 2800, 2),
    'Landing': (True, 0, 143, 144, 675, 2),
    'Taxi in': (True, 0, 15, 15, 675, 2),
    'Parked': (True, 1, 0, 0, 675, 0),
}
SCENARIOS = (*FLIGHT_STATES, 'Missing datarefs', 'Invalid values', 'Stale', 'Disconnected',
             'Aircraft reload', 'Aircraft type changed', 'Paused', 'Resumed', 'Replay',
             'Time acceleration', 'Time change', 'Repositioned', 'Partial availability')


class FixtureTelemetry:
    def __init__(self, wake=lambda: None, *, clock=monotonic):
        self.store = TelemetryStore('SYNTHETIC', 'OFFLINE FIXTURE', 'FIXTURE', clock=clock)
        self.wake = wake
        self.choose('Cold and dark')

    def choose(self, scenario):
        if scenario not in SCENARIOS:
            raise ValueError('Unknown telemetry fixture')
        self.scenario = scenario
        self.store.reset(State.CHANGED, new_context=True)
        if scenario == 'Disconnected':
            self.store.reset(State.DISCONNECTED, error='FIXTURE DISCONNECT')
            return self.wake()
        ground, brake, gs, tas, altitude, running = FLIGHT_STATES.get(scenario, FLIGHT_STATES['Cruise'])
        index = list(FLIGHT_STATES).index(scenario) if scenario in FLIGHT_STATES else 5
        self.values = dict(
            aircraft_id='Aircraft/Synthetic/B763.acf', icao_type='B763', latitude_deg=40.64 + index * .1,
            longitude_deg=-73.78 - index * .5, altitude_msl_ft=altitude, ground_speed_kt=gs,
            true_airspeed_kt=tas, mach=round(tas / 630, 2), parking_brake=brake,
            fuel_kg=24500 - index * 500, gross_weight_kg=137000 - index * 500, oat_c=15 - altitude / 550,
            wind_from_true_deg=250, wind_speed_kt=0 if ground else 32, utc_seconds=43200 + index * 600,
            vertical_speed_fpm=2100 if scenario == 'Climb' else -1600 if scenario == 'Descent' else 0,
            indicated_airspeed_kt=round(tas * (.62 if altitude > 10000 else 1)),
            pressure_altitude_ft=altitude + 35, simulation_rate=1, on_ground=ground, paused=False,
            replay=False, beacon_on=scenario not in ('Cold and dark', 'Parked'), engine_count=2, engine_running=tuple(i < running for i in range(2)),
            engine_fuel_flow_kgph=tuple(2300 if i < running else 0 for i in range(2)),
        )
        self.supported = set(FIELDS) - {'engine_n1_pct', 'engine_n2_pct', 'raw_vertical_speed_fpm',
                                         'normal_g', 'agl_ft'}
        if scenario == 'Missing datarefs':
            self.supported -= {'oat_c', 'wind_from_true_deg', 'wind_speed_kt'}
        elif scenario == 'Invalid values':
            self.values.update(latitude_deg=95, fuel_kg=float('nan'), engine_running=(True,))
        elif scenario == 'Aircraft type changed':
            self.values.update(aircraft_id='Aircraft/Synthetic/B752.acf', icao_type='B752')
        elif scenario == 'Paused':
            self.values.update(paused=True, simulation_rate=0)
        elif scenario == 'Replay':
            self.values.update(replay=True)
        elif scenario == 'Time acceleration':
            self.values.update(simulation_rate=4)
        elif scenario == 'Time change':
            self.values.update(utc_seconds=57600)
        elif scenario == 'Repositioned':
            self.values.update(latitude_deg=51.47, longitude_deg=-.46)
        elif scenario == 'Partial availability':
            self.values.pop('engine_fuel_flow_kgph')
            self.values.pop('pressure_altitude_ft')
        self._publish(self.store.clock())
        self.wake()

    def _publish(self, now):
        self.updated_at = now
        sampled_at = now - FRESH_SECONDS - 1 if self.scenario == 'Stale' else now
        self.store.publish(self.values, self.supported, sampled_at)

    def snapshot(self):
        if self.scenario not in ('Stale', 'Disconnected'):
            now = self.store.clock()
            if now - self.updated_at >= 1:
                self._publish(now)
        return self.store.snapshot()
