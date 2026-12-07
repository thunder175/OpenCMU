"""Data-only airline profile interchange."""
import json

from .airline import PROFILE_FIELDS, PROFILE_REGISTRY, profile_values, validate_profile

SCHEMA = 'opencmu-airline-profile'
SCHEMA_VERSION = 1


def decode_profile(document):
    if (not isinstance(document, dict) or set(document) != {'schema', 'version', 'airline'}
            or document['schema'] != SCHEMA or type(document['version']) is not int
            or document['version'] != SCHEMA_VERSION):
        raise ValueError('Unsupported airline profile schema')
    airline = document['airline']
    if (not isinstance(airline, dict) or set(airline) - {'preset', *PROFILE_FIELDS}
            or airline.get('preset', 'custom') not in tuple(PROFILE_REGISTRY)):
        raise ValueError('Unknown airline profile fields or preset')
    values = profile_values(airline)
    validate_profile(values)
    return values


def encode_profile(airline):
    """Copy only airline schema keys from private config, then validate."""
    document = {'schema': SCHEMA, 'version': SCHEMA_VERSION,
                'airline': {key: value for key, value in airline.items()
                            if key in ('preset', *PROFILE_FIELDS)}}
    return json.dumps({**document, 'airline': decode_profile(document)}, indent=2, ensure_ascii=True) + '\n'
