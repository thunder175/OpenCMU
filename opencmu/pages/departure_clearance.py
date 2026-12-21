"""Shared departure-clearance review controls."""
import re

from ..services.departure_clearance import DepartureRequest

PDC = 'DEPARTURE CLEARANCE'
PDC_VERIFY = 'VERIFY PDC'
SCREENS = (PDC, PDC_VERIFY)


class DeparturePages:
    def __init__(self):
        self.aircraft = self.stand = self.atis = ''
        self.draft = None
        self.rendered = None

    def enter(self, c, pages):
        plan = c.flight_pages.adopted if c.flight_pages else None
        self.aircraft = plan.get('aircraft') if plan else ''
        stand = plan.get('stand') if plan else ''
        self.stand = stand if re.fullmatch('[A-Z0-9-]{1,8}', stand) else ''
        self.atis = ''
        pages.go(PDC)

    def request(self, c):
        return DepartureRequest(c.fields['flight'], c.fields['origin'], c.fields['destination'],
                                self.aircraft, self.stand, self.atis)

    def key(self, c, pages, code):
        svc = pages.service
        if pages.screen == PDC_VERIFY:
            if code == 6:
                self.rendered = None
                pages.go(PDC)
            elif code == 11 and self.rendered == self.draft == self.request(c) and not c.scratch:
                self.rendered = None
                if svc.start_pdc(self.draft):
                    pages.go(PDC)
                else:
                    c.notice = 'CHECK CLEARANCE / LINK'
            return
        if code == 6:
            pages.go('LOGON')
        elif code == 1:
            self.aircraft = c.transfer(self.aircraft, str.isalnum, 4)
        elif code == 2:
            self.stand = c.transfer(self.stand, lambda text: text.replace('-', '').isalnum(), 8)
        elif code == 3:
            self.atis = c.transfer(self.atis, str.isalpha, 1)
        elif code == 7 and svc.pdc and svc.pdc.message:
            pages.open(svc.pdc.message)
        elif code == 10:
            svc.clearance_to_voice()
        elif code == 11 and svc.can_start_pdc(self.request(c)) and not c.scratch:
            self.draft = self.request(c)
            self.rendered = None
            pages.go(PDC_VERIFY)
        elif code == 11:
            c.notice = 'CHECK FIELDS / LINK'

    def render(self, c, pages, frame):
        svc = pages.service
        request = self.request(c)
        frame.heading(pages.screen)
        if pages.screen == PDC_VERIFY:
            self.rendered = None
            draft = self.draft
            frame.pair(2, draft.flight, draft.aircraft)
            frame.pair(4, 'FROM ' + draft.origin, 'TO ' + draft.destination)
            frame.pair(6, 'STAND ' + (draft.stand or '--'), 'ATIS ' + draft.atis)
            if draft == request and svc.can_start_pdc(draft) and not c.scratch:
                self.rendered = draft
                frame.pair(10, '', 'SEND>')
            frame.pair(12, '<CANCEL')
            return
        frame.pair(1, 'AIRCRAFT', 'FLT ' + request.flight, size=1)
        frame.pair(2, '<' + (self.aircraft or '----'),
                   'CLEARANCE>' if svc.pdc and svc.pdc.message else '')
        frame.pair(3, 'STAND', f'{request.origin or "----"}-{request.destination or "----"}', size=1)
        frame.pair(4, '<' + (self.stand or '----'))
        frame.put(5, 'ATIS LETTER', size=1)
        frame.pair(6, '<' + (self.atis or '-'))
        if svc.pdc:
            frame.center(7, svc.pdc.status, size=1)
            if svc.pdc.pending and not (svc.link.busy or svc.inflight):
                frame.pair(8, '', 'USE VOICE>')
        if svc.can_start_pdc(request) and not c.scratch:
            frame.pair(10, '', 'REVIEW>')
        frame.pair(12, '<ATC LOGON')
