"""Local SimBrief account editing through the shared settings backend."""
from ..core.configuration import save_settings_section, settings_snapshot
from ..services.simbrief import account_params, valid_pilot_id

SIMBRIEF_CONFIG = 'CONFIG SIMBRIEF'


class SimBriefConfig:
    def __init__(self, root, settings):
        self.root = root
        self.configured = bool(account_params(settings))
        self.error = ''
        self.original = None
        self.staged = None

    def begin(self):
        self.original = self.staged = None
        self.error = ''
        try:
            self.snapshot, settings = settings_snapshot(self.root)
            data = settings.get('simbrief', {})
            if not isinstance(data, dict):
                raise ValueError('CHECK SIMBRIEF CONFIG')
        except (OSError, ValueError) as error:
            self.error = str(error) if isinstance(error, ValueError) else 'CONFIG FILE ACCESS ERROR'
            return
        params = account_params(data)
        self.configured = bool(params)
        self.original = (params.get('username', ''), params.get('userid', ''))
        self.staged = self.original

    def key(self, c, code):
        if self.staged is None:
            return False
        if code in (1, 2) and c.confirm != (SIMBRIEF_CONFIG, self.staged):
            index = code - 1
            current = self.staged[index]
            value = c.transfer(current, valid_pilot_id if index else None, limit=12 if index else 24)
            if value != current:
                self.staged = (value, '') if index == 0 else ('', value)
        elif code == 11 and self.staged != self.original and not c.scratch:
            scope = (SIMBRIEF_CONFIG, self.staged)
            if c.confirm != scope:
                c.confirm = scope
                return False
            user, pilot = self.staged
            values = {'pilot_id': pilot} if pilot else {'username': user} if user else {}
            try:
                save_settings_section(self.root, self.snapshot, 'simbrief', values,
                                      remove=('username', 'pilot_id'))
            except (OSError, ValueError) as error:
                c.confirm = None
                c.notice = str(error) if isinstance(error, ValueError) else 'CONFIG NOT SAVED'
                return False
            self.configured = bool(values)
            c.back()
            c.notice = 'SIMBRIEF ACCOUNT SAVED'
            return True
        return False

    def render(self, c, frame):
        if self.staged is None:
            frame.center(6, self.error)
            return
        reviewing = c.confirm == (SIMBRIEF_CONFIG, self.staged)
        frame.put(1, 'USERNAME', size=1)
        frame.put(2, self.staged[0][:24] or '[ ]')
        frame.put(3, 'PILOT ID', size=1)
        frame.put(4, self.staged[1] or '[ ]')
        if reviewing:
            frame.center(7, 'REVIEW SIMBRIEF ACCOUNT', size=1)
            frame.pair(10, '', 'CONFIRM SAVE>')
        elif self.staged != self.original:
            frame.center(7, 'UNSAVED CHANGES', size=1)
            if not c.scratch:
                frame.pair(10, '', 'VERIFY>')
        else:
            frame.center(7, 'ACCOUNT CONFIGURED' if self.configured else 'NO ACCOUNT CONFIGURED', size=1)
            frame.center(9, 'USE 1L OR 2L TO ENTER', size=1)
