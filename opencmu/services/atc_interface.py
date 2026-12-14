"""Common ATC operations used by CDU pages."""
from typing import Protocol
from dataclasses import dataclass
from .structured_atc import MessageElement, RequestDraft


@dataclass(frozen=True, slots=True)
class RequestCapabilities:
    """Service contracts, independent of connection and session readiness."""
    local_structured: bool = False
    expanded_requests: bool = False
    simulated_remote: bool = False
    protocol_dialogue: bool = False
    expectations: bool = False
    requested_reports: bool = False
    live_transmission: bool = False
    local_oceanic: bool = False

    def allows_fixture(self, element: MessageElement) -> bool:
        if not self.local_structured or element.live:
            return False
        if element.family == 'EXPECT':
            return self.expectations
        if element.family == 'REPORT':
            return self.requested_reports
        return self.expanded_requests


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
    capabilities: RequestCapabilities
    active: bool
    station: str
    flight: str
    messages: list[Message]
    archive: list[Message]
    session_id: int
    @property
    def request_ready(self) -> bool: ...
    def prepare_request(self, kind: str, entry: str) -> RequestDraft | None: ...
    def can_submit_request(self, draft: RequestDraft | None) -> bool: ...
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
