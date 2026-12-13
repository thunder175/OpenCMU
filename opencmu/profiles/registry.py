"""Profile selection at terminal initialization."""
from dataclasses import dataclass
from types import MappingProxyType

from .base import Presentation
from .boeing import PEGASUS
from .boeing_747 import BOEING_747

PROFILES = MappingProxyType({profile.identifier: profile for profile in (PEGASUS, BOEING_747)})


@dataclass(frozen=True, slots=True)
class ProfileSelection:
    profile: Presentation
    issue: str = ''


def resolve_profile(settings):
    config = settings.get('cdu', {})
    if not isinstance(config, dict):
        return ProfileSelection(PEGASUS, 'CHECK CDU SETTINGS')
    identifier = config.get('profile', PEGASUS.identifier)
    if not isinstance(identifier, str) or identifier not in PROFILES:
        return ProfileSelection(PEGASUS, 'UNKNOWN CDU PROFILE')
    profile = PROFILES[identifier]
    for key, layout in (('atc_layout', profile.atc), ('aoc_layout', profile.aoc)):
        if key in config and config[key] != layout.identifier:
            return ProfileSelection(PEGASUS, 'INCOMPATIBLE CDU LAYOUT')
    return ProfileSelection(profile)
