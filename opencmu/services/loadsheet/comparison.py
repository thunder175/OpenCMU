"""Read-only comparison of equivalent loadsheet and OFP fields."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

FIELDS = {'PAYLOAD': 'payload', 'ZFW': 'zfw', 'TOW': 'tow', 'LAW': 'lw', 'TIF': 'trip_fuel'}
LB_TO_KG = Decimal('0.45359237')


@dataclass(frozen=True)
class Difference:
    field: str
    pac: Decimal
    pac_units: str
    ofp: Decimal
    ofp_units: str
    ofp_in_pac_units: Decimal

    @property
    def difference(self):
        return self.pac - self.ofp_in_pac_units


def associate(sheet, flight, ofp=None):
    for key in ('callsign', 'origin', 'destination'):
        value = flight.get('flight' if key == 'callsign' else key)
        if value and getattr(sheet, key) != value:
            return 'FLIGHT MISMATCH'
    if ofp:
        for key in ('aircraft', 'registration'):
            if ofp.get(key) and getattr(sheet, key) and ofp.get(key) != getattr(sheet, key):
                return 'FLIGHT MISMATCH'
    if not all(flight.get(key) for key in ('flight', 'origin', 'destination')):
        return 'SET FLIGHT AND AIRPORTS'
    return ''


def compare(sheet, ofp, flight):
    if not ofp:
        return 'NO CURRENT OFP', ()
    expected = (sheet.callsign, sheet.origin, sheet.destination)
    if (tuple(ofp.get(key) for key in ('flight', 'origin', 'destination')) != expected
            or associate(sheet, flight, ofp)):
        return 'OFP FLIGHT MISMATCH', ()
    units = {'LB':'LB', 'LBS':'LB', 'KG':'KG', 'KGS':'KG'}.get(ofp.get('units'))
    if not units or not sheet.units:
        return 'WEIGHT UNITS UNKNOWN', ()
    result = []
    for pac_key, ofp_key in FIELDS.items():
        if pac_key not in sheet.numbers:
            continue
        try:
            value = Decimal(ofp.get(ofp_key))
        except InvalidOperation:
            continue
        if not value.is_finite() or not 0 <= value <= 10_000_000:
            continue
        converted = value
        if units != sheet.units:
            converted = value * LB_TO_KG if units == 'LB' else value / LB_TO_KG
        result.append(Difference(pac_key, sheet.numbers[pac_key], sheet.units, value, units, converted))
    return ('' if result else 'NO COMPARABLE WEIGHTS'), tuple(result)
