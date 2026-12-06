"""Private local configuration; credentials never distributed or logged."""
import os
import json
from pathlib import Path
ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'OpenCMU'

def resolve_credential(explicit, root):
    if explicit is not None:
        return explicit.strip()
    code = os.environ.get('OPENCMU_HOPPIE_CODE','').strip()
    if code:
        return code
    try:
        value = json.loads((Path(root)/'credentials.json').read_text(encoding='utf-8-sig')).get('hoppie_code','')
        return value.strip() if isinstance(value,str) else ''
    except (OSError,ValueError,AttributeError):
        return ''


def read_settings(root):
    try:
        data = json.loads((Path(root) / 'config.json').read_text(encoding='utf-8-sig'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}
