"""Provider capability evidence is independent of operator authorization."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Registration:
    name: str
    key: str
    real_world: bool
    access_verified: bool
    default_enabled: bool = False


REGISTRATIONS = (
    Registration('VATSIM', 'vatsim', False, True, True),
    Registration('ATIS.INFO', 'atis_info', True, False),
    Registration('ATIS.GURU', 'atis_guru', True, False),
)


def provider_choices(values):
    configured = values.get('providers', {}) if isinstance(values, dict) else {}
    if not isinstance(configured, dict):
        configured = {}
    return {item.key: configured.get(item.key, item.default_enabled) is True for item in REGISTRATIONS}
