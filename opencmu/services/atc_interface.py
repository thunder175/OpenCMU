"""Common ATC operations used by CDU pages."""
from typing import Protocol
from dataclasses import dataclass
from .structured_atc import RequestDraft

@dataclass
class Message:
    ident: int
    direction: str
    body: str
    utc: str
    status: str = 'OPEN'
    unread: bool = True
    response_required: bool = True
    flight: str = ''
    session: int = 0
    date: str = ''
    request_ref: int | None = None

class ATCService(Protocol):
    active: bool
    station: str
    flight: str
    messages: list[Message]
    archive: list[Message]
    session_id: int
    @property
    def request_ready(self) -> bool: ...
    def prepare_request(self, kind: str, entry: str) -> RequestDraft | None: ...
    def submit_request(self, draft: RequestDraft | None) -> bool: ...
    def cancel_request(self, draft: RequestDraft) -> None: ...
    def connect(self, station: str, flight: str) -> bool: ...
    def disconnect(self) -> bool | None: ...
    def inject(self, scenario: str = 'basic') -> bool: ...
    def request(self, text: str) -> bool: ...
    def respond(self, msg: Message, response: str) -> bool: ...
    def mark_read(self, msg: Message) -> None: ...
    @property
    def unread(self) -> list[Message]: ...
    @property
    def pending(self) -> list[Message]: ...
