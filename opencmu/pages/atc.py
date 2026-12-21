"""Shared Pegasus-inspired ATC pages for flight simulation."""
import re
import textwrap
from ..display.renderer import Frame
from ..services.virtual_atc import VirtualATC
from ..services.atc_interface import ATCService
from ..services.cpdlc_codec import response_wire_text
from . import departure_clearance, fixture_dialogues, oceanic
from .diagnostics import render_recovery
from ..profiles.base import MenuItem, menu_action, render_menu_items
from ..profiles.boeing import PEGASUS_ATC
from ..services.structured_atc import CATALOG, RequestReply, live_request_body, normalize_request

REQUEST_PAGES = {kind: f'{kind} REQUEST' for kind in ('ALTITUDE', 'SPEED', 'OFFSET', 'ROUTE', 'VOICE')}
ENTRY_SCREENS = frozenset((*REQUEST_PAGES.values(), 'REQUEST ENTRY'))
REQUEST_FIELDS = {'ALTITUDE': 'ALTITUDE / FL', 'SPEED': 'SPEED / MACH', 'ROUTE': 'ROUTE'}

REQUEST_SEQUENCE = ('ALTITUDE', 'SPEED', 'OFFSET', 'ROUTE')
ALT_MODES = {2: ('DM9', 'CLIMB'), 3: ('DM10', 'DESCENT'), 7: ('DM8', 'CRZ CLB')}


class ATCPages:
    def __init__(self, service: ATCService = None, *, layout=PEGASUS_ATC):
        self.oceanic = oceanic.OceanicPages()
        self.departure = departure_clearance.DeparturePages()
        self.layout = layout
        self.service = service if service is not None else VirtualATC()
        self.screen = 'LOGON'
        self.station = ''
        self.logon_confirmation = None
        self.end_confirmation = None
        self.handoff_confirmation = None
        self.tuned_prompt = None
        self.recovery_context = None
        self.page = 0
        self.snapshot = []
        self.selected = None
        self.response = ''
        self.response_confirmation = None
        self.transmission_seen = None
        self.confirmation_rendered = False
        self.draft = ''
        self.reviewed = False
        self.visited = set()
        self.log_scope = 'CURRENT'
        self.request_kind = ''
        self.element_id = None
        self.reason = None
        self.report_ref = None
        self.request_entry = ''
        self.request_draft = None
        self.request_session = None
        self.request_seen = set()

    def enter(self):
        if oceanic.available(self.service):
            self.service.cancel_position()
        self.clear_request()
        self.log_scope='CURRENT'
        pending = self.service.pending
        unread = self.service.unread
        if not self.service.active: self.go('LOGON')
        elif len(unread)==1 and not any(m is not unread[0] for m in pending):
            self.select_unread_log()
            self.open(unread[0])
        elif len(pending)==1 and not unread: self.open(pending[0])
        elif pending or unread:
            self.select_unread_log()
            self.go('LOG')
        else: self.go('INDEX')

    def go(self, screen):
        self.screen=screen; self.page=0; self.response=''; self.snapshot=[]
        self.response_confirmation = None
        self.transmission_seen = None
        self.confirmation_rendered = False
        self.tuned_prompt = None

    def open(self, msg):
        self.selected=msg; self.go('UPLINK'); self.visited=set(); self.reviewed=False
        if not getattr(self.service, 'require_review', False):
            self.review_page()

    def review_page(self):
        self.visited.add(self.page)
        self.reviewed=len(self.visited)==len(self.body_pages())
        if self.reviewed: self.service.mark_read(self.selected)

    def log_items(self):
        return list(reversed(self.service.archive if self.log_scope=='ARCHIVE' else self.service.messages))

    def select_unread_log(self):
        self.log_scope = ('CURRENT' if self.service.pending or any(m.unread for m in self.service.messages)
                          else 'ARCHIVE')

    def clear_request(self):
        if self.request_draft is not None:
            self.service.cancel_request(self.request_draft)
        self.request_draft = None
        self.request_seen.clear()
        self.element_id = self.reason = self.report_ref = None
        self.request_entry = ''
        self.request_session = None

    def can_simulate_reply(self):
        msg = self.selected
        return (self.service.request_ready and msg is not None and msg.direction == 'TX'
                and msg.request_ref == msg.ident and msg.status == 'PENDING'
                and msg.session == self.service.session_id)

    def title(self, f, label, page):
        f.heading(label, page)

    def body_pages(self):
        lines=[]
        for line in (self.selected.body if self.selected else '').splitlines():
            lines.extend(textwrap.wrap(line,24) or [''])
        return [lines[n:n+5] for n in range(0,len(lines),5)] or [[]]

    def request_pages(self):
        body = self.request_draft.body if self.request_draft else ''
        lines = [line for element in (body or '').splitlines() for line in textwrap.wrap(element, 24)]
        return [lines[index:index + 5] for index in range(0, len(lines), 5)] or [[]]

    @property
    def fixture_requests(self):
        return self.service.capabilities.expanded_requests and self.service.structured_requests

    def entry_verify_key(self, c):
        if (not self.request_available or self.request_session != self.service.session_id
                or c.scratch or not (self.request_kind == 'VOICE' or self.request_entry)):
            return None
        return 12 if self.fixture_requests and self.request_kind != 'VOICE' else 11

    def menu_verify_available(self, c):
        return (self.service.capabilities.live_transmission or self.fixture_requests) and bool(
            self.request_entry and self.entry_verify_key(c))

    def request_menu(self):
        if not self.fixture_requests or not self.request_available:
            return self.layout.requests
        return tuple(MenuItem(3, 'OFFSET', 'OFFSET') if item.action == 'OFFSET' else item
                     for item in self.layout.requests if not (self.request_entry and item.key == 7))

    def select_request(self, c, kind):
        if kind != self.request_kind or self.request_session != self.service.session_id:
            self.clear_request()
        self.request_kind = kind
        self.request_session = self.service.session_id
        if kind == 'OFFSET' and not self.element_id:
            self.element_id = 'DM15'
        if kind != 'VOICE' and c.scratch and self.valid_request_entry(c.scratch):
            self.request_entry = c.transfer(self.request_entry, self.valid_request_entry)
            self.normalize_entry()
        self.go(REQUEST_PAGES[kind])

    def fixture_option(self, c, code):
        if self.request_kind == 'ALTITUDE' and code in ALT_MODES:
            target = ALT_MODES[code][0]
            self.element_id = None if self.element_id == target else target
            self.reason = None
            if self.request_entry and not self.valid_request_entry(self.request_entry):
                self.request_entry = ''
                c.notice = 'REENTER ALTITUDE'
        elif self.request_kind == 'ALTITUDE' and code == 10 and self.element_id == 'DM9':
            self.reason = None if self.reason else 'DM65'
        elif self.request_kind == 'OFFSET' and code == 10:
            self.element_id = 'DM15' if self.element_id == 'DM27' else 'DM27'
        elif self.request_kind == 'ROUTE' and code == 7:
            field = CATALOG['DM70'].field
            old = self.request_entry if self.element_id == 'DM70' else ''
            heading = c.transfer(old, lambda value: field.normalize(value) is not None)
            if heading:
                self.request_entry = field.normalize(heading)
                self.element_id = 'DM70'
            elif old:
                self.request_entry = ''
                self.element_id = None
            elif not c.scratch:
                c.notice = 'ENTER HEADING AT 1R'

    def key(self, c, code):
        s=self.screen; svc=self.service
        lab=getattr(svc,'protocol_lab',False)
        external=getattr(svc,'network_atc',False)
        live_sim = getattr(svc, 'live_sim', False)
        if s in oceanic.SCREENS:
            self.oceanic.key(c, code)
            return
        if s == 'LOGON' and code in (10, 29) and oceanic.available(svc):
            self.oceanic.open(c, 'ADS LAB')
            return
        if s in ENTRY_SCREENS and self.request_session is not None and self.request_session != svc.session_id:
            self.clear_request()
            self.go('REQUEST')
            c.notice = 'REQUEST SESSION CHANGED'
            return
        if code in (28,29):
            if (self.fixture_requests and self.request_available and s in ENTRY_SCREENS
                    and self.request_kind in REQUEST_SEQUENCE):
                if self.request_entry or c.scratch:
                    c.notice = 'VERIFY OR ERASE ENTRY'
                else:
                    index = REQUEST_SEQUENCE.index(self.request_kind) + (1 if code == 29 else -1)
                    self.select_request(c, REQUEST_SEQUENCE[index % len(REQUEST_SEQUENCE)])
                return
            count=max(1,(len(self.log_items())+4)//5) if s=='LOG' else len(self.body_pages()) if s=='UPLINK' else 1
            if s == 'VERIFY REQUEST':
                count = len(self.request_pages())
                self.transmission_seen = None
                self.confirmation_rendered = False
            self.page=max(0,min(count-1,self.page+(1 if code==29 else -1)))
            if s == 'LOG':
                self.snapshot = []
            if s == 'UPLINK' and not getattr(svc, 'require_review', False):
                self.review_page()
            return
        if not 1<=code<=12: return
        if s in departure_clearance.SCREENS:
            self.departure.key(c, self, code)
        elif s=='LOGON':
            if external:
                if code == 5 and getattr(svc, 'provider', '') == 'BEYONDATC':
                    action = svc.link_action(c.fields['flight'])
                    if action:
                        args = (c.fields['flight'],) if action == 'connect' else ()
                        c.notice = svc.link.submit(action, *args)
                elif code == 2 and getattr(svc, 'provider', '') == 'BEYONDATC':
                    c.field('flight', lambda x: bool(re.fullmatch('[A-Z0-9]{1,8}', x)), 8)
                elif code == 3 and getattr(svc, 'provider', '') == 'BEYONDATC':
                    self.departure.enter(c, self)
                elif code == 1 and svc.can_start:
                    self.station = c.transfer(self.station, svc.valid_station, 4 if live_sim else 8)
                elif code == 7 and live_sim and svc.can_cancel_handoff:
                    self.handoff_confirmation = svc.handoff
                    self.go('CANCEL TRANSFER')
                elif code==7 and svc.can_end:
                    self.end_confirmation = self.end_context(c)
                    self.go('END VERIFY')
                elif code == 7 and svc.can_logon(self.station, c.fields['flight']):
                    self.logon_confirmation = (self.station, c.fields['flight'], svc.connection_generation)
                    self.go('VERIFY LOGON')
                elif code == 7 and svc.can_start and not self.station:
                    c.notice = 'ENTER ATS UNIT AT 1L'
                elif code == 7 and self.transport(c).busy:
                    c.notice = 'LINK BUSY'
                elif code == 8 and getattr(svc, 'can_confirm_handoff_tuned', False):
                    if self.tuned_prompt is svc.handoff:
                        self.tuned_prompt = None
                        svc.confirm_handoff_tuned()
                elif code==8 and svc.can_confirm_closure: self.go('PEER CLOSE VERIFY')
                elif code == 10 and svc.needs_recovery:
                    self.recovery_context = svc.recovery_context
                    self.go('SESSION RESET')
                elif code==6: self.go('INDEX')
                elif code==12 and svc.unread:
                    self.select_unread_log()
                    self.go('LOG')
                return
            if lab:
                if code==1 and not svc.locked: self.station=c.transfer(self.station,lambda x:x in ('DEMO','KUSA'),4)
                elif code==2 and not svc.locked: c.field('flight',lambda x:bool(re.fullmatch('[A-Z0-9]{1,8}',x)),8)
                elif code==7 and svc.state=='ACTIVE' and not svc.uncertain: self.go('END VERIFY')
                elif code==7 and not svc.locked:
                    if svc.connect(self.station,c.fields['flight']): self.draft=''; self.selected=None; c.notice=svc.state
                    else: c.notice=svc.error
                elif code==8 and svc.state=='LOGON PENDING': svc.accept(True); c.notice=svc.state
                elif code==9 and svc.state=='LOGON PENDING': svc.accept(False); c.notice=svc.state
                elif code==8 and svc.state=='END PENDING': svc.finish(); c.notice=svc.state
                elif code==10 and svc.locked: self.go('LAB RESET')
                elif code==6: self.go('INDEX')
                return
            if code==1 and not svc.active:
                self.station=c.transfer(self.station,lambda x: x=='DEMO',4)
            elif code==2:
                if svc.active and c.scratch: c.notice='END TEST SESSION FIRST'
                else: c.field('flight',lambda x:bool(re.fullmatch('[A-Z0-9]{1,8}',x)),8)
            elif code==7:
                if svc.active: self.go('END VERIFY')
                elif svc.connect(self.station,c.fields['flight']):
                    self.draft=''; self.selected=None; c.notice='LOCAL SESSION READY'
                else: c.notice=getattr(svc,'error','') or 'ENTER DEMO / FLT NO'
            elif code==6: self.go('INDEX')
        elif s=='INDEX':
            items, capabilities = self.index_menu()
            action = menu_action(items, code, capabilities)
            if action in ('CURRENT', 'ARCHIVE'):
                self.log_scope = action
                self.go('LOG')
            elif action == 'POS RPT':
                self.oceanic.open(c, action)
            elif action == 'INJECT':
                if not svc.inject():
                    c.notice = 'TEST MESSAGE BLOCKED'
                else:
                    c.notice = ('MOCK MESSAGE QUEUED' if getattr(svc, 'mock_network', False) and not svc.online
                                else 'LOCAL TEST MSG RECEIVED')
            elif action:
                if action in ('REQUEST', 'EXPECT', 'REPORT'):
                    self.clear_request()
                    self.request_kind = action
                    self.request_session = svc.session_id
                self.go(action)
        elif s in fixture_dialogues.SCREENS:
            fixture_dialogues.key(self, c, code)
        elif s == 'REQUEST':
            if code == 6:
                self.go('INDEX')
            elif code == 5 and self.request_entry:
                self.clear_request()
                c.scratch = ''
            elif code == 7 and self.menu_verify_available(c):
                self.verify_request(c)
            else:
                kind = menu_action(self.request_menu(), code, self.request_capabilities())
                if kind == 'OFFSET' and not (self.fixture_requests and self.request_available):
                    # A link can drop while the request menu is open.
                    self.go(REQUEST_PAGES[kind])
                elif kind:
                    self.select_request(c, kind)
        elif s == REQUEST_PAGES['OFFSET'] and (not self.fixture_requests or self.element_id not in ('DM15', 'DM27')):
            self.clear_request()
            if code == 6:
                c.scratch = ''
                self.go('REQUEST')
        elif s in ENTRY_SCREENS:
            if code == 6:
                c.scratch = ''
                self.go('REQUEST')
            elif not self.request_available:
                return
            elif code == 1 and self.request_kind != 'VOICE':
                if self.element_id == 'DM70':
                    if not c.scratch:
                        c.notice = 'ENTER DIRECT FIX AT 1L'
                    elif normalize_request('ROUTE', c.scratch):
                        self.element_id = None
                        self.request_entry = c.transfer('', self.valid_request_entry)
                    else:
                        c.notice = 'INVALID ENTRY'
                else:
                    self.request_entry = c.transfer(self.request_entry, self.valid_request_entry)
                    self.normalize_entry()
            elif code == self.entry_verify_key(c):
                self.verify_request(c)
            elif self.fixture_requests and svc.request_ready:
                self.fixture_option(c, code)
        elif s == 'VERIFY REQUEST':
            if code == 6:
                self.clear_request()
                c.scratch = ''
                if self.request_kind in ('REPORT', 'EXPECT'):
                    self.request_session = svc.session_id
                    self.go(self.request_kind)
                else:
                    self.go('REQUEST')
            elif code == 11 and not c.scratch:
                pages = len(self.request_pages())
                if pages > 1 and (self.page != pages - 1 or len(self.request_seen) != pages):
                    c.notice = 'REVIEW ALL PAGES'
                    return
                if live_sim and (not svc.request_ready or not self.transmission_reviewed(c)
                                 or c.fields['flight'] != svc.flight):
                    c.notice = 'REVIEW REQUEST / FLIGHT ID'
                    return
                allowed = svc.can_submit_request(self.request_draft)
                if allowed and not self.confirmation_rendered:
                    c.notice = 'REVIEW REQUEST'
                    return
                if allowed and svc.submit_request(self.request_draft):
                    self.clear_request()
                    self.log_scope = 'CURRENT'
                    self.go('LOG')
                else:
                    self.clear_request()
                    self.go('INDEX' if self.request_kind in ('REPORT', 'EXPECT') else 'REQUEST')
                    c.notice = 'REQUEST NOT SENT'
        elif s == 'VERIFY LOGON' and external:
            if code in (6, 11):
                draft = self.logon_confirmation
                current = (self.station, c.fields['flight'], svc.connection_generation)
                if code == 11 and draft == current and (not svc.can_logon(*draft[:2])
                                                         or not self.transmission_reviewed(c)):
                    return
                self.logon_confirmation = None
                self.go('LOGON')
                if code == 11:
                    if draft != current:
                        c.notice = 'REVIEW LOGON AGAIN'
                    elif svc.connect(draft[0], draft[1]):
                        self.selected = None
                    else:
                        c.notice = svc.error
        elif s == 'CANCEL TRANSFER' and live_sim:
            if code == 6:
                self.go('LOGON')
            elif code == 11 and self.confirmation_rendered:
                if svc.handoff is self.handoff_confirmation:
                    svc.cancel_handoff()
                self.go('LOGON')
        elif s=='SESSION RESET' and external:
            if code==6: self.go('LOGON')
            elif (code == 11 and self.confirmation_rendered and svc.recovery_context == self.recovery_context
                  and svc.reset()):
                self.go('LOGON')
        elif s=='PEER CLOSE VERIFY' and external:
            if code==6: self.go('LOGON')
            elif code==11 and (not live_sim or self.confirmation_rendered) and svc.confirm_peer_closed(): self.go('LOGON')
        elif s=='LAB RESET' and lab:
            if code==6: self.go('LOGON')
            elif code==11: svc.reset(); self.go('LOGON'); c.notice='LOCAL LAB RESET'
        elif s=='TEST SCENARIOS':
            if svc.capabilities.requested_reports and svc.report_available and code in (4, 5):
                if svc.inject_report('DM32' if code == 4 else 'DM34'):
                    self.go('INDEX')
                    c.notice = 'REPORT REQUEST RECEIVED'
                else:
                    c.notice = 'REPORT ALREADY PENDING'
            elif lab:
                if code==6: self.go('INDEX')
                elif code==4: svc.replay(); c.notice=f'DUP {svc.duplicates} REJ {svc.rejected}'
                elif code==10: svc.online=not svc.online; c.notice='LAB LINK UP' if svc.online else 'LAB LINK DOWN'
                elif code==11: svc.lose_next_ack=True; c.notice='NEXT ACK LOST'
                elif code in (1,2,3,7,8,9):
                    if svc.inject({1:'basic',2:'info',3:'long',7:'roger',8:'affirm',9:'unknown'}[code]): self.go('INDEX'); c.notice='LAB MESSAGE RECEIVED'
                    else: c.notice='LAB MESSAGE BLOCKED'
            elif getattr(svc,'mock_network',False) and code in (4,10,11):
                if code==4: c.notice='REPLAY QUEUED' if svc.replay() else 'NO MESSAGE TO REPLAY'
                elif code==10: c.notice='MOCK LINK UP' if svc.toggle_link() else 'MOCK LINK DOWN'
                else: svc.server.lose_next_reply=True; c.notice='NEXT RESPONSE ACK LOST'
            elif code==6: self.go('INDEX')
            elif code in (1,2,3) and svc.inject({1:'basic',2:'info',3:'long'}[code]):
                self.go('INDEX'); c.notice='MOCK MESSAGE QUEUED' if getattr(svc,'mock_network',False) and not svc.online else 'LOCAL TEST MSG RECEIVED'
        elif s=='LOG':
            if code==6: self.go('INDEX')
            elif code == 12 and self.layout.archive_in_log:
                self.log_scope = 'ARCHIVE' if self.log_scope == 'CURRENT' else 'CURRENT'
                self.go('LOG')
            elif 7<=code<=11 and code-7<len(self.snapshot): self.open(self.snapshot[code-7])
        elif s=='UPLINK':
            m=self.selected
            if code==12: self.go('LOG')
            elif code == 6 and self.page == len(self.body_pages()) - 1:
                related = getattr(svc, 'related_message', lambda _: None)(m)
                if related:
                    self.open(related)
            elif code in (5, 11) and self.can_simulate_reply():
                svc.receive_request_reply(RequestReply(m.session, m.ident, code == 5))
            elif code in (4,5,11) and self.can_respond() and self.page==len(self.body_pages())-1:
                if not self.reviewed: c.notice='REVIEW ALL PAGES'; return
                response=self.response_keys().get(code)
                if not response: return
                if response=='STANDBY' and m.status=='STANDBY': return
                self.go('VERIFY RESPONSE')
                self.response = response
                if external:
                    self.response_confirmation = self.response_context()
        elif s=='VERIFY RESPONSE':
            if code==6: self.go('UPLINK'); self.page=len(self.body_pages())-1
            elif code==11:
                if external and (not self.valid_response_confirmation() or not self.transmission_reviewed(c)):
                    self.go('UPLINK'); self.page=len(self.body_pages())-1
                    c.notice='RESPONSE NOT AVAILABLE'
                    return
                if svc.respond(self.selected, self.response):
                    self.go('UPLINK')
                    self.page = len(self.body_pages()) - 1
                    if not external:
                        c.notice = 'LAB SEND ACCEPTED' if lab else 'LOCAL RESPONSE SAVED'
                else: c.notice=getattr(svc,'error','') or 'RESPONSE NOT AVAILABLE'
        elif s=='FREE TEXT':
            if code==1: self.draft=c.transfer(self.draft)
            elif code==6: self.go('INDEX')
            elif code==11 and self.draft and svc.active: self.go('VERIFY TEXT')
        elif s=='VERIFY TEXT':
            if code==6: self.go('FREE TEXT')
            elif code==11:
                if svc.request(self.draft): self.draft=''; self.go('LOG')
                else: c.notice=getattr(svc,'error','') or 'REQUEST NOT AVAILABLE'
        elif s=='END VERIFY':
            if code==6: self.go('LOGON')
            elif code==11:
                if external and (not svc.can_end or not self.transmission_reviewed(c)
                                 or not self.valid_end_confirmation(c)):
                    return
                if svc.disconnect() is False: c.notice=svc.error
                else:
                    self.draft = ''
                    self.go('LOGON')
                    if not external:
                        c.notice = svc.state if lab else 'LOCAL SESSION ENDED'

    def response_keys(self):
        svc=self.service; m=self.selected
        if getattr(svc,'protocol_lab',False) or getattr(svc,'network_atc',False):
            choices=svc.response_choices(m)
            keys={}
            if 'STANDBY' in choices: keys[4]='STANDBY'
            accept, reject = (11, 5) if getattr(svc, 'network_atc', False) else (5, 11)
            for first,second in (('WILCO','UNABLE'),('ROGER',''),('AFFIRM','NEGATIVE')):
                if first in choices: keys[accept]=first
                if second in choices: keys[reject]=second
            return keys
        return {4:'STANDBY',5:'WILCO',11:'UNABLE'}

    def render_fixture_entry(self, f):
        kind, value = self.request_kind, self.request_entry
        f.pair(10, '', f'{REQUEST_SEQUENCE.index(kind)+1}/4', 1)
        if kind == 'ALTITUDE':
            f.put(1, ' FLIGHT LEVEL' if self.element_id else ' ALTITUDE / FL', size=1)
            f.put(2, value or '-----')
            for key, (identifier, label) in ALT_MODES.items():
                selected = '*' if identifier == self.element_id else ''
                if key <= 6:
                    f.put(key*2, '<' + label + selected)
                else:
                    f.pair(2, '', label + selected + '>')
            if self.element_id == 'DM9':
                f.pair(7, '', 'DUE TO', 1)
                f.pair(8, '', 'WEATHER*>' if self.reason else 'WEATHER>')
        elif kind == 'OFFSET':
            f.put(1, ' OFFSET L/R 1-99 NM', size=1)
            f.put(2, value or '-----')
            f.pair(7, '', 'DEVIATION', 1)
            f.pair(8, '', 'WEATHER*>' if self.element_id == 'DM27' else 'WEATHER>')
        elif kind == 'ROUTE':
            f.pair(1, ' DIRECT / RTE', 'HEADING', 1)
            if self.element_id == 'DM70':
                f.pair(2, '-----', value)
            else:
                f.put(2, value or '-----')
        else:
            f.put(1, ' SPEED / MACH', size=1)
            f.put(2, value or '---')

    def normalize_entry(self):
        if self.element_id and self.request_entry:
            self.request_entry = CATALOG[self.element_id].field.normalize(self.request_entry) or ''
        elif getattr(self.service, 'live_sim', False) and self.request_entry:
            self.request_entry = normalize_request(self.request_kind, self.request_entry,
                                                   flight_level=self.request_kind == 'ALTITUDE') or ''

    def verify_request(self, c):
        if self.request_session != self.service.session_id:
            self.clear_request()
            self.go('REQUEST')
            c.notice = 'REQUEST SESSION CHANGED'
        elif c.scratch:
            c.notice = 'CLEAR OR TRANSFER ENTRY'
        else:
            if self.element_id:
                if not self.service.capabilities.allows_fixture(CATALOG[self.element_id]):
                    c.notice = 'REQUEST UNAVAILABLE'
                    return
                self.request_draft = self.service.prepare_fixture(
                    self.element_id, self.request_entry, self.reason, self.report_ref)
            else:
                self.request_draft = self.service.prepare_request(self.request_kind, self.request_entry)
            if self.request_draft is None:
                c.notice = 'CHECK REQUEST OR SESSION'
            else:
                self.request_seen.clear()
                self.go('VERIFY REQUEST')

    def request_capabilities(self):
        if not self.request_available:
            return ()
        if getattr(self.service, 'live_sim', False):
            return self.service.request_kinds
        return ('ALTITUDE', 'SPEED', 'ROUTE', 'VOICE')

    def index_menu(self):
        service = self.service
        capabilities = []
        if self.request_available:
            capabilities.append('REQUEST')
        if oceanic.available(service):
            capabilities.append('OCEANIC')
        if service.capabilities.expectations and self.request_available:
            capabilities.append('FIXTURE REQUEST')
        if service.capabilities.requested_reports and service.report_available:
            capabilities.append('LOCAL REPORT')
        if service.active and not getattr(service, 'network_atc', False):
            capabilities.append('LOCAL ACTIVE')
        items = self.layout.live_index if getattr(service, 'live_sim', False) else self.layout.fixture_index
        return items, capabilities

    def valid_request_entry(self, value):
        if self.element_id:
            return self.fixture_requests and CATALOG[self.element_id].field.normalize(value) is not None
        if getattr(self.service, 'live_sim', False):
            return live_request_body(self.request_kind, value) is not None
        return normalize_request(self.request_kind, value) is not None

    @property
    def request_available(self):
        return getattr(self.service, 'request_available', self.service.request_ready)

    def transmission_reviewed(self, c):
        return self.transmission_seen is not None and self.transmission_seen == self.transport(c).transmission_context

    def transport(self, c):
        return getattr(self.service, 'link', c.link)

    def end_context(self, c):
        svc = self.service
        return svc.session_id, svc.connection_generation, c.fields['flight'], svc.flight

    def valid_end_confirmation(self, c):
        return (self.end_confirmation == self.end_context(c)
                and (not self.service.live_sim or c.fields['flight'] == self.service.flight))

    def response_context(self):
        svc = self.service
        return (id(self.selected), self.response, svc.peer, svc.flight, svc.session_id,
                svc.connection_generation)

    def valid_response_confirmation(self):
        return (self.response_confirmation == self.response_context() and self.can_respond(for_send=True)
                and self.response in self.service.response_choices(self.selected))

    def can_respond(self, *, for_send=False):
        svc = self.service
        m = self.selected
        if getattr(svc, 'network_atc', False):
            return svc.can_respond_to(m, for_send=for_send)
        else:
            enabled = (svc.active and getattr(svc, 'state', 'ACTIVE') == 'ACTIVE'
                       and not getattr(svc, 'uncertain', False) and not getattr(svc, 'inflight', False))
        return (enabled and m and any(x is m for x in svc.messages)
                and m.direction == 'RX' and m.response_required and m.status in ('OPEN','STANDBY'))

    def render(self,c):
        f=Frame(); s=self.screen; svc=self.service
        mock=getattr(svc,'mock_network',False)
        lab=getattr(svc,'protocol_lab',False)
        external=getattr(svc,'network_atc',False)
        validation = getattr(svc, 'response_validation', False)
        live_sim = getattr(svc, 'live_sim', False)
        disabled = getattr(svc, 'disabled', False)
        self.transmission_seen = None
        self.tuned_prompt = None
        if not live_sim:
            mode_label = ('ATC DISABLED' if disabled else 'OFFLINE FIXTURE' if external else 'OFFLINE PROTOCOL LAB' if lab else
                          'MOCK NETWORK ONLY' if mock else 'LOCAL SIMULATION ONLY')
            if s in ('POS RPT', 'VERIFY POS'):
                f.pair(11, 'LOCAL SIM', 'LAST FUEL INOP', 1)
            else:
                f.center(11, mode_label, 1)
        if s in oceanic.SCREENS:
            self.oceanic.render(c, f)
        elif s in departure_clearance.SCREENS:
            self.departure.render(c, self, f)
        elif s=='LOGON' and external:
            f.heading('ATC LOGON/STATUS'); f.pair(1,' ATS UNIT' if live_sim else ' FIXTURE PEER','SESSION ',1)
            if live_sim and svc.active:
                self.station = svc.station
            station = self.station
            if live_sim and svc.locked:
                station = svc.handoff.source if svc.handoff_pending else svc.station
            action = ('CANCEL>' if live_sim and svc.can_cancel_handoff else 'END>' if svc.can_end else
                      'START>' if svc.can_logon(station, c.fields['flight']) else '')
            f.pair(2, station or ('[    ]' if live_sim else '[        ]'), action)
            f.put(3,' FLT NO',size=1)
            ready_to_transfer = getattr(svc, 'can_confirm_handoff_tuned', False)
            f.pair(4,(c.fields['flight'] if live_sim and svc.can_start else svc.flight or c.fields['flight']) or '[      ]',
                   'TUNED>' if ready_to_transfer else 'PEER CLOSED>' if svc.can_confirm_closure else '')
            authority = svc.current_authority
            if authority:
                f.pair(5, '', 'ACT CTR', size=1)
                f.pair(6, '', authority if authority != 'KUSA' else '----')
            if ready_to_transfer:
                self.tuned_prompt = svc.handoff
                f.put(5, 'TUNE + CHECK IN', size=1)
            f.pair(7, ' SERVICE', 'NEXT CTR' if svc.next_authority else '', size=1)
            f.pair(8, svc.service_availability, svc.next_authority or ('RESET>' if svc.needs_recovery else ''))
            if live_sim and svc.handoff:
                transfer_status = svc.handoff.outcome or 'TRANSFER PENDING'
                if transfer_status != svc.state:
                    f.center(11, transfer_status, 1)
            provider = 'FIXTURE LINK' if validation else getattr(svc, 'provider', 'LINK')
            f.pair(9, provider, 'ATC SESSION ', 1)
            f.pair(10,'UP' if svc.link_online else 'DOWN',svc.state)
            if getattr(svc, 'provider', '') == 'BEYONDATC':
                f.put(6, '<DEP CLEARANCE')
                link_action = svc.link_action(c.fields['flight'])
                if link_action:
                    f.put(10, '<' + link_action.upper())
                elif svc.link.busy:
                    f.put(10, 'BUSY')
                if svc.link.error:
                    f.center(11, svc.link.error, 1)
            f.pair(12,'<ATC INDEX','NEW MSG LOG>' if svc.unread else '')
        elif s == 'VERIFY LOGON':
            f.heading('VERIFY ATC LOGON')
            station, flight, generation = self.logon_confirmation
            f.pair(2, 'ATS UNIT', station)
            f.pair(4, 'FLIGHT', flight or '[      ]')
            if (svc.can_logon(station, flight)
                    and self.logon_confirmation == (self.station, c.fields['flight'], svc.connection_generation)):
                self.transmission_seen = self.transport(c).transmission_context
                f.pair(10, '', 'CONFIRM>')
            f.pair(12, '<CANCEL')
        elif s == 'CANCEL TRANSFER':
            f.heading('CANCEL ATC TRANSFER')
            if svc.handoff is self.handoff_confirmation and svc.can_cancel_handoff:
                f.pair(4, 'NEXT CTR', svc.next_authority)
                if svc.handoff.source_released:
                    f.center(6, 'CHECK ATC BEFORE LOGON', 1)
                f.pair(10, '', 'CONFIRM>')
                self.confirmation_rendered = True
            f.pair(12, '<RETURN')
        elif s=='SESSION RESET':
            self.confirmation_rendered = (self.recovery_context is not None
                                          and self.recovery_context == svc.recovery_context)
            render_recovery(f, self.confirmation_rendered)
        elif s=='PEER CLOSE VERIFY':
            self.confirmation_rendered = svc.can_confirm_closure
            f.heading('CONFIRM PEER CLOSED'); f.center(4,'VERIFY AT REMOTE PEER',1)
            f.pair(10, '', 'CONFIRM>' if self.confirmation_rendered else '')
            f.pair(12,'<CANCEL')
        elif s=='LOGON' and lab:
            f.heading('ATC LOGON/STATUS'); f.pair(1,' LOGON TO','LAB SESSION ',1)
            f.pair(2,self.station or '[----]','END>' if svc.state=='ACTIVE' and not svc.uncertain else 'START>' if not svc.locked else '')
            f.put(3,' FLT NO',size=1); f.pair(4,svc.flight if svc.locked else c.fields['flight'] or '[      ]','ACCEPT>' if svc.state=='LOGON PENDING' else 'CONFIRM END>' if svc.state=='END PENDING' else '')
            f.pair(6,'','REJECT>' if svc.state=='LOGON PENDING' else '')
            f.pair(8,'','RESET>' if svc.locked else '')
            f.pair(9,' LINK','ATC SESSION ',1); f.pair(10,'UP' if svc.online else 'DOWN','UNCERTAIN' if svc.uncertain else svc.state)
            f.pair(12,'<ATC INDEX')
        elif s=='LAB RESET':
            f.heading('RESET LOCAL LAB'); f.center(4,'ABANDON LOCAL SESSION?'); f.pair(10,'','CONFIRM>'); f.pair(12,'<CANCEL')
        elif s=='LOGON':
            f.heading('ATC LOGON/STATUS')
            f.pair(1,' LOGON TO','SESSION ',1)
            f.pair(2,self.station or '[----]','END>' if svc.active else 'START>' if self.station=='DEMO' and c.fields['flight'] and not disabled else '')
            f.put(3,' FLT NO',size=1); f.put(4,svc.flight if svc.active else c.fields['flight'] or '[      ]')
            f.put(5,' TEST STATION',size=1); f.put(6,'DEMO ONLY')
            f.pair(9,' LINK','ATC SESSION ',1); f.pair(10,('MOCK UP' if svc.online else 'MOCK DOWN') if mock else 'DISABLED' if disabled else 'LOCAL','ACTIVE' if svc.active else 'OFF')
            if oceanic.available(svc):
                f.pair(8, 'STORAGE ERR' if svc.storage_error else '', 'ADS LAB>')
            elif getattr(svc, 'storage_error', False):
                f.put(8, 'LOG STORAGE ERROR', size=1)
            f.pair(12,'<ATC INDEX','')
        elif s=='INDEX':
            f.heading(self.layout.headings.get('INDEX', 'ATC INDEX'))
            items, capabilities = self.index_menu()
            render_menu_items(f, items, capabilities)
            if 'LOCAL REPORT' in capabilities:
                count = len(svc.reports)
                if count:
                    f.pair(7, '', '1 REPORT DUE' if count == 1 else f'{count} REPORTS DUE', 1)
            if getattr(svc, 'storage_error', False):
                f.put(11, 'LOG STORAGE ERROR', size=1)
            if svc.unread:
                f.put(3, 'NEW MSG IN LOG', size=1)
            if validation:
                f.pair(5, svc.station or '----', f'{len(svc.pending)} PENDING', 1)
        elif s in fixture_dialogues.SCREENS:
            fixture_dialogues.render(self, c, f)
        elif s == 'REQUEST':
            f.heading('ATC REQUEST')
            render_menu_items(f, self.request_menu(), self.request_capabilities())
            if not self.request_available:
                f.put(7, 'REQUESTS UNAVAILABLE', size=1)
            if self.request_entry:
                f.pair(10, '<ERASE REQUEST', self.request_entry[:10])
                if self.menu_verify_available(c):
                    f.pair(2, '', 'VERIFY>')
            f.pair(12, '<ATC INDEX')
        elif s == REQUEST_PAGES['OFFSET'] and (not self.fixture_requests or self.element_id not in ('DM15', 'DM27')):
            f.heading('ATC OFFSET REQUEST')
            f.center(4, 'OFFSET INOP')
            f.pair(12, '<ATC REQUEST')
        elif s in ENTRY_SCREENS:
            voice = self.request_kind == 'VOICE'
            fixture = self.fixture_requests and not voice
            title = 'ATC VOICE CONTACT' if voice else f'ATC {self.request_kind} REQUEST'
            f.heading(title)
            if self.request_session != svc.session_id or not self.request_available:
                f.center(4, 'REQUEST UNAVAILABLE')
            elif voice:
                f.pair(2, 'SIM STATION', svc.station)
            elif fixture:
                self.render_fixture_entry(f)
            else:
                field = REQUEST_FIELDS[self.request_kind]
                if live_sim:
                    field = {'ALTITUDE': 'FLIGHT LEVEL', 'ROUTE': 'DIRECT TO FIX'}.get(self.request_kind, field)
                f.put(1, field, size=1)
                f.put(2, self.request_entry or '[                      ]')
            verify_key = self.entry_verify_key(c)
            if verify_key == 11:
                f.pair(10, '', 'VERIFY>')
            f.pair(12, '<ATC REQUEST', 'VERIFY>' if verify_key == 12 else '')
        elif s == 'VERIFY REQUEST':
            self.confirmation_rendered = False
            pages = self.request_pages()
            self.page = min(self.page, len(pages)-1)
            allowed = svc.can_submit_request(self.request_draft) and self.request_session == svc.session_id
            if allowed:
                self.request_seen.add(self.page)
            else:
                self.request_seen.clear()
            multi = len(pages) > 1
            title = 'VERIFY REPORT' if self.report_ref else self.layout.headings.get(s, 'VERIFY ATC REQUEST')
            f.heading(title, f'{self.page+1}/{len(pages)}' if multi else '')
            for row, line in enumerate(pages[self.page], 2):
                f.put(row, line)
            station_label = 'ATS UNIT' if live_sim else 'SIM STATION'
            if mock or lab:
                station_label = 'LOCAL RECORD ONLY'
            f.pair(7 if multi or len(pages[self.page]) > 2 else 4, station_label, svc.station)
            if self.report_ref:
                f.pair(6, 'SIM MSG', str(self.report_ref))
            if live_sim:
                f.pair(8 if multi else 6, 'FLIGHT', svc.flight)
            if multi and self.page != len(pages)-1:
                f.put(10, 'MORE - NEXT PAGE', size=1)
            elif multi and len(self.request_seen) != len(pages):
                f.put(10, 'REVIEW ALL PAGES', size=1)
            elif (allowed and not c.scratch
                    and (not live_sim or c.fields['flight'] == svc.flight)):
                self.confirmation_rendered = True
                self.transmission_seen = self.transport(c).transmission_context
                f.pair(10, '', 'SEND>')
            f.pair(12, '<CANCEL')
        elif s=='TEST SCENARIOS':
            f.heading('ATC TEST SCENARIOS'); f.pair(2,'<RESPONSE TEST'); f.pair(4,'<INFO ONLY'); f.pair(6,'<MULTIPAGE TEST'); f.pair(12,'<ATC INDEX')
            if lab:
                f.pair(2,'<RESPONSE TEST','ROGER>'); f.pair(4,'<INFO ONLY','AFFIRM>'); f.pair(6,'<MULTIPAGE TEST','UNKNOWN>'); f.pair(8,'<REPLAY','LINK DOWN>' if svc.online else 'LINK UP>'); f.pair(10,f'DUP {svc.duplicates}','LOSE ACK>')
            elif svc.capabilities.requested_reports and svc.report_available:
                f.put(8, '<CONFIRM ALTITUDE')
                f.put(10, '<CONFIRM SPEED')
            elif mock:
                f.pair(8,'<REPLAY', 'LINK DOWN>' if svc.online else 'LINK UP>')
                f.pair(10,'','LOSE ACK>')
                f.put(9,f'DUP {svc.duplicates} REJ {svc.rejected}',size=1)
        elif s=='LOG':
            items=self.log_items(); count=max(1,(len(items)+4)//5)
            self.page=min(self.page,count-1); self.title(f,'ATC ARCHIVE' if self.log_scope=='ARCHIVE' else 'ATC LOG',f'{self.page+1}/{count}')
            self.snapshot=items[self.page*5:self.page*5+5]
            for i, message in enumerate(self.snapshot):
                header = f'{message.utc} {message.direction}'
                if self.log_scope == 'ARCHIVE':
                    station = svc.session_stations.get(message.session, '') if external else ''
                    header += f' {station or message.date[5:]}'
                status = 'NEW' if message.unread else message.status
                f.pair(1+i*2, header, status, size=1)
                preview = ' '.join(message.body.split())
                f.pair(2+i*2, preview[:21], '>')
            if not items: f.center(6,'NO ATC MESSAGES')
            scope = ('ARCHIVE>' if self.log_scope == 'CURRENT' else 'CURRENT LOG>') if self.layout.archive_in_log else ''
            f.pair(12,'<ATC INDEX', scope)
        elif s=='UPLINK':
            m=self.selected; pages=self.body_pages(); self.page=min(self.page,len(pages)-1)
            if getattr(svc, 'require_review', False):
                self.review_page()
            self.title(f,f'{m.utc} ATC '+('UPLINK' if m.direction=='RX' else 'DOWNLINK'),f'{self.page+1}/{len(pages)}')
            label = f' {"REQ" if external else "SIM REQ"} {m.request_ref}' if m.request_ref else (
                svc.session_stations.get(m.session, svc.station) if external else ' TEST MESSAGE')
            f.pair(1, label, 'STATUS ', 1); f.pair(2,f'{m.ident} {m.flight}',m.status)
            for i,line in enumerate(pages[self.page],3): f.put(i,line,size=1)
            if self.can_simulate_reply():
                if self.fixture_requests and svc.is_query(m):
                    f.pair(10, '<SIM ESTIMATE', 'UNABLE>')
                else:
                    f.pair(10, '<SIM ACCEPT', 'SIM REJECT>')
            elif self.can_respond() and self.reviewed and self.page==len(pages)-1:
                keys=self.response_keys()
                f.pair(8,'<STANDBY' if m.status!='STANDBY' and 4 in keys else '')
                f.pair(10,'<'+keys[5] if 5 in keys else '',keys[11]+'>' if 11 in keys else '')
            if self.page<len(pages)-1: f.center(9,'MORE - NEXT PAGE',1)
            elif not self.reviewed: f.center(9,'REVIEW ALL PAGES',1)
            elif any(message is not m for message in svc.unread):
                f.center(9,'NEW MSG IN LOG',1)
            related = getattr(svc, 'related_message', lambda _: None)(m) if self.page == len(pages)-1 else None
            f.pair(12, '<RELATED MSG' if related else '', 'LOG>')
        elif s=='VERIFY RESPONSE':
            wire_response = getattr(svc, 'wire_response', response_wire_text)
            f.heading('VERIFY RESPONSE'); f.put(2, wire_response(self.response) if external or lab else self.response); f.put(4,f'MSG {self.selected.ident}')
            if live_sim:
                response_peer = getattr(svc, 'response_peer', None)
                f.pair(6, 'ATS UNIT', response_peer(self.selected) if response_peer else svc.station)
                contact = getattr(svc, 'response_contact_unit', None)
                unit = contact(self.selected) if contact else ''
                if unit:
                    f.pair(8, 'FREQ CHANGE' if unit == svc.station else 'OTHER ATS UNIT', unit)
            elif validation:
                packet = svc.refs.get(self.selected.ident)
                f.pair(6, 'PEER', svc.peer)
                if packet is not None:
                    f.pair(8, 'UPLINK MIN', str(packet.min))
            if not external or self.valid_response_confirmation():
                if external:
                    self.transmission_seen = self.transport(c).transmission_context
                f.pair(10,'','SEND>')
            else:
                f.center(10,'RESPONSE NOT AVAILABLE',1)
            f.pair(12,'<CANCEL')
        elif s=='FREE TEXT':
            f.heading('ATC FREE TEXT'); f.put(1,' TEST TEXT',size=1); f.put(2,self.draft or '[                      ]')
            if self.draft: f.pair(10,'','VERIFY>')
            f.pair(12,'<ATC INDEX')
        elif s=='VERIFY TEXT':
            f.heading('VERIFY TEST REQUEST'); f.put(2,self.draft); f.pair(10,'','SEND>'); f.pair(12,'<CANCEL')
        elif s=='END VERIFY':
            f.heading('END ATC SESSION' if external else 'END LOCAL SESSION')
            if external and (not svc.can_end or not self.valid_end_confirmation(c)):
                f.center(4, 'END NOT AVAILABLE')
            else:
                f.center(4, 'SEND ATC LOGOFF?' if external else 'END THIS TEST SESSION?')
                if live_sim:
                    f.pair(6, 'ATS UNIT', svc.station)
                    f.pair(8, 'FLIGHT', svc.flight)
                if external:
                    self.transmission_seen = self.transport(c).transmission_context
                f.pair(10, '', 'CONFIRM>')
            f.pair(12, '<CANCEL')
        else:
            f.heading('ATC '+s)
        notice = c.notice or (svc.error if external and not c.scratch else '')
        if notice == 'LINK BUSY' and not self.transport(c).busy:
            notice = ''
        f.put(13, notice or c.scratch, color='a' if external and notice else 'g')
        return f.encode()
