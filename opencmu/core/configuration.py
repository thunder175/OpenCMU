"""Private local configuration; credentials never distributed or logged."""
import os
import json
import ssl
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


def trusted_https_context(root=ROOT):
    """Use system trust plus the first available OpenCMU CA bundle."""
    context = ssl.create_default_context()
    package = Path(__file__).resolve().parents[1]
    bundles = [Path(root) / 'cacert.pem', package / 'resources' / 'cacert.pem',
               package.parent / 'cacert.pem']
    script_dir = os.environ.get('OPENCMU_MF_SCRIPT_DIR')
    if script_dir:
        bundles.append(Path(script_dir) / 'cacert.pem')
    for bundle in bundles:
        if bundle.is_file():
            context.load_verify_locations(cafile=str(bundle))
            break
    return context
