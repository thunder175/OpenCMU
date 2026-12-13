"""Private local configuration; credentials never distributed or logged."""
import os
import json
import ssl
import tempfile
from pathlib import Path
ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'OpenCMU'


def initialize_settings(root):
    """Create the offline default once and return a safe status for either UI."""
    try:
        if settings_snapshot(root)[0] is not None:
            return ''
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        staged = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=root, delete=False) as stream:
                staged = Path(stream.name)
                stream.write('{"mode": "demo"}\n')
            # Publish complete contents without overwriting a concurrent writer.
            os.link(staged, root / 'config.json')
        except FileExistsError:
            pass
        finally:
            if staged is not None:
                staged.unlink(missing_ok=True)
        settings_snapshot(root)
    except ValueError as error:
        return str(error)
    except OSError:
        return 'CONFIG FILE ACCESS ERROR'
    return ''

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


def settings_snapshot(root):
    """Read a writable settings snapshot, preserving its original bytes for conflict checks."""
    if root is None:
        raise ValueError('SETTINGS UNAVAILABLE')
    try:
        raw = (Path(root) / 'config.json').read_bytes()
    except FileNotFoundError:
        return None, {}
    try:
        values = json.loads(raw.decode('utf-8-sig'))
        if isinstance(values, dict) and values.get('mode', 'demo') in ('demo', 'live'):
            return raw, values
    except ValueError:
        pass
    raise ValueError('CHECK CONFIG FILE')


def save_airline(root, previous, profile):
    save_settings_section(root, previous, 'airline', profile)


def save_settings_section(root, previous, name, values, *, remove=()):
    """Atomically save a single section, preserving unrelated configuration."""
    raw, settings = settings_snapshot(root)
    if raw != previous:
        raise ValueError('REOPEN CONFIG TO UPDATE')
    section = settings.get(name, {})
    if not isinstance(section, dict):
        raise ValueError(f'CHECK {name.upper()} CONFIG')
    settings[name] = {**{key: value for key, value in section.items() if key not in remove}, **values}
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=root, delete=False) as stream:
            temp = Path(stream.name)
            json.dump(settings, stream, ensure_ascii=True, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        if settings_snapshot(root)[0] != previous:
            raise ValueError('REOPEN CONFIG TO UPDATE')
        os.replace(temp, root / 'config.json')
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def save_hoppie_code(root, value):
    """Update the private credential file without exposing its value to CDU state."""
    value = value.strip()
    if not value or len(value) > 256 or not value.isascii() or not value.isprintable():
        raise ValueError('Invalid Hoppie logon code')
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / 'credentials.json'
    try:
        original = path.read_bytes()
    except FileNotFoundError:
        original = None
    data = json.loads(original.decode('utf-8-sig')) if original is not None else {}
    if not isinstance(data, dict):
        raise ValueError('Check private credentials file')
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=root, delete=False) as stream:
            temp = Path(stream.name)
            json.dump({**data, 'hoppie_code': value}, stream)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            latest = path.read_bytes()
        except FileNotFoundError:
            latest = None
        if latest != original:
            raise ValueError('Credential file changed')
        os.replace(temp, path)
    finally:
        if temp:
            temp.unlink(missing_ok=True)
