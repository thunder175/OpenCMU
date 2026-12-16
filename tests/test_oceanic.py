import unittest

from opencmu.services.adsc import PeriodicLab
from opencmu.services.position import Position, Source, compose, normalize
from opencmu.services.telemetry.fixtures import FixtureTelemetry
from opencmu.services.telemetry.model import Quality, State


class Oceanic(unittest.TestCase):
    def setUp(self):
        self.now = 100
        self.provider = FixtureTelemetry(clock=lambda: self.now)
        self.provider.choose('Cruise')
        self.lab = PeriodicLab(clock=lambda: self.now)
        self.owner = ('DEMO', 1)
        self.manual = dict(last='ABCDE', ata='2359', to='FIX2', eta='0000', next='FIX3')

    def pos(self):
        return Position(self.provider.snapshot(), self.now)

    def test_provenance_and_profiles(self):
        pos = self.pos()
        for field in ('latitude_deg', 'longitude_deg', 'utc_seconds', 'pressure_altitude_ft',
                      'altitude_msl_ft', 'vertical_speed_fpm', 'mach', 'indicated_airspeed_kt'):
            self.assertEqual(pos.read(field).source, Source.OBSERVED)
        for field in ('track', 'heading', 'assigned_altitude', 'selected_altitude', 'last', 'to', 'next', 'eta'):
            self.assertEqual(pos.read(field).source, Source.UNAVAILABLE)
        self.assertNotIn('alt', pos.defaults(False))
        self.assertEqual(pos.defaults(True)['alt'].value, 'FL350')
        self.assertEqual(pos.defaults(True)['speed'].source, Source.DERIVED)
        self.assertFalse(compose(pos, self.owner, False, self.manual).complete)
        report = compose(pos, self.owner, True, dict(self.manual, alt='320'))
        self.assertIn('CURRENT ALT FL320 MAN', report.summary())
        self.assertIn('ETA 0000Z MAN', report.summary())
        self.assertTrue(dict(report.entries)['eta'].predicted)
        self.assertFalse(dict(report.entries)['ata'].predicted)
        self.assertTrue(report.valid(pos, self.owner))
        self.assertFalse(report.valid(pos, ('DEMO', 2)))
        self.now += 4
        self.assertFalse(report.valid(Position(pos.snapshot, self.now), self.owner))
        self.assertTrue(report.valid(self.pos(), self.owner))
        self.now += 86
        self.assertFalse(report.valid(self.pos(), self.owner))

    def test_missing_and_invalid(self):
        for scenario in ('Paused', 'Replay', 'Stale', 'Disconnected'):
            self.provider.choose(scenario)
            self.assertEqual(self.pos().defaults(True), {})
            self.assertIsNone(self.lab.sample(self.pos()))
        self.provider.choose('Invalid values')
        self.assertEqual(self.pos().read('latitude_deg').quality, Quality.INVALID)
        self.provider.choose('Partial availability')
        self.assertNotIn('alt', self.pos().defaults(True))
        for name, value in (('ata', '2400'), ('eta', '1960'), ('dest', '12'), ('to', 'A B'),
                            ('speed', '000'), ('wind', '361/1'), ('temp', '-121'), ('alt', '999')):
            self.assertIsNone(normalize(name, value))
        for key, text in (('alt', '350'), ('wind', '360/0'), ('ata', '0000'), ('speed', '.80')):
            normalized = normalize(key, text)
            self.assertIsNotNone(normalized)
            self.assertEqual(normalize(key, normalized), normalized)

    def start(self):
        self.assertTrue(self.lab.offer(self.owner, 10))
        self.assertFalse(self.lab.offer(self.owner))
        self.assertFalse(self.lab.accept(self.owner, 0, self.pos()))
        self.assertTrue(self.lab.accept(self.owner, 1, self.pos()))

    def test_periodic(self):
        for interval in (-1, 0, True, 4, 3601):
            self.assertFalse(self.lab.offer(self.owner, interval))
        self.start()
        for t, count in ((109, 0), (110, 1), (110, 1), (200, 2)):
            self.now = t
            self.lab.tick(self.owner, self.provider.snapshot())
            self.assertEqual(self.lab.count, count)
        self.assertEqual(self.lab.last.pressure_altitude_ft, 35035)
        self.assertFalse(self.lab.cancel(self.owner, 2))
        self.assertTrue(self.lab.cancel(self.owner, 1))
        self.now += 100
        self.assertFalse(self.lab.tick(self.owner, self.provider.snapshot()))
        self.assertIsNone(self.lab.last)
        self.assertTrue(self.lab.offer(self.owner))
        self.assertFalse(self.lab.accept(self.owner, 1, self.pos()))
        self.assertEqual(PeriodicLab().state, 'OFF')

    def test_interruption(self):
        self.start()
        old = self.provider.snapshot()
        self.now += 10
        self.assertEqual(Position(old, self.now).state, State.STALE)
        self.lab.tick(self.owner, old)
        self.assertEqual(self.lab.state, 'SUSPENDED')
        self.assertFalse(self.lab.tick(self.owner, self.provider.snapshot()))
        self.assertTrue(self.lab.accept(self.owner, 1, self.pos()))
        self.provider.choose('Paused')
        self.lab.tick(self.owner, self.provider.snapshot())
        self.assertEqual(self.lab.state, 'SUSPENDED')
        self.assertFalse(self.lab.accept(self.owner, 1, self.pos()))
        self.lab.tick(('DEMO', 2), self.provider.snapshot())
        self.assertEqual(self.lab.state, 'OFF')

    def test_position_waypoints_and_live_fix_are_distinct(self):
        from opencmu.services.position import Waypoint, WaypointKind
        from opencmu.services.structured_atc import Field, live_request_body
        self.assertEqual(Waypoint.parse('artip').kind, WaypointKind.NAMED)
        for raw, canonical in (('46n120w', '46N120W'), ('N4730W11000', '4730N110W'),
                               ('0000S00000E', '00S000E'), ('90N180E', '90N180E'),
                               ('S9000W18000', '90S180W'), ('8959.9S17959.9W', '8959.9S17959.9W'),
                               ('5120.0N00530E', '5120N00530E')):
            with self.subTest(raw=raw):
                point = Waypoint.parse(raw)
                self.assertEqual(point.kind, WaypointKind.GEOGRAPHIC)
                self.assertEqual(point.text, canonical)
                self.assertEqual(Waypoint.parse(canonical), point)
                self.assertIsNone(Field.FIX.normalize(raw))
                self.assertIsNone(live_request_body('ROUTE', raw))
                for name in ('last', 'to', 'next'):
                    self.assertEqual(normalize(name, raw), canonical)
        for invalid in ('', '91N180E', '90N181E', '9000.1N180W', '00S18000.1E',
                        '4760N110W', '52N12060W', 'N50', '5020N', '52N20', 'N52W2',
                        'N47W', '47N110', 'N47110W', '47N/110W', '47N110N', '47N110W!',
                        '47.5N110W', '47N110W\n', '４７N110W', '47N11000.01W'):
            self.assertIsNone(Waypoint.parse(invalid), invalid)
        self.assertEqual(live_request_body('ROUTE', 'artip'), 'REQUEST DIRECT TO ARTIP')
        self.assertEqual(Field.FIX.normalize('5020N'), '5020N')
