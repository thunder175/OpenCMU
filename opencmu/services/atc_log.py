"""Shared ATC session identity and message bookkeeping."""
from datetime import datetime, timezone

from .atc_interface import Message


class ATCLog:
    def __init__(self):
        self.station = ''
        self.flight = ''
        self.active = False
        self.messages = []
        self.archive = []
        self.next_id = 1
        self.session_id = 0
        self._request_draft = None

    def save(self):
        """Persist records when the service supports local history."""

    def record(self, direction, body, *, status='OPEN', unread=True, response_required=True, save=True, request_ref=None):
        now = datetime.now(timezone.utc)
        m = Message(self.next_id,direction,body,now.strftime('%H%MZ'),status,unread,response_required,self.flight,self.session_id,now.strftime('%Y-%m-%d'),request_ref)
        self.next_id += 1; self.messages.append(m)
        if save: self.save()
        return m

    def close_log(self, *, clear_unread=True):
        self.active = False
        for m in self.messages:
            if m.status in ('OPEN','STANDBY','PENDING'): m.status='CLOSED'
            if clear_unread:
                m.unread = False
        self._request_draft = None
        self.save()

    def cancel_request(self, draft):
        if draft is self._request_draft:
            self._request_draft = None

    def mark_read(self,msg):
        if msg.unread and any(m is msg for m in self.messages):
            msg.unread=False; self.save()

    @property
    def unread(self): return [m for m in self.messages if m.unread]
