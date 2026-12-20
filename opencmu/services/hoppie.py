"""OpenCMU simulation-only datalink. No third-party source code incorporated."""
import asyncio
import json
import random
import re
import ssl
import time
import urllib.error
import urllib.request
import urllib.parse
from pathlib import Path
from datetime import datetime, timezone

from .. import __version__
from ..core.configuration import ROOT, initialize_settings, resolve_credential, settings_snapshot, trusted_https_context
from .dispatcher import ACARS_KINDS, MessageDispatcher
from .comms_journal import CommsJournal
from .telex import CALL, RecentRecipients

ALLOWED_REQUESTS = frozenset({'ping', 'poll', 'inforeq', 'telex'})

URL = 'https://www.hoppie.nl/acars/system/connect.html'
POLL_DELAYS = ((45, 75), (90, 150), (180, 300), (360, 600))
AUTH_REJECTION = re.compile(
    r'\b(?:invalid logon(?: code)?|illegal logon code|unknown logon code|logon code (?:is )?(?:invalid|unknown)|'
    r'authentication failed|not authorized)\b', re.I)
STOP_REASONS = frozenset(('CALLSIGN IN USE', 'HOPPIE AUTH FAILED', 'WEATHER AUTH FAILED', 'SET HOPPIE CODE'))

class ProtocolError(Exception):
    pass

class TransmissionCancelled(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ProtocolError('REDIRECT BLOCKED')


def groups(text, *, separated=False):
    """Read balanced outer braces without dropping multiline or nested bodies."""
    result = []
    while text.strip():
        text = text.lstrip()
        if not text.startswith('{'):
            raise ProtocolError('UNEXPECTED RESPONSE')
        depth = 0
        for i,c in enumerate(text):
            if c == '{': depth += 1
            if c == '}': depth -= 1
            if depth == 0:
                result.append(text[1:i])
                text = text[i+1:]
                if separated and text.lstrip().startswith((',', ';', '|')):
                    text = text.lstrip()[1:].lstrip()
                    if not text.startswith('{'):
                        raise ProtocolError('UNEXPECTED RESPONSE')
                break
        else:
            raise ProtocolError('INCOMPLETE RESPONSE')
    return result


def parse_response(raw, kind, *, packet='', weather_secret=''):
    raw = raw.strip()
    success = re.match(r'^ok(?:\s|$|\{)', raw, re.I)
    if not success and 'callsign already in use' in raw.lower():
        raise ProtocolError('CALLSIGN IN USE')
    if kind == 'inforeq':
        from .weather.wire import WEATHER_PACKET, decode_reply
        weather = WEATHER_PACKET.fullmatch(packet)
        if weather:
            return decode_reply(raw, weather[1].lower(), weather[2].upper(), groups, ProtocolError,
                                secret=weather_secret)
    if not success:
        if AUTH_REJECTION.search(raw):
            raise ProtocolError('WEATHER AUTH FAILED' if kind == 'inforeq' else 'HOPPIE AUTH FAILED')
        if kind == 'progress' and not re.match(r'^error(?:\s|$|\{)', raw, re.I):
            raise ProtocolError('UNEXPECTED RESPONSE')
        raise ProtocolError('SERVER REJECTED')
    body = raw[2:].strip()
    if kind == 'poll':
        out = []
        for entry in groups(body):
            match = re.fullmatch(r'\s*([^\s{}]+)\s+([^\s{}]+)\s+\{(.*)\}\s*',entry,re.S)
            if not match:
                raise ProtocolError('UNEXPECTED POLL FORMAT')
            out.append(match.groups())
        return out
    if kind == 'inforeq':
        if not body: raise ProtocolError('EMPTY INFO RESPONSE')
        return [('SERVER','INFO',body[1:-1] if body.startswith('{') and body.endswith('}') else body)]
    return []


def http_exchange(code, callsign, kind, recipient='SERVER', packet=''):
    from .weather.wire import WEATHER_PACKET

    weather = kind == 'inforeq' and WEATHER_PACKET.fullmatch(packet)
    data = urllib.parse.urlencode({'logon':code,'from':callsign,'to':recipient,'type':kind,'packet':packet}).encode('ascii')
    req = urllib.request.Request(URL,data=data,headers={'User-Agent':f'OpenCMU/{__version__} Flight Simulation','Content-Type':'application/x-www-form-urlencoded'})
    context = trusted_https_context(ROOT)
    opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPSHandler(context=context))
    with opener.open(req,timeout=15) as res:
        body = res.read(262145)
        if len(body)>262144: raise ProtocolError('RESPONSE TOO LARGE')
        charset = res.headers.get_content_charset() if weather else None
    if weather:
        encoding = {'ascii':'ascii', 'iso-8859-1':'iso-8859-1', 'windows-1252':'cp1252'}.get(charset, 'utf-8-sig')
        try:
            raw = body.decode(encoding)
        except UnicodeDecodeError:
            error = 'MALFORMED ATIS ENCODING' if weather[1].lower() == 'vatatis' else 'MALFORMED WX ENCODING'
            raise ProtocolError(error) from None
        return parse_response(raw, kind, packet=packet, weather_secret=code)
    return parse_response(body.decode('utf-8',errors='replace'),kind)


def restore_weather_record(record):
    if record['direction'] != 'RX' or record['peer'] != 'SERVER' or record['kind'] != 'INFO':
        return record
    from .weather.models import bulletin_product
    from .weather.wire import INFO_WRAPPER, decode_reply

    if INFO_WRAPPER.match(record['body'].lstrip()):
        try:
            rows = decode_reply('ok ' + record['body'], 'metar', '', groups, ProtocolError)
        except ProtocolError:
            return record
        if len(rows) == 1 and (product := bulletin_product(rows[0][2])):
            record['body'] = rows[0][2]
            record.setdefault('weather', {'product': product})
    return record


class Link:
    def __init__(self, wake, root=ROOT, exchange=http_exchange, credential=None, *, journal_root=None,
                 initialize_config=False, recipient_root=None, atc_only=False):
        self.root=Path(root); self.exchange=exchange; self.wake=wake
        self._credential=credential
        self.credential_root = recipient_root or self.root
        self.journal = CommsJournal(journal_root, wake=wake) if journal_root is not None else None
        if self.journal and isinstance(credential, str):
            self.journal.set_credential(credential)
        self.mode='demo'; self.status='STANDBY'; self.active=''; self.error=''; self.busy=False
        self.history=[]; self.actions=asyncio.Queue(); self.next_poll=None; self.last_request=0
        self.poll_failures = 0
        self._action_number = 0
        self.cpdlc_handler=None
        self.loadsheet = None
        self.progress = None
        self.weather = None
        self.connection_epoch = object()
        self.company_enabled = True
        self.connect_enabled = True
        self.poll_enabled = True
        self.weather_pending = False
        self.config = {}
        if atc_only:
            self.config_error = ''
            return  # The independent ATC lane has no ACARS inbox or credentials.
        self.config_error = initialize_settings(self.root) if initialize_config else ''
        if not self.config_error:
            try:
                _, self.config = settings_snapshot(self.root)
                self.mode = self.config.get('mode', 'demo')
            except ValueError as error:
                self.config_error = str(error)
            except OSError:
                self.config_error = 'CONFIG FILE ACCESS ERROR'
        try:
            old=json.loads((self.root/'history.json').read_text(encoding='utf-8'))
            if isinstance(old,list):
                self.history=[restore_weather_record(m) for m in old[-200:] if isinstance(m,dict) and all(isinstance(m.get(k),str) for k in ('owner','direction','peer','kind','body','utc','mode'))]
        except (OSError,ValueError): pass
        self.dispatcher = MessageDispatcher(self.root, lambda *args: self.record(*args, save=False))
        self.recent_recipients = RecentRecipients(recipient_root)

    def visible(self, callsign):
        return [m for m in self.history if m['owner']==callsign and m['mode']==self.mode]

    def journal_event(self, subsystem, event, **fields):
        if self.journal:
            self.journal.emit(subsystem, event, **fields)

    def record(self,direction,peer,kind,body,*,save=True,weather=None,subsystem='acars',owner=None):
        received_at = datetime.now(timezone.utc)
        owner = self.active if owner is None else owner
        record = dict(owner=owner, direction=direction, peer=peer, kind=kind.upper(),
                      body=str(body), utc=received_at.strftime('%H%MZ'),
                      mode=self.mode, unread=direction=='RX', reviewed=False)
        if weather is not None:
            record['weather'] = weather
        is_loadsheet = bool(self.loadsheet and self.loadsheet.matches(record))
        if record['direction'] == 'RX' and record['kind'] == 'TELEX':
            record['loadsheet'] = is_loadsheet
        if is_loadsheet:
            subsystem = 'aoc'
            self.loadsheet.observe(record, received_at=received_at)
        else:
            record['body'] = record['body'][:16000]
        self.history.append(record)
        self.history=self.history[-200:]
        self.journal_event(subsystem, 'message', direction=direction, flight=owner,
                           facility=peer, component=record['kind'], body=record['body'])
        if save: self.save()

    def save(self):
        try:
            self.root.mkdir(parents=True,exist_ok=True)
            tmp=self.root/'history.tmp'; tmp.write_text(json.dumps(self.history,ensure_ascii=True,indent=2),encoding='utf-8'); tmp.replace(self.root/'history.json')
        except OSError: self.error='HISTORY NOT SAVED'

    @property
    def transmission_context(self):
        if not self.busy and self.active:
            return self.connection_epoch, self.active, self._action_number
        return None

    def submit(self, action, *args):
        if action == 'connect' and not self.connect_enabled:
            return 'HOPPIE DISABLED'
        if action in ('telex', 'loadsheet', 'progress') and not self.company_enabled:
            return 'AOC DISABLED'
        if self.busy: return 'LINK BUSY'
        if action=='disconnect':
            if self.cpdlc_handler and self.cpdlc_handler.locked: return 'END ATC SESSION FIRST'
            self.clear_connection()
            self.error=''; self.wake(); return ''
        if action!='connect' and not self.active: return 'CONNECT FIRST'
        if action=='connect' and self.active: return 'DISCONNECT FIRST'
        if action in ('weather', 'atis'):
            context = self.connection_epoch, self.active, self.mode
            if action == 'atis':
                if self.weather is None:
                    return 'ATIS UNAVAILABLE'
                query, *selection = args
                station = selection[0] if selection else None
                if station is not None and (
                    self.weather.request_context != context or self.weather.last_request != query
                    or station not in self.weather.outcome.stations
                ):
                    return 'STATION LIST CHANGED'
                self.weather.begin(query, context)
                args = query, station
            args = (*args, context)
            self.weather_pending = True
        self._action_number += 1
        self.busy=True; self.error=''; self.actions.put_nowait((action,args)); self.wake(); return ''

    def request_is_current(self, context):
        return context == (self.connection_epoch, self.active, self.mode)

    def clear_connection(self):
        if self.active:
            self.journal_event('acars', 'disconnected', flight=self.active)
        self.connection_epoch = object()
        if self.weather:
            self.weather.reset()
        self.active = ''
        self.next_poll = None
        self.poll_failures = 0
        self.status = 'STANDBY'
        if self.cpdlc_handler:
            self.cpdlc_handler.connection_reset()
        if self.loadsheet:
            self.loadsheet.invalidate_scope()

    def submit_cpdlc(self,peer,packet,done,guard=None):
        if self.mode!='live' or not self.cpdlc_handler or peer!=self.cpdlc_handler.peer:
            return 'CPDLC NOT AVAILABLE'
        return self.submit('cpdlc',peer,packet,done,guard)

    def submit_telex(self, peer, body, category, accepted):
        return self.submit('telex', peer, body, category, accepted)

    async def request(self,kind,peer='SERVER',packet='', *, guard=None):
        cpdlc = kind == 'cpdlc' and self.mode == 'live' and self.cpdlc_handler and peer == self.cpdlc_handler.peer
        progress = (kind == 'progress' and self.mode == 'live' and self.progress and self.progress.authorized
                    and peer == self.progress.policy.recipient and guard is not None)
        if kind not in ALLOWED_REQUESTS and not cpdlc and not progress:
            raise ProtocolError('REQUEST NOT SUPPORTED')
        if self.mode=='demo':
            await asyncio.sleep(.12)
            if kind=='inforeq': return [('DEMO','INFO','SIMULATION SAMPLE ONLY - '+packet.upper()+' - NO LIVE WEATHER')]
            return []
        if guard is not None and not guard():
            raise TransmissionCancelled
        code=resolve_credential(self._credential, self.credential_root)
        if not code:
            raise self.connection_rejection(kind, ProtocolError('SET HOPPIE CODE'))
        if self.journal:
            self.journal.set_credential(code)
        # Serialize requests and keep deliberate actions separated.
        await asyncio.sleep(max(0,3-(time.monotonic()-self.last_request)))
        if guard is not None and not guard():
            raise TransmissionCancelled
        self.last_request=time.monotonic()
        try:
            return await asyncio.to_thread(self.exchange,code,self.active,kind,peer,packet)
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise self.connection_rejection(kind, ProtocolError('HOPPIE AUTH FAILED')) from None
            raise
        except ProtocolError as error:
            self.connection_rejection(kind, error)
            raise

    def connection_rejection(self, kind, error):
        # The weather provider converts transport errors into outcomes before the worker sees them.
        if kind == 'inforeq' and str(error) in STOP_REASONS:
            self.journal_event('transport', 'failure', throttle=True, component=kind,
                               flight=self.active, error=str(error))
            self.clear_connection()
            self.error = str(error)
        return error

    async def execute(self,action,args):
        if action=='connect':
            callsign=args[0]
            if not CALL.fullmatch(callsign): raise ProtocolError('INVALID CALLSIGN')
            if self.config_error: raise ProtocolError(self.config_error)
            if self.loadsheet:
                self.loadsheet.reset()
            self.connection_epoch = object()
            if self.weather:
                self.weather.reset()
            self.active=callsign; self.status='CONNECTING'; self.wake()
            await self.request('ping')
            self.status='DEMO ONLINE' if self.mode=='demo' else 'LINK READY'
            self.journal_event('acars', 'connected', flight=self.active, outcome=self.status)
            if self.mode=='demo': self.record('RX','DEMO','TELEX','OPENCMU OFFLINE TEST MESSAGE. NO NETWORK TRAFFIC.')
            elif self.poll_enabled: self.schedule_poll()
        elif action == 'weather':
            kind, airport, context = args
            if kind not in ('metar', 'taf') or not isinstance(airport, str) or not re.fullmatch('[A-Z]{4}', airport):
                raise ProtocolError('INVALID AIRPORT')
            if self.request_is_current(context):
                records = await self.request('inforeq', 'SERVER', f'{kind} {airport}',
                                             guard=lambda: self.request_is_current(context))
                if self.request_is_current(context):
                    product = kind.upper()
                    if self.weather and hasattr(records, 'weather_shape'):
                        self.weather.log('wire-response', provider='HOPPIE', airport=airport, product=product,
                                         shape=records.weather_shape)
                    for peer, msg_kind, body in records:
                        self.record('RX', peer, msg_kind, body, save=False,
                                    weather={'product': product, 'airport': airport})
                    if records:
                        self.save()
        elif action == 'atis':
            query, station, context = args
            if not self.request_is_current(context):
                return
            weather = self.weather
            outcome = await weather.lookup(query, guard=lambda: self.request_is_current(context),
                                           station=station)
            if self.request_is_current(context):
                weather.outcome = outcome
                for report in outcome.reports:
                    meta = report.metadata()
                    meta['attempts'] = dict(outcome.attempts)
                    if outcome.selector_attempts:
                        meta['selector_attempts'] = dict(outcome.selector_attempts)
                    self.record('RX', report.provider, 'INFO', report.text, save=False, weather=meta)
                if outcome.reports:
                    self.save()
        elif action=='loadsheet':
            service = self.loadsheet
            if service is None or service.status != 'SENDING' or service.identity != (self.active, self.mode):
                raise ProtocolError('LOADSHEET NOT CONFIGURED')
            profile = service.profile
            epoch = service.epoch
            await self.request('telex', profile.load_control, profile.loadsheet_request)
            self.record('TX', profile.load_control, 'TELEX', profile.loadsheet_request, subsystem='aoc')
            if service.epoch is epoch:
                service.status = 'REQUESTED'
        elif action=='telex':
            peer, body, *options = args
            category = options[0] if options else 'acars'
            if not CALL.fullmatch(peer) or not body.strip(): raise ProtocolError('CHECK TO / MESSAGE')
            await self.request('telex',peer,body)
            if self.mode == 'live':
                self.recent_recipients.accepted(peer)
            if len(options) == 2:
                options[1]()
            self.record('TX',peer,'TELEX',body,subsystem=category)
            if self.mode=='demo': self.record('RX','DEMO','TELEX','LOCAL ECHO: '+body)
        elif action == 'progress' and self.progress:
            await self.progress.send(*args)
        elif action=='cpdlc':
            peer,packet,done,guard=args
            try:
                await self.request('cpdlc',peer,packet,guard=guard)
            except TransmissionCancelled:
                done(None)
            else:
                done(True)
        elif action=='poll':
            records = await self.request('poll')
            if self.poll_failures:
                self.journal_event('transport', 'recovered', flight=self.active)
            self.poll_failures = 0
            self.status='CONNECTED'; self.error=''
            self.receive(records)

    def receive(self, records):
        if self.mode=='live' and self.cpdlc_handler:
            records=[(peer,kind,body) for peer,kind,body in records if not
                     (kind.upper()=='CPDLC' and self.cpdlc_handler.receive(self.active,peer,body))]
            self.cpdlc_handler.advance()
        if not self.company_enabled:
            records = [(peer, kind, body) for peer, kind, body in records if kind.upper() not in ACARS_KINDS]
        counts = self.dispatcher.dispatch(records, owner=self.active, mode=self.mode)
        if counts[0]: self.save()
        if self.dispatcher.storage_error:
            self.error = 'INBOX NOT SAVED'
        return counts

    def schedule_poll(self):
        step = max(0, self.poll_failures - 1)
        self.next_poll = time.monotonic() + random.uniform(*POLL_DELAYS[step])

    def set_poll_enabled(self, enabled):
        if self.poll_enabled == enabled:
            return
        self.poll_enabled = enabled
        if not enabled:
            self.next_poll = None
        elif self.active and self.status in ('LINK READY', 'CONNECTED', 'LINK DEGRADED'):
            self.schedule_poll()
            self.actions.put_nowait(('poll_schedule_changed', ()))

    async def run(self):
        if self.journal:
            self.journal.start(self.mode)
        try:
            await self._run_worker()
        finally:
            flush = getattr(self.cpdlc_handler, 'flush_history', None)
            try:
                if flush:
                    await flush()
            finally:
                if self.journal:
                    await self.journal.close()

    async def _run_worker(self):
        while True:
            handler = self.cpdlc_handler
            if handler:
                handler.advance()
            if self.progress and self.actions.empty():
                self.progress.offer()
            atc_deadline = handler.worker_deadline if handler else None
            deadlines = [value for value in (self.next_poll, atc_deadline) if value is not None]
            timeout = max(0, min(deadlines) - time.monotonic()) if deadlines else None
            try:
                if not self.actions.empty():
                    action, args = self.actions.get_nowait()
                elif timeout is None:
                    action, args = await self.actions.get()
                else:
                    action, args = await asyncio.wait_for(self.actions.get(), timeout)
            except asyncio.TimeoutError:
                if atc_deadline is not None and time.monotonic() >= atc_deadline:
                    continue  # Handle ATC expiry without making another network poll.
                if not self.active or not self.poll_enabled:
                    self.next_poll = None
                    continue
                action, args = 'poll', ()
                self._action_number += 1
                self.busy = True
                self.wake()
            if action == 'poll_schedule_changed':
                continue  # Recompute the deadline without changing queued-action state.
            try:
                await self.execute(action,args)
            except Exception as exc:
                self.error=str(exc) if isinstance(exc,ProtocolError) else ('TLS VERIFY ERROR' if isinstance(getattr(exc,'reason',exc),ssl.SSLCertVerificationError) else 'NETWORK ERROR')
                self.journal_event('transport', 'failure', throttle=True, component=action,
                                   flight=self.active, error=self.error)
                if action=='telex':
                    subsystem = 'aoc' if len(args) > 2 and args[2] == 'aoc' else 'acars'
                    self.journal_event(subsystem, 'delivery_uncertain', direction='TX',
                                       flight=self.active, facility=args[0], error=self.error)
                if action=='loadsheet' and self.loadsheet:
                    self.journal_event('aoc', 'delivery_uncertain', direction='TX',
                                       flight=self.active, facility=self.loadsheet.profile.load_control,
                                       error=self.error)
                if action=='cpdlc': args[2](False)
                if action=='loadsheet' and self.loadsheet: self.loadsheet.fail()
                if action == 'connect' or self.error in STOP_REASONS:
                    if self.active:
                        self.clear_connection()
                elif action in ('weather', 'atis'):
                    if not self.request_is_current(args[-1]):
                        self.error = ''
                    elif action == 'atis':
                        from .weather.manager import Outcome
                        self.weather.outcome = Outcome('PROVIDER ERROR')
                        self.error = ''
                elif action=='poll':
                    self.poll_failures = min(self.poll_failures + 1, len(POLL_DELAYS))
                    self.status='LINK DEGRADED'
                    if self.cpdlc_handler:
                        self.cpdlc_handler.connection_reset()
                elif action=='telex': self.error='SEND NOT CONFIRMED'
            finally:
                if action=='poll' and self.active and self.poll_enabled: self.schedule_poll()
                if action in ('weather', 'atis'): self.weather_pending = False
                self.busy=False; self.wake()
