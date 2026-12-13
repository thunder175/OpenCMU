"""Authorized cumulative OOOI reporting over the existing Hoppie worker."""
import asyncio
from dataclasses import dataclass

from .airline import station
from .hoppie import CALL, STOP_REASONS, ProtocolError, TransmissionCancelled
from .oooi import EVENTS, Phase, utc_text


@dataclass(frozen=True, slots=True)
class Policy:
    recipient: str
    triggers: tuple[str, ...]
    format: str

    @classmethod
    def load(cls, airline):
        config = airline.get('progress') if isinstance(airline, dict) else None
        if not isinstance(config, dict):
            return None
        recipient = station(config.get('recipient'))
        triggers = config.get('triggers', ['OFF', 'IN'])
        layout = config.get('format', 'lines')
        if (recipient and layout in ('lines', 'compact') and isinstance(triggers, list)
                and triggers and all(trigger in EVENTS for trigger in triggers)):
            return cls(recipient, tuple(name for name in EVENTS if name in triggers), layout)

    def packet(self, record, name):
        events = prefix(record, name)
        head = f'{record.flight} {record.origin}-{record.destination}'
        fields = [f'{key} {utc_text(event.at)}' for key, event in events]
        separator = '\n' if self.format == 'lines' else ' '
        return separator.join((head, *fields))


def prefix(record, name):
    return tuple((key, record.events[key]) for key in EVENTS[:EVENTS.index(name) + 1] if key in record.events)


class Progress:
    def __init__(self, link, lifecycle, store, policy, authorization):
        self.link, self.lifecycle, self.store, self.policy = link, lifecycle, store, policy
        self.authorization = authorization if isinstance(authorization, str) else ''
        self.permission_epoch = object()
        record = lifecycle.record
        self.identifier = record.identifier if record else None
        self.seen = set(record.events) if record else set()
        self.pending = {}

    @property
    def authorized(self):
        return bool(self.policy and self.authorization == self.policy.recipient)

    def authorize(self, recipient):
        self.authorization = recipient
        self.permission_epoch = object()
        record = self.lifecycle.record
        if record:
            self.lifecycle.record_changed()

    def cancel_pending(self):
        record = self.lifecycle.record
        if record is None or 'PENDING' not in record.reports.values():
            raise ValueError('NO PENDING REPORTS')
        # An in-flight transmission retains its own outcome.
        for name in tuple(self.pending):
            if record.reports.get(name) == 'PENDING':
                record.reports[name] = 'CANCELLED'
                self.pending.pop(name)
                self.link.journal_event('aoc', 'progress_outcome', flight=record.flight,
                                        facility=record.report_recipient, component=name, outcome='CANCELLED')
        self.lifecycle.record_changed()

    def consider(self, record):
        if record.identifier != self.identifier:
            self.identifier = record.identifier
            self.seen.clear()
            self.pending.clear()
        if not self.policy:
            return
        for name in self.policy.triggers:
            if name == 'ON' and 'IN' not in record.events:
                continue
            event = record.events.get(name)
            if event and name not in self.seen:
                self.seen.add(name)
                eligible = (event.method == 'AUTO' and len(prefix(record, name)) == EVENTS.index(name) + 1
                            and self.authorized and self.link.mode == 'live'
                            and not record.ofp_mismatch and record.report_recipient in ('', self.policy.recipient)
                            and CALL.fullmatch(record.flight) and self.policy.recipient != record.flight
                            and self.store is not None and self.store.owner is not None)
                record.reports[name] = 'PENDING' if eligible else 'INHIBITED' if record.ofp_mismatch else 'SUPPRESSED'
                if eligible:
                    record.report_recipient = self.policy.recipient
                    self.pending[name] = prefix(record, name)
        for name, events in tuple(self.pending.items()):
            if (not self.authorized or record.ofp_mismatch or record.phase == Phase.CLOSED
                    or prefix(record, name) != events):
                record.reports[name] = 'INHIBITED' if record.ofp_mismatch else 'SUPPRESSED'
                self.pending.pop(name)

    def offer(self):
        link, record = self.link, self.lifecycle.record
        if (not record or not self.pending or link.busy or link.mode != 'live' or not self.authorized
                or record.ofp_mismatch or record.report_recipient != self.policy.recipient
                or self.store.status != 'ACTIVE' or link.active != record.flight
                or link.status not in ('LINK READY', 'CONNECTED')):
            return
        name = next(iter(self.pending))
        context = link.connection_epoch, link.active, link.mode
        link.submit('progress', record, name, context, self.permission_epoch)

    async def send(self, record, name, context, permission):
        link, policy = self.link, self.policy
        events = self.pending.get(name)

        def current():
            return (self.lifecycle.record is record and self.authorized
                    and self.permission_epoch is permission
                    and record.report_recipient == policy.recipient and link.active == record.flight
                    and link.request_is_current(context)
                    and link.status in ('LINK READY', 'CONNECTED')
                    and not record.ofp_mismatch and record.phase != Phase.CLOSED and prefix(record, name) == events)

        if events is None or record.reports.get(name) != 'PENDING' or not current():
            return
        self.pending.pop(name)
        record.reports[name] = 'SENDING'
        self.lifecycle.record_changed()
        outcome = 'UNCERTAIN'
        try:
            # A crash during dispatch leaves a durable SENDING marker, recovered as UNCERTAIN.
            if not await self.store.flush() or not current():
                outcome = 'INHIBITED' if record.ofp_mismatch else 'SUPPRESSED'
                return
            packet = policy.packet(record, name)
            await link.request('progress', policy.recipient, packet, guard=current)
            outcome = 'RELAYED'
            link.record('TX', policy.recipient, 'PROGRESS', packet, subsystem='aoc')
        except TransmissionCancelled:
            outcome = 'INHIBITED' if record.ofp_mismatch else 'SUPPRESSED'
        except ProtocolError as error:
            if str(error) in STOP_REASONS or str(error) == 'SERVER REJECTED':
                outcome = 'REJECTED'
            raise
        except asyncio.CancelledError:
            raise
        finally:
            record.reports[name] = outcome
            link.journal_event('aoc', 'progress_outcome', flight=record.flight, facility=policy.recipient,
                               direction='TX', component=name, outcome=outcome)
            if self.lifecycle.record is record:
                self.lifecycle.record_changed()
