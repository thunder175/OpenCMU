import unittest

from opencmu.services.oooi import DAY, Event, Lifecycle, Phase, utc_text


class FlightRecordTests(unittest.TestCase):
    def test_order_and_consecutive_legs(self):
        lifecycle = Lifecycle()
        self.assertEqual(lifecycle.phase, Phase.IDLE)
        lifecycle.start('SIM123', 'KSEA', 'KPDX')
        identifier = lifecycle.record.identifier
        with self.assertRaisesRegex(ValueError, 'FINISH'):
            lifecycle.start('SIM456', 'KPDX', 'KSEA')
        event = Event(100, 103, 'AUTO', 'NATIVE')
        with self.assertRaisesRegex(ValueError, 'ORDER'):
            lifecycle.capture('OFF', event)
        for name in ('OUT', 'OFF', 'ON', 'IN'):
            lifecycle.capture(name, event)
        self.assertEqual(lifecycle.phase, Phase.AT_GATE)
        lifecycle.finish()
        self.assertEqual(lifecycle.phase, Phase.COMPLETE)
        lifecycle.start('SIM456', 'KPDX', 'KSEA')
        self.assertEqual(lifecycle.phase, Phase.PREFLIGHT)
        self.assertNotEqual(lifecycle.record.identifier, identifier)

    def test_rollover_duration_and_correction_order(self):
        lifecycle = Lifecycle()
        lifecycle.start('SIM123', 'KSEA', 'KPDX')
        lifecycle.capture('OUT', Event(DAY - 10, DAY - 7, 'AUTO', 'NATIVE', 18000))
        lifecycle.capture('OFF', Event(DAY + 20, DAY + 23, 'AUTO', 'NATIVE', 17900))
        self.assertEqual(lifecycle.record.elapsed('OUT', 'OFF'), 30)
        self.assertEqual(lifecycle.record.fuel_used('OUT', 'OFF'), 100)
        self.assertEqual(utc_text(lifecycle.record.events['OFF'].at, precise=True), '000020Z')
        with self.assertRaisesRegex(ValueError, 'SEQUENCE'):
            lifecycle.capture('OUT', Event(DAY + 21, None, 'CORR', 'CDU'), correction=True)
