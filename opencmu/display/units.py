"""Cockpit units for normalized telemetry and flight records."""


def pounds(kg):
    return '----' if kg is None else f'{kg / .45359237:.0f}'
