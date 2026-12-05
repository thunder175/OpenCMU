"""Shared local ATC service contract; no network transport implementation."""
from typing import Protocol
from dataclasses import dataclass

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

class ATCService(Protocol):
    active: bool
    station: str
    flight: str
    messages: list
    archive: list
    storage_error: bool
    def connect(self, station: str, flight: str) -> bool: ...
    def disconnect(self) -> None: ...
    def inject(self, scenario: str = 'basic') -> bool: ...
    def request(self, text: str) -> bool: ...
    def respond(self, msg: Message, response: str) -> bool: ...
    def mark_read(self, msg: Message) -> None: ...
    @property
    def unread(self) -> list: ...
    @property
    def pending(self) -> list: ...
