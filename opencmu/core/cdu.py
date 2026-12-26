"""OpenCMU simulator-only ACARS interface.
Design reference: BlueBird Simulations 757 ACARS User and Training Guide v1.01.
"""
import re
import textwrap
from datetime import datetime, timezone

from ..display.renderer import Frame, ROWS, COLS
from ..core.keys import CHARS
ICAO = lambda s: bool(re.fullmatch(r'[A-Z]{4}',s))

from ..profiles.base import menu_action
from ..profiles.boeing import PEGASUS
from ..pages.system import SYSTEM_MENU, render_menu
from ..pages.config import ConfigPages, SCREENS as CONFIG_SCREENS
from ..pages.comms_config import COMMS_CONFIG
from ..pages.atc import ATCPages
from ..pages.diagnostics import link_notice, offline_link
from ..pages.loadsheet import LoadsheetPages, SCREEN_NAMES as PAC_SCREENS
from ..pages.flight import IDENTITY_FIELDS, SCREENS as FLIGHT_SCREENS
from ..pages.oooi import FLIGHT_LOG, FlightLog
from ..pages.weather import ATIS_STATIONS, AtisPage
from ..services.telex import CALL, reply_recipient
from ..services.weather.models import bulletin_product
from ..services.telemetry.model import NullTelemetry

class CDU:
    def __init__(self, link, *, atc_service=None, flight_pages=None, airline=None, config_root=None, hardware_status=None, telemetry=None,
                 lifecycle=None, flight_store=None, recovery_telemetry=None, progress=None, presentation=PEGASUS, native_adapter=None,
                 selected_weather=None, communications=None):
        self.presentation = presentation
        self.native_adapter = native_adapter
        self.flight_pages = flight_pages
        self.airline = airline
        self.telemetry = telemetry if telemetry is not None else NullTelemetry()
        self.lifecycle = lifecycle
        self.progress = progress
        self.flight_log = FlightLog(lifecycle, recovery_telemetry or self.telemetry,
                                    flight_store, progress) if lifecycle is not None else None
        self.config = ConfigPages(config_root, hardware_status, presentation=presentation)
        self.atis = AtisPage()
        self.selected_weather = selected_weather
        self.communications = communications
        self.flight_revision = 0
        self.loadsheet_review = None
        self.pac_pages = LoadsheetPages()
        self.loadsheet_confirm = False
        self.atc=ATCPages(service=atc_service, layout=presentation.atc)
        self.link=link; self.mode=0; self.screen='HOME'; self.stack=[]
        self.scratch=''; self.notice=''; self.confirm=None; self.page=0; self.detail=0
        self.selected=None
        self.fields=dict(flight='',origin='',destination='',alternate='',station='',metar='',taf='',atis='',recipient='')
        self.drafts={k:['']*5 for k in ('TELEX','OPS COMMS','MX COMMS')}
        self.recipients={k:'' for k in self.drafts}
        if airline:
            if airline.has_service('operations'):
                self.recipients['OPS COMMS'] = airline.operations
            if airline.has_service('maintenance'):
                self.recipients['MX COMMS'] = airline.maintenance
            if airline.has_service('dispatch'):
                self.drafts['DISPATCH'] = [''] * 5
                self.recipients['DISPATCH'] = airline.dispatch
        self.editor_parent='TELEX'; self.edit_lines=['']*5
        self.list_snapshot=[]

    def select(self, mode):
        self.pac_pages.clear_rendered()
        self.loadsheet_confirm = False
        if mode==1 and self.mode==1:
            self.scratch=self.notice=''
            self.atc.enter()
            return
        if self.mode!=mode:
            self.config.discard()
            self.mode=mode; self.screen='SYSTEM MENU' if mode==SYSTEM_MENU else 'ATC HOME' if mode==1 else 'HOME'; self.stack=[]
            self.scratch=self.notice=''; self.confirm=None; self.page=self.detail=0; self.selected=None
            self.list_snapshot=[]
            if mode==1: self.atc.enter()

    def go(self, target):
        if target == 'ATIS':
            self.atis.reset()
        elif target == COMMS_CONFIG:
            self.config.comms.begin()
        self.pac_pages.clear_rendered()
        self.loadsheet_confirm = False
        review = (self.selected, self.detail) if self.screen == 'DETAIL' else None
        self.stack.append((self.screen,self.page,review)); self.screen=target; self.page=0; self.confirm=None

    def back(self):
        self.pac_pages.clear_rendered()
        self.screen, self.page, review = self.stack.pop() if self.stack else (
            'ATC HOME' if self.mode == 1 else 'HOME', 0, None)
        if review is not None:
            self.selected, self.detail = review
        self.confirm=None
        self.loadsheet_confirm = False

    def messages(self):
        return list(reversed(self.link.visible(self.fields['flight']) + self.pac_messages()))

    def pac_messages(self):
        session = self.communications
        leg = self.lifecycle.record if self.lifecycle else None
        if (session and session.pac_company_selected and session.va and leg and leg.va_booking
                and tuple(self.fields[key] for key in ('flight', 'origin', 'destination'))
                == (leg.flight, leg.origin, leg.destination)):
            return session.va.messages(leg.va_booking)
        return []

    def unread(self):
        return [m for m in self.messages() if m.get('direction')=='RX' and m.get('unread')]

    def list_items(self):
        direction='TX' if self.screen=='OUTBOX' else 'RX'
        return [m for m in self.messages() if m.get('direction')==direction]

    def open_message(self,m):
        if m.get('va_booking') and m not in self.pac_messages():
            self.notice = 'PAC BOOKING CHANGED'
            return
        self.go('DETAIL')
        self.selected=m; self.detail=0
        self.update_message_review(len(self.message_pages()) == 1, opening=True)

    def update_message_review(self, final_page, *, opening=False):
        message = self.selected
        if message is None:
            return
        changed = False
        if opening and message.get('unread'):
            message['unread'] = False
            changed = True
        if final_page and not message.get('reviewed'):
            message['reviewed'] = True
            changed = True
        if changed:
            if message.get('va_booking'):
                return
            if getattr(self.link, 'journal', None):
                self.link.journal_event('acars', 'message_reviewed', direction=message['direction'],
                                        flight=message['owner'], facility=message['peer'],
                                        outcome='VIEWED' if message['reviewed'] else 'OPENED')
            self.link.save()

    def message_pages(self):
        if not self.selected: return [['NO MESSAGE']]
        if self.selected.get('va_booking') and self.selected not in self.pac_messages():
            return [['PAC BOOKING UNAVAILABLE']]
        weather = self.weather_category(self.selected)
        body = self.selected['body'] if weather else self.selected['body'].replace('@', '\n')
        lines = []
        for line in body.splitlines():
            line=''.join(c if 32<=ord(c)<127 else '?' for c in line)
            lines.extend(textwrap.wrap(line,COLS,replace_whitespace=False) or [''])
        lines_per_page = 9 if weather else 8
        return [lines[i:i+lines_per_page] for i in range(0, len(lines), lines_per_page)] or [['']]

    @staticmethod
    def weather_category(message):
        if message.get('kind', '').upper() != 'INFO':
            return ''
        meta = message.get('weather')
        product = meta.get('product') if isinstance(meta, dict) else bulletin_product(message.get('body', ''))
        return 'D-ATIS' if product == 'ATIS' else product if product in ('METAR', 'TAF') else ''

    def category(self,m):
        k=m.get('kind','').upper()
        if k=='INFO':
            return self.weather_category(m) or 'WX INFO'
        return 'CPDLC' if k=='CPDLC' else 'TELEX' if k=='TELEX' else k[:9] or 'MSG'

    def transfer(self,old,validator=None,limit=24):
        if self.scratch=='DELETE':
            if not old: self.notice='INVALID DELETE'; return old
            self.scratch=''; return ''
        if not self.scratch:
            self.scratch=old[:COLS]; return old
        v=self.scratch.strip()
        if not v or len(v)>limit or (validator and not validator(v)):
            self.notice='INVALID ENTRY'; return old
        self.scratch=''; return v

    def field(self,name,validator=None,limit=24):
        leg = self.lifecycle.record if self.lifecycle else None
        if (leg and leg.va_booking and not leg.complete
                and name in ('flight', 'origin', 'destination') and self.scratch):
            self.notice = 'FINISH CURRENT PAC LEG'
            return
        atc_link = getattr(self.atc.service, 'link', self.link)
        if name=='flight' and (self.link.active or self.link.busy or atc_link.active or atc_link.busy
                              or self.atc.service.active or getattr(self.atc.service,'locked',False)) and self.scratch:
            self.notice='DISCONNECT FIRST'; return
        value = self.transfer(self.fields[name], validator, limit)
        if value != self.fields[name]:
            self.set_field(name, value)
            if self.flight_pages and name in IDENTITY_FIELDS:
                self.flight_pages.invalidate()

    def set_field(self, name, value):
        if value != self.fields[name]:
            self.fields[name] = value
            if name == 'flight':
                self.flight_revision += 1
            if name in IDENTITY_FIELDS and getattr(self.link, 'loadsheet', None):
                self.link.loadsheet.reset()

    def act(self,action,*args):
        product = args[0] if action == 'weather' else 'atis' if action == 'atis' else None
        if product and self.weather_source(product) != 'legacy':
            self.notice = self.selected_weather.submit(self, product, args[-1])
        else:
            self.notice=self.link.submit(action,*args)
        return not self.notice

    def weather_source(self, product):
        return self.selected_weather.source(product) if self.selected_weather else 'legacy'

    def weather_ready(self, product):
        source = self.weather_source(product)
        if source == 'legacy':
            return self.link.active and not self.link.busy
        return source == 'beyondatc' and CALL.fullmatch(self.fields['flight']) and not self.selected_weather.busy

    def key(self,code):
        if code != 7:
            self.loadsheet_confirm = False
        if not self.mode: return
        if self.mode == SYSTEM_MENU and self.screen == 'SYSTEM MENU':
            target = menu_action(self.presentation.system_menu, code)
            if isinstance(target, int):
                self.select(target)
            elif target is not None:
                self.go(target)
            return
        if self.screen == ATIS_STATIONS and code in (28, 29):
            self.atis.station_key(self, code)
            return
        if self.screen in CONFIG_SCREENS and (1 <= code <= 12 or code in (28, 29)):
            self.notice = ''
            self.config.key(self, code)
            return
        if self.screen == FLIGHT_LOG and self.flight_log and (1 <= code <= 12 or code in (28, 29)):
            self.notice = ''
            if self.flight_log.key(self, code):
                return
        if code == 71 and (self.mode == 1 or self.screen == 'ATIS') and self.notice:
            self.notice = ''
            return
        if (code == 71 and self.screen == 'ATIS' and not self.link.error
                and self.atis.dismiss_notification(self)):
            return
        self.notice=''
        if self.mode==1 and (1<=code<=12 or code in (28,29)):
            self.atc.key(self,code); return
        if code != 11 or (self.screen not in self.drafts and self.screen not in ('OFP REVIEW', 'INIT')):
            self.confirm = None
        if code in CHARS:
            if self.scratch=='DELETE': self.scratch=''
            if len(self.scratch)<COLS: self.scratch+=CHARS[code]
            else: self.notice='SCRATCHPAD FULL'
        elif code==41:
            if self.scratch=='DELETE': self.scratch=''
            if self.scratch.endswith('-'): self.scratch=self.scratch[:-1]+'+'
            elif self.scratch.endswith('+'): self.scratch=self.scratch[:-1]+'-'
            elif len(self.scratch)<COLS: self.scratch+='-'
        elif code==71: self.scratch='' if self.scratch=='DELETE' else self.scratch[:-1]
        elif code==69: self.scratch='DELETE'
        elif code in (28,29):
            d=1 if code==29 else -1
            if self.screen in ('INBOX','OUTBOX'):
                self.page=max(0,min(self.page+d,max(0,(len(self.list_items())-1)//5)))
            elif self.screen == 'HOME':
                self.page = max(0, min(self.page+d, len(self.presentation.aoc.home_pages)-1))
            elif self.screen=='DETAIL':
                last_page = len(self.message_pages()) - 1
                self.detail = max(0, min(self.detail+d, last_page))
                self.update_message_review(self.detail == last_page)
            elif self.screen in PAC_SCREENS:
                self.pac_pages.clear_rendered()
                self.page = max(0, min(self.page + d, self.pac_pages.pages(self) - 1))
            elif self.screen == 'LOADSHEET REVIEW':
                self.page = max(0, min(self.page + d, len(self.loadsheet_pages()) - 1))
            elif self.screen=='OFP REVIEW' and self.flight_pages:
                self.page=max(0,min(self.page+d,len(self.flight_pages.review_pages(self.link.active))-1))
            elif self.screen == 'INIT' and self.flight_pages:
                self.flight_pages.page_key(self, d)
            elif self.screen in ('INIT','EDITOR'): self.page=max(0,min(self.page+d,1))
        elif code==25: self.notice='USE LINE SELECT KEY'
        elif 1<=code<=12: self.lsk(code)

    def link_action(self):
        if self.link.busy:
            return '', 'LINK BUSY'
        if self.link.active:
            if getattr(self.atc.service, 'link', self.link) is self.link and getattr(self.atc.service, 'locked', False):
                return '', 'END ATC SESSION FIRST'
            return 'disconnect', ''
        if not getattr(self.link, 'connect_enabled', True):
            return '', 'HOPPIE DISABLED'
        if CALL.fullmatch(self.fields['flight']):
            return 'connect', ''
        return '', 'ENTER CALLSIGN'

    def can_request_loadsheet(self):
        return bool(self.link.active) and not self.link.busy and self.link.loadsheet.status not in ('SENDING', 'REQUESTED')

    def reply_address(self):
        if self.selected and self.selected.get('va_booking'):
            return ''
        return reply_recipient(self.selected, self.airline.load_control if self.airline else '')

    def start_reply(self, *, replace=False):
        if self.link.busy:
            self.notice = 'LINK BUSY'
            return
        sender = self.reply_address()
        if not sender:
            return
        if not replace and any(self.drafts['TELEX']):
            self.go('TELEX REPLACE')
            return
        if replace:
            self.back()
        self.drafts['TELEX'] = [''] * 5
        self.recipients['TELEX'] = sender
        self.go('TELEX')

    def recent_addresses(self):
        history = getattr(self.link, 'recent_recipients', None)
        return history.entries if history and not self.link.busy else ()

    def recent_index(self, entries):
        address = self.recipients['TELEX']
        return entries.index(address) if address in entries else -1

    def aoc_menu_page(self):
        if self.screen == 'HOME':
            return self.presentation.aoc.home_pages[self.page]
        return self.screen

    def lsk(self,code):
        s=self.screen
        if code==6 and s not in ('HOME','ATC HOME'):
            if s=='EDITOR': self.edit_lines=['']*5; self.scratch=''
            self.back(); return
        if s == 'DETAIL' and code == 12:
            self.start_reply()
            return
        if s == 'TELEX REPLACE':
            if code == 11:
                self.start_reply(replace=True)
            return
        if code==12 and s not in ('DETAIL','EDITOR','INBOX','OUTBOX','STATUS'):
            items=self.unread()
            if items: self.open_message(items[-1])
            return
        if self.flight_pages and s in FLIGHT_SCREENS:
            self.flight_pages.key(self,code)
            return
        if s == 'PREFLIGHT' and code == 4 and getattr(self.link, 'loadsheet', None):
            self.go('LOADSHEET')
            return
        if s == 'COMMS' and code == 7 and 'DISPATCH' in self.drafts:
            self.go('DISPATCH')
            return
        if s in PAC_SCREENS:
            self.pac_pages.key(self, code)
            return
        if s in ('LOADSHEET', 'LOADSHEET SEND', 'LOADSHEET REVIEW'):
            self.loadsheet_key(code)
            return
        menu = self.presentation.aoc.menus.get(self.aoc_menu_page())
        if menu is not None:
            if code in menu:
                target = menu[code][1]
                if target in self.presentation.aoc.unavailable:
                    self.notice = 'FUNCTION NOT AVAILABLE'
                else:
                    self.go(target)
            return
        if s=='INIT':
            if self.page==0:
                if code==1: self.field('flight',CALL.fullmatch,8)
                elif code==2: self.field('origin',ICAO,4)
                elif code==8: self.field('destination',ICAO,4)
        elif s=='STATUS':
            if code==1: self.field('flight',CALL.fullmatch,8)
            elif code == 11:
                action, reason = self.link_action()
                if action:
                    self.act(action, self.fields['flight'])
                else:
                    self.notice = reason
        elif s == 'ATIS':
            self.atis.key(self, code)
        elif s == ATIS_STATIONS:
            self.atis.station_key(self, code)
        elif s in ('METAR','TAF'):
            name=s.lower()
            if code==1: self.field(name,ICAO,4)
            elif code==11:
                airport=self.fields[name] or self.fields['origin']
                if not ICAO(airport): self.notice='ENTER AIRPORT'
                elif self.act('weather',name,airport): self.back()
        elif s in self.drafts:
            if code==1: self.recipients[s]=self.transfer(self.recipients[s],CALL.fullmatch,8)
            elif code == 7 and s == 'TELEX':
                entries = self.recent_addresses()
                if entries:
                    self.recipients[s] = entries[(self.recent_index(entries) + 1) % len(entries)]
            elif code == 2 and self.message_template(s):
                if any(self.drafts[s]):
                    self.notice = 'CLEAR DRAFT FIRST'
                else:
                    lines = self.message_template(s).split('\n')
                    self.drafts[s] = lines + [''] * (5 - len(lines))
            elif code==8:
                self.editor_parent=s; self.edit_lines=self.drafts[s].copy(); self.go('EDITOR')
            elif code==11:
                data = self.draft_data(s)
                if not getattr(self.link, 'company_enabled', True): self.notice='AOC DISABLED'
                elif not self.link.active: self.notice='CONNECT FIRST'
                elif self.link.busy: self.confirm=None; self.notice='LINK BUSY'
                elif not all(data): self.notice='CHECK TO / MESSAGE'
                elif self.confirm != (data, self.link.transmission_context):
                    self.confirm = data, self.link.transmission_context
                    self.notice = 'PRESS CONFIRM'
                else:
                    self.confirm = None
                    self.send_draft(s, data)
        elif s=='EDITOR':
            if code==11:
                self.drafts[self.editor_parent]=self.edit_lines.copy(); self.back(); return
            n=code if code<=6 else code-6
            idx=(n-1) if self.page==0 and n<=4 else 4 if self.page==1 and n==1 else -1
            if idx>=0: self.edit_lines[idx]=self.transfer(self.edit_lines[idx])
        elif s in ('INBOX','OUTBOX') and 7<=code<=11:
            # Use the actual last rendered list rather than selecting a newly arrived row.
            idx=code-7
            if idx<len(self.list_snapshot): self.open_message(self.list_snapshot[idx])
        elif s=='LOGON':
            if code==1: self.field('flight',CALL.fullmatch,8)
            elif code==2: self.field('station',CALL.fullmatch,8)
            elif code==11: self.notice='CPDLC NOT AVAILABLE'
        elif s in ('REQUEST','REPORT'): self.notice='CPDLC NOT AVAILABLE'
        else: self.notice='FUNCTION NOT AVAILABLE'

    def loadsheet_pages(self):
        review = self.loadsheet_review
        service = self.link.loadsheet
        if review is None or (review is not service.received and review is not service.latest_received):
            return [['REVIEW FROM ACARS INBOX']]
        body = review['body'].replace('@', '\n')
        lines = [line for part in body.splitlines() for line in (textwrap.wrap(part, COLS) or [''])]
        return [lines[i:i+7] for i in range(0, len(lines), 7)] or [['NO MESSAGE']]

    def loadsheet_key(self, code):
        service = self.link.loadsheet
        if self.screen == 'LOADSHEET':
            if code == 7 and self.can_request_loadsheet():
                self.go('LOADSHEET SEND')
                self.loadsheet_confirm = service.epoch, self.link.transmission_context
            elif code == 7 and not self.link.active:
                self.notice = 'CONNECT FIRST'
            elif code == 8 and (service.latest_received or service.received):
                if service.latest_reply_edition:
                    self.pac_pages.select(self, service.latest_reply_edition)
                else:
                    self.loadsheet_review = service.latest_received or service.received
                    self.go('LOADSHEET REVIEW')
            elif code == 9 and service.editions:
                self.go('PAC EDITIONS')
            elif code == 10 and service.status == 'REQUESTED':
                service.fail()
        elif self.screen == 'LOADSHEET SEND':
            if code == 7:
                confirmed = self.loadsheet_confirm == (service.epoch, self.link.transmission_context) and self.can_request_loadsheet()
                self.back()
                self.notice = service.submit(self.link) if confirmed else 'REVIEW REQUEST AGAIN'
        elif code == 11 and self.page == len(self.loadsheet_pages())-1:
            if service.confirm(self.loadsheet_review):
                if self.loadsheet_review.get('unread'):
                    self.loadsheet_review['unread'] = False
                    self.link.save()
                self.notice = 'LOADSHEET RECEIVED'
            else:
                self.notice = 'CHECK CURRENT REPLY'

    def draft_data(self, screen):
        return self.recipients[screen], '\n'.join(line for line in self.drafts[screen] if line.strip())

    def send_draft(self, screen, data):
        draft = self.drafts[screen]
        sent_lines = draft.copy()

        def accepted():
            if self.drafts[screen] is draft and draft == sent_lines:
                self.drafts[screen] = [''] * 5
                if self.screen == 'EDITOR' and self.editor_parent == screen and self.edit_lines == sent_lines:
                    self.edit_lines = [''] * 5
            if self.screen == screen and not self.scratch:
                self.notice = 'TELEX RELAYED' if self.link.mode == 'live' else 'OFFLINE TELEX SENT'

        category = 'acars' if screen == 'TELEX' else 'aoc'
        self.notice = self.link.submit_telex(*data, category, accepted)

    def message_template(self, screen):
        key = {'TELEX': 'telex', 'OPS COMMS': 'operations', 'MX COMMS': 'maintenance',
               'DISPATCH': 'dispatch'}.get(screen)
        return self.airline.templates.get(key, '') if self.airline else ''

    def render(self):
        if self.mode==1: return self.atc.render(self)
        if self.screen == 'SYSTEM MENU':
            return render_menu(self.presentation).encode()
        if self.screen in CONFIG_SCREENS:
            return self.config.render(self).encode()
        frame=Frame()
        put,pair,center,heading=frame.put,frame.pair,frame.center,frame.heading
        def val(name,width): return self.fields[name] or '-'*width
        def label(row,left='',right=''): pair(row,left,right,1)
        def footer(left='<RETURN',right=''):
            # UTC shown on render only; no invented VHF frequency.
            utc = datetime.now(timezone.utc).strftime('%H:%MZ')
            # Reserve 6R for FMC COMM status without losing UTC or MSG*.
            row = 9 if s == 'HOME' and aoc.home_link_status else 11
            if offline_link(self.link):
                local_native = (self.screen == FLIGHT_LOG and self.flight_log
                                and self.flight_log.telemetry.snapshot().simulator == 'X-PLANE 12')
                pair(row, 'ACARS OFFLINE' if local_native else 'OFFLINE FIXTURE', utc, 1)
            else:
                center(row, utc, 1)
            pair(row+1,left,right)
        s=self.screen
        aoc = self.presentation.aoc
        menu = aoc.menus.get(self.aoc_menu_page())
        heading(self.presentation.aoc.headings.get(s,'ACARS '+s))
        pending='MSG*' if self.unread() else ''
        if s == 'DETAIL':
            footer(right='REPLY>' if not self.link.busy and self.reply_address() else '')
        elif s == 'TELEX REPLACE':
            footer('<CANCEL')
        else:
            footer('' if s in ('HOME','ATC HOME') else '<RETURN',
                   pending if s not in ('EDITOR','INBOX','OUTBOX','STATUS') else '')
        if s in PAC_SCREENS:
            self.pac_pages.render(self, frame)
        elif s == 'LOADSHEET':
            service = self.link.loadsheet
            heading('LOADSHEET STATUS' if service.structured else 'ACARS LOADSHEET')
            label(1, ' LOAD CONTROL')
            request = 'REQUEST>' if self.can_request_loadsheet() else ''
            pair(2, service.profile.load_control, request)
            label(3, ' STATE')
            if service.structured:
                state = 'REPLY RECEIVED' if service.status == 'NO PAC FLIGHT FOUND' else service.status
                pair(4, state, 'REPLY>' if service.latest_received else '')
            else:
                pair(4, service.status, 'REVIEW>' if service.latest_received or service.received else '')
            if service.structured:
                pair(6, '', 'EDITIONS>' if service.editions else '')
                put(7, service.reply_status, size=1)
                valid = service.latest_valid(self.fields, self.pac_pages.ofp(self))
                if valid:
                    put(10, f'LATEST VALID E{valid.result.sheet.edition}', size=1)
                if service.accepted:
                    put(9, f'ACCEPTED EDNO {service.accepted.result.sheet.edition}', size=1)
            elif service.candidate and not service.received:
                put(6, 'RAW REPLY AVAILABLE', size=1)
            if service.status == 'REQUESTED':
                pair(8, '', 'END WAIT>')
        elif s == 'LOADSHEET SEND':
            service = self.link.loadsheet
            heading('ACARS LOADSHEET SEND')
            label(1, ' RECIPIENT')
            pair(2, service.profile.load_control, 'CONFIRM>' if self.loadsheet_confirm == (service.epoch, self.link.transmission_context) and self.can_request_loadsheet() else '')
            label(3, ' REQUEST TEXT')
            request = service.profile.loadsheet_request
            for row, start in enumerate(range(0, len(request), COLS), 4):
                put(row, request[start:start + COLS])
        elif s == 'LOADSHEET REVIEW':
            pages = self.loadsheet_pages()
            self.page = min(self.page, len(pages)-1)
            heading('ACARS LOADSHEET', f'{self.page+1}/{len(pages)}')
            for row,line in enumerate(pages[self.page], 2): put(row,line)
            service = self.link.loadsheet
            if (self.page == len(pages)-1 and service.can_confirm_raw(self.loadsheet_review)):
                pair(10, '', 'MARK RECEIVED>')
        elif self.flight_pages and s in FLIGHT_SCREENS:
            self.flight_pages.render(self,frame)
        elif menu is not None:
            if s == 'HOME' and len(aoc.home_pages) > 1:
                heading(aoc.headings[s], f'{self.page+1}/{len(aoc.home_pages)}')
            for i in range(1,6):
                l=menu.get(i); r=menu.get(i+6)
                left_inop = l and l[1] in aoc.unavailable
                right_inop = r and r[1] in aoc.unavailable
                if left_inop or right_inop:
                    label(2*i-1, 'INOP' if left_inop else '', 'INOP' if right_inop else '')
                pair(2*i, ('' if left_inop else '<')+l[0] if l else '',
                     r[0]+('' if right_inop else '>') if r else '')
            if s == 'HOME' and aoc.home_link_status:
                label(11, '', 'DATA LINK')
                pair(12, '', self.link.status[:COLS])
            if s == 'PREFLIGHT' and getattr(self.link, 'loadsheet', None):
                put(8, '<LOADSHEET')
            if s == 'COMMS' and 'DISPATCH' in self.drafts:
                pair(2, 'IN RANGE', 'DISPATCH>')
            if s == 'ATS':
                center(8, 'CPDLC VIA MENU ATC', 1)
        elif s=='INIT':
            heading('ACARS INIT FLIGHT',f'{self.page+1}/2')
            if self.page==0:
                label(1,' FLT','DATE '); pair(2,val('flight',8),'--')
                label(3,' ORIGIN','DEST '); pair(4,val('origin',4),val('destination',4))
                label(5,' SCH OUT','SCH IN '); pair(6,'--:--','--:--')
                label(7,' BLOCK','ETE '); pair(8,'--:--','--:--')
                label(9,' MANUAL ENTRY','REQ FUEL '); pair(10,'','--.-')
                # Link setup is reachable via the main ACARS/operations menu.
            else:
                label(1,' PIC','SIC '); pair(2,'[      ]','[      ]')
                label(3,' ACM1','ACM2 '); pair(4,'[      ]','[      ]')
                label(5,' RFO1','RFO2 '); pair(6,'[      ]','[      ]')
                center(9,'CREW DATA UNAVAILABLE',1)
        elif s=='STATUS':
            label(1,' CALLSIGN'); pair(2,val('flight',8))
            label(3,' LINK STATE'); pair(4,getattr(self.link, 'config_error', '') or self.link.status)
            label(5,' ROUTE'); pair(6,val('origin',4)+'-'+val('destination',4))
            action, _ = self.link_action()
            if action:
                pair(10, '', action.upper() + '*')
        elif s == 'ATIS':
            self.atis.render(self, frame)
        elif s == ATIS_STATIONS:
            self.atis.render_stations(self, frame)
        elif s in ('METAR','TAF'):
            product = s.lower()
            airport = self.fields[product] or self.fields['origin']
            source = self.weather_source(product)
            label(1, ' ARPT ICAO')
            put(2, airport or '[    ]')
            if source != 'legacy':
                label(3, ' WX SOURCE', source.upper())
            if self.weather_ready(product) and ICAO(airport):
                pair(10, '', 'SEND*')
            elif source == 'legacy' and not self.link.active:
                center(9, 'CONNECT LINK FIRST', 1)
            elif source == 'beyondatc' and not CALL.fullmatch(self.fields['flight']):
                center(9, 'ENTER CALLSIGN IN INIT', 1)
        elif s in self.drafts:
            entries = self.recent_addresses() if s == 'TELEX' else ()
            index = self.recent_index(entries) if entries else -1
            position = f'RECENT {index + 1 if index >= 0 else "-"}/{len(entries)}' if entries else ''
            label(1, ' RECVR CLSGN', position)
            pair(2, self.recipients[s] or '[        ]', 'NEXT>' if entries else '')
            pair(4,'<TEMPLATE' if self.message_template(s) and not any(self.drafts[s]) else '', 'ENTR TXT>')
            for i,line in enumerate(self.drafts[s]): put(5+i,line)
            data = self.draft_data(s)
            if not getattr(self.link, 'company_enabled', True):
                center(10, 'AOC DISABLED', 1)
            elif self.link.transmission_context and all(data):
                prompt = 'CONFIRM*' if self.confirm == (data, self.link.transmission_context) else 'SEND*'
                pair(10, '', prompt)
        elif s == 'TELEX REPLACE':
            label(3, 'DRAFT TO')
            put(4, self.recipients['TELEX'] or '[        ]')
            label(5, 'REPLY TO')
            put(6, self.reply_address())
            center(8, 'REPLACE UNSENT TEXT?', 1)
            if not self.link.busy and self.reply_address():
                pair(10, '', 'REPLACE>')
        elif s=='EDITOR':
            heading('ACARS MSG ENTRY',f'{self.page+1}/2')
            for i,idx in enumerate(range(4) if self.page==0 else (4,)):
                put(2+2*i,self.edit_lines[idx] or '['+' '*22+']')
            pair(10,'','ENTER*')
        elif s in ('INBOX','OUTBOX'):
            items=self.list_items(); count=max(1,(len(items)+4)//5); self.page=min(self.page,count-1)
            heading(self.presentation.aoc.headings[s],f'{self.page+1}/{count}')
            time_column = 10
            label(1, 'TYPE', 'STATUS')
            put(1, 'UTC', at=time_column, size=1)
            self.list_snapshot=items[5*self.page:5*self.page+5]
            for i,m in enumerate(self.list_snapshot):
                stamp=m['utc']; stamp=stamp[:2]+':'+stamp[2:4] if re.fullmatch(r'\d{4}Z',stamp) else stamp[:5]
                row = 2 + 2*i
                put(row, self.category(m)[:time_column-1])
                put(row, stamp, at=time_column)
                pair(row, '', 'SENT>' if s=='OUTBOX' else 'NEW>' if m.get('unread') else 'OLD>')
            if not items: center(6,'NO MESSAGES')
        elif s=='DETAIL':
            pages=self.message_pages(); heading(self.presentation.aoc.headings[s],f'{self.detail+1}/{len(pages)}')
            m = self.selected
            body_row = 3
            if m and (not m.get('va_booking') or m in self.pac_messages()):
                stamp = str(m.get('utc') or '')[:6]
                if re.fullmatch(r'\d{4}Z', stamp):
                    stamp = f'{stamp[:2]}:{stamp[2:]}'
                review_state = 'VIEWED' if m.get('reviewed') else 'OPENED'
                label(1, f'{stamp} {self.category(m)}', review_state)
                if self.weather_category(m):
                    body_row = 2
                elif m.get('va_booking'):
                    pair(2, m['provenance'], m['peer'][:11])
                else:
                    put(2, m.get('peer', ''))
            self.detail = min(self.detail, len(pages) - 1)
            for i,line in enumerate(pages[self.detail],body_row): put(i,line)
        elif s=='LOGON':
            label(1,' FLT'); pair(2,val('flight',8)); label(3,' ATS UNIT'); pair(4,val('station',4)); center(8,'CPDLC NOT AVAILABLE',1)
        elif s == FLIGHT_LOG and self.flight_log:
            self.flight_log.render(self, frame)
            put(13, self.notice or self.scratch, color='a' if self.notice else 'g')
            return frame.encode()
        elif s == FLIGHT_LOG:
            label(1,' FLT NO'); pair(2,val('flight',8))
            for i,k in enumerate(('OUT','OFF','ON','IN'),2): label(2*i-1,k+' TIME',k+' FUEL'); pair(2*i,'--:--Z','--.-')
        else:
            center(6,'NOT IMPLEMENTED',1); center(8,'SIMULATION ONLY',1)
        # Transient alerts belong in the scratchpad. Preserve entry underneath.
        notice = self.notice if self.notice != 'LINK BUSY' or self.link.busy else ''
        notice, color = notice or link_notice(self.link.error), 'a'
        if s == 'ATIS' and not notice:
            weather_notice = self.atis.notification(self)
            if weather_notice:
                notice, color = weather_notice
            elif not self.link.active and not self.scratch:
                notice = 'CONNECT LINK FIRST'
        if not notice and self.link.busy:
            notice = 'LINK BUSY'
        put(13, notice or self.scratch, color=color if notice else 'g')
        return frame.encode()
