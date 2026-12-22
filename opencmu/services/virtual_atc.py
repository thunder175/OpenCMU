"""Local simulation test service. No networking or aircraft control."""
from dataclasses import asdict
from pathlib import Path
import json
import os
import re
import tempfile
from .atc_interface import Message, RequestCapabilities
from .atc_log import ATCLog
from .adsc import PeriodicLab
from .position import Position, compose
from .structured_atc import CATALOG, DraftElement, RequestDraft, RequestReply, normalize_request

REPORTS = {'DM32': 'CONFIRM PRESENT ALTITUDE', 'DM34': 'CONFIRM PRESENT SPEED'}

SCENARIOS = {
    'basic': ('SIMULATOR TEST MESSAGE. CONFIRM RECEIPT OF THIS LOCAL TEST. THIS MESSAGE IS NOT A CLEARANCE.', True),
    'info': ('LOCAL TEST INFORMATION. NO RESPONSE REQUIRED. NO EXTERNAL ATC CONNECTION.', False),
    'long': ('LOCAL TEST PAGE ONE. REVIEW EACH PAGE BEFORE RESPONDING. '
             'THIS EXERCISE CHECKS PAGINATION AND THE MESSAGE INDICATOR. '
             'LOCAL TEST PAGE TWO. CHECK THAT THE RESPONSE PROMPTS REMAIN HIDDEN UNTIL ALL PAGES HAVE BEEN VIEWED. '
             'END OF LOCAL TEST. THIS IS NOT A CLEARANCE.', True),
}

class VirtualATC(ATCLog):
    capabilities = RequestCapabilities(local_structured=True, expanded_requests=True,
                                       expectations=True, requested_reports=True, local_oceanic=True)

    def __init__(self, history_path=None, *, structured_requests=False):
        super().__init__()
        self.history_path = Path(history_path) if history_path else None
        self.storage_error = False; self._blocked = False
        self.structured_requests = structured_requests
        self._leg_id = None
        self._leg_ended = False
        self.periodic = PeriodicLab() if self.capabilities.local_oceanic else None
        self._position_review = None
        self._reports = {}
        self._queries = set()
        self._load()

    def _load(self):
        if self.history_path is None: return
        try:
            raw = json.loads(self.history_path.read_text(encoding='utf-8'))
            if raw['version'] != 1 or not isinstance(raw['messages'], list): raise ValueError('schema')
            items = [Message(**m) for m in raw['messages']]
            ids = set()
            for m in items:
                if (type(m.ident) is not int or m.ident < 1 or m.ident in ids or
                    type(m.session) is not int or m.session < 1 or m.direction not in ('RX','TX') or
                    not isinstance(m.body,str) or not isinstance(m.utc,str) or not isinstance(m.flight,str) or
                    not isinstance(m.date,str) or m.status not in ('OPEN','STANDBY','CLOSED','INFO','SENT','WILCO','UNABLE','PENDING','ACCEPTED','REJECTED') or
                    (m.request_ref is not None and (type(m.request_ref) is not int or m.request_ref < 1)) or
                    type(m.unread) is not bool or type(m.response_required) is not bool): raise ValueError('invalid message')
                ids.add(m.ident)
                if m.status in ('OPEN','STANDBY','PENDING'): m.status = 'CLOSED'
                m.unread = False
            self.archive = items
            self.next_id = max(ids,default=0)+1
            self.session_id = max((m.session for m in items),default=0)
        except FileNotFoundError: pass
        except (OSError, ValueError, TypeError, KeyError):
            self.storage_error = self._blocked = True  # preserve unreadable original

    def save(self):
        if self.history_path is None or self._blocked: return
        temp = None
        try:
            self.history_path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.history_path.parent,delete=False) as f:
                temp = Path(f.name)
                records = []
                for message in self.archive + self.messages:
                    record = asdict(message)
                    if message.request_ref is None:
                        del record['request_ref']
                    records.append(record)
                json.dump({'version':1,'messages':records},f,indent=2)
            os.replace(temp,self.history_path)
            self.storage_error = False
        except OSError: self.storage_error = True
        finally:
            if temp is not None:
                try: temp.unlink(missing_ok=True)
                except OSError: pass

    def connect(self, station, flight):
        if self.active or station != 'DEMO' or not re.fullmatch('[A-Z0-9]{1,8}',flight): return False
        self.archive.extend(self.messages); self.messages.clear(); self.session_id += 1
        self.station, self.flight, self.active = station, flight, True
        self.record('RX','LOCAL SIMULATOR SESSION ESTABLISHED. NO EXTERNAL ATC CONNECTION.',status='INFO',response_required=False)
        return True

    def disconnect(self):
        self.close_log()

    def inject(self, scenario='basic'):
        if not self.active or scenario not in SCENARIOS: return False
        body, required=SCENARIOS[scenario]
        self.record('RX',body,status='OPEN' if required else 'INFO',response_required=required)
        return True

    def request(self,text):
        if not self.active or not text.strip(): return False
        self.record('TX',text,status='SENT',unread=False,response_required=False,save=False)
        self.record('RX','LOCAL TEST REQUEST RECEIVED. NO EXTERNAL MESSAGE WAS SENT.',status='INFO',response_required=False)
        return True

    @property
    def request_ready(self):
        return (self.capabilities.local_structured and self.structured_requests
                and self.active and getattr(self, 'online', True)
                and not getattr(self, 'uncertain', False) and self.station == 'DEMO'
                and getattr(self, 'state', 'ACTIVE') == 'ACTIVE')

    def close_log(self, *, clear_unread=True):
        self._position_review = None
        if self.periodic:
            self.periodic.reset()
        self._reports.clear()
        self._queries.clear()
        super().close_log(clear_unread=clear_unread)

    @property
    def report_available(self):
        return self.request_ready and self.capabilities.requested_reports

    @property
    def reports(self):
        return [m for m in self.messages if m.session == self.session_id
                and m.ident in self._reports and m.status == 'OPEN']

    def sync_leg(self, record):
        # No record is a standalone exercise. An ended record is never one.
        identifier = record.identifier if record else None
        ended = bool(record and (record.complete or 'IN' in record.events))
        if (identifier, ended) == (self._leg_id, self._leg_ended):
            return False
        self._leg_id, self._leg_ended = identifier, ended
        self.cancel_position()
        self.periodic.reset()
        return True

    @property
    def oceanic_ready(self):
        return (not self._leg_ended and self.capabilities.local_oceanic
                and self.request_ready and self.periodic is not None)

    def oceanic_owner(self, position):
        if self.oceanic_ready:
            return self.session_id, self.flight, self.station, self._leg_id, position.context

    @property
    def oceanic_pending(self):
        return self.periodic is not None and (self.periodic.owner is not None or self._position_review is not None)

    def update_oceanic(self, snapshot, route=None):
        position = Position(snapshot, self.periodic.clock(), route)
        self.periodic.tick(self.oceanic_owner(position), snapshot)
        self.can_record_position(self._position_review, position)

    def review_position(self, position, current_altitude, manual):
        self._position_review = None
        owner = self.oceanic_owner(position)
        if owner:
            report = compose(position, owner, current_altitude, manual)
            if report.complete:
                self._position_review = report
                return report

    def cancel_position(self):
        self._position_review = None

    def can_record_position(self, report, position):
        if report is None or report is not self._position_review:
            return False
        if not report.valid(position, self.oceanic_owner(position)):
            # Recovery must never re-arm an interrupted or expired review.
            self.cancel_position()
            return False
        return True

    def submit_position(self, report, position):
        if not self.can_record_position(report, position):
            return False
        self.cancel_position()
        self.record('TX', report.summary(), status='INFO', unread=False, response_required=False)
        return True

    def inject_report(self, identifier):
        if not self.report_available or identifier not in REPORTS or identifier in self._reports.values():
            return False
        message = self.record('RX', REPORTS[identifier], response_required=False)
        self._reports[message.ident] = identifier
        return True

    def report_kind(self, message):
        if self.report_available and any(m is message for m in self.reports):
            return self._reports[message.ident]
        return None

    def prepare_fixture(self, identifier, entry, reason=None, report_ref=None):
        self._request_draft = None
        spec = CATALOG.get(identifier)
        if not self.request_ready or spec is None or not self.capabilities.allows_fixture(spec):
            return None
        if spec.correlation == 'UPLINK':
            if (not self.report_available or type(report_ref) is not int
                    or self._reports.get(report_ref) != identifier):
                return None
        elif report_ref is not None:
            return None
        value = spec.field.normalize(entry)
        if value is None:
            return None
        elements = (DraftElement(identifier, value),)
        if reason is not None:
            elements += (DraftElement(reason, ''),)
        draft = RequestDraft(self.session_id, elements, context=(self.station, self.flight), report_ref=report_ref)
        if draft.body:
            self._request_draft = draft
        return self._request_draft

    def prepare_request(self, kind, entry):
        self._request_draft = None
        if not self.request_ready or normalize_request(kind, entry) is None:
            return None
        self._request_draft = RequestDraft(self.session_id, (DraftElement(kind, entry),))
        return self._request_draft

    def can_submit_request(self, draft):
        if (not self.request_ready or draft is None or draft is not self._request_draft
                or draft.session != self.session_id or draft.live or not draft.body):
            return False
        primary = CATALOG.get(draft.elements[0].kind)
        if primary is None:
            return True  # Legacy local drafts never enter the simulated transport.
        if not self.capabilities.allows_fixture(primary) or draft.context != (self.station, self.flight):
            return False
        if primary.correlation == 'UPLINK':
            return any(m.ident == draft.report_ref and self._reports[m.ident] == primary.identifier
                       for m in self.reports)
        return True

    def submit_request(self, draft):
        if not self.can_submit_request(draft):
            return False
        primary = CATALOG.get(draft.elements[0].kind)
        if primary and primary.correlation == 'UPLINK':
            source = next(m for m in self.reports if m.ident == draft.report_ref)
            self._request_draft = None
            del self._reports[source.ident]
            source.unread, source.status = False, 'CLOSED'
            self.record('TX', draft.body, status='SENT', unread=False, response_required=False,
                        request_ref=source.ident)
            return True
        if any(m.request_ref == m.ident and m.status == 'PENDING' and m.body == draft.body
               for m in self.messages):
            return False
        self._request_draft = None
        if primary and primary.family == 'EXPECT':
            self._queries.add(self.next_id)
        self.record('TX', draft.body, status='PENDING', unread=False, response_required=False,
                    request_ref=self.next_id)
        return True

    def is_query(self, message):
        return message.session == self.session_id and message.ident in self._queries

    def receive_request_reply(self, reply):
        if (not self.request_ready or not isinstance(reply, RequestReply)
                or type(reply.session) is not int or reply.session != self.session_id
                or type(reply.request_id) is not int or type(reply.accepted) is not bool):
            return False
        outgoing = next((m for m in self.messages if m.ident == m.request_ref == reply.request_id
                         and m.session == reply.session and m.direction == 'TX' and m.status == 'PENDING'), None)
        if outgoing is None:
            return False
        if outgoing.ident in self._queries:
            self._queries.remove(outgoing.ident)
            outgoing.status = 'CLOSED'
            body = 'SIM EXPECT IN 10 MIN. INFORMATION ONLY.' if reply.accepted else 'SIM UNABLE TO ESTIMATE'
        else:
            outgoing.status = 'ACCEPTED' if reply.accepted else 'REJECTED'
            body = f'SIM REQUEST {outgoing.status}'
        self.record('RX', body, status='INFO', response_required=False,
                    request_ref=outgoing.ident)
        return True

    def respond(self,msg,response):
        if not self.active or not any(m is msg for m in self.messages) or msg.direction!='RX' or not msg.response_required or msg.status not in ('OPEN','STANDBY') or response not in ('WILCO','UNABLE','STANDBY') or (msg.status=='STANDBY' and response=='STANDBY'): return False
        msg.status=response; msg.unread=False
        self.record('TX',f'{response} / MSG {msg.ident}',status='SENT',unread=False,response_required=False)
        return True

    @property
    def pending(self): return [m for m in self.messages if m.direction=='RX' and m.response_required and m.status in ('OPEN','STANDBY')]


class DisabledATC(VirtualATC):
    capabilities = RequestCapabilities()
    disabled = True

    def connect(self, station, flight):
        return False
