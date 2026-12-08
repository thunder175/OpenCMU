# Local communications journal

The communications journal keeps engineering evidence for OpenCMU simulation sessions. The MobiFlight captain runtime and Live Simulation SoftCDU write to the same application-data `logs` directory. On Windows that is `%LOCALAPPDATA%\OpenCMU\logs`. The secondary display, configuration terminal and Development Lab do not take ownership. In **CONFIG → DIAGNOSTICS**, turn **DIAGNOSTIC MODE** on, open **DETAILS**, and page to **COMMS JOURNAL** for status and counters.

## Ownership and retention

One runtime holds an operating-system lock on `.comms.lock` for the duration of the journal session. A competing runtime reports **IN USE** and continues with its normal communications and CDU functions. The operating system releases the lock after process exit, including abnormal exits. On startup, the owner replaces `comms_previous.jsonl` with `comms_current.jsonl` using an atomic rename in the same directory, then opens a fresh current journal. If the rename fails, both existing files are preserved. If there is no current journal, the previous file is retained. Page navigation and hardware reconnection leave ownership and rotation to the same Link runtime.

- Each normal journal file is limited to **1 MiB (1,048,576 bytes)**. The combined maximum is **2 MiB (2,097,152 bytes)** across the current and previous files.
- Once the next complete record would cross the current file cap, the writer stops for the run and reports **FILE LIMIT**. It keeps both files and retains ownership for that runtime. For files modified outside OpenCMU, an oversized file is preserved and journaling is disabled.
- Pending serialized records, including the in-flight batch, are limited to **64 KiB (65,536 bytes)**. New events are discarded if the queue is full. A small part of the budget is reserved for the shutdown marker. Limits are internal constants.
- A single event-driven writer drains batches of roughly 16 KiB. A pending batch below that target is held for up to 250 ms under normal operation. The writer opens each journal once and relies on OS caching. On clean shutdown the owner queues a marker and allows up to 500 ms for a best-effort flush. A stall, write failure, crash or file cap can prevent the marker from reaching disk. A sudden process exit can lose pending records, and a power loss can also lose OS-buffered data.
- **WRITE FAILED** reports a filesystem error. There are no tight retries. The counters show pending and peak bytes, discarded queued events, and write failures. Normal communications continue using the active in-memory state.

An incomplete final line can be skipped while retaining the earlier complete lines. Previous journal data stays diagnostic throughout startup, review and recovery. OpenCMU never uses it to restore an old session, reactivate a dialogue, repopulate a CDU page or repeat a transmission.

## JSONL format

Each complete UTF-8 line is a JSON object. Version 1 always includes `v`, `utc` (ISO 8601 UTC), `subsystem` and `event`. Optional context is typed and allowlisted.

| Fields | Meaning |
| --- | --- |
| `session`, `message_id` | Numeric local CPDLC session and message identifiers when available |
| `flight`, `facility`, `target`, `direction` | Simulation flight, peer, next authority and RX/TX direction when applicable |
| `min`, `mrn` | Numeric Hoppie wire identifiers for known packets |
| `body` | Bounded message text. Up to 2,048 UTF-8 bytes after redaction |
| `component`, `previous`, `outcome` | Subsystem context and state changes |
| `error` | A fixed diagnostic code or `UNCLASSIFIED ERROR` |

The journal records runtime startup and shutdown, link changes and failures, ACARS/AOC messages, CPDLC messages and review, handoff, service and session changes, delivery uncertainty, significant correlation failures, and hardware integration transitions. Routine successful polls, heartbeat updates, display redraws and time-series telemetry are excluded. Identical diagnostic errors are limited to once per minute per retained error category.

## Privacy

The files are local, excluded from the repository and deployment ZIP, and never uploaded automatically. They can still contain flight identifiers, facility identifiers and private simulation messages. The writer excludes credential fields and raw exceptions, masks the current Hoppie code, and drops text recognized as authentication-bearing or containing a URL.

For a support request, copy only the relevant complete lines into a separate local file. Inspect every line and replace private callsigns, facilities, message text and identifying data with representative placeholders. Leave the original journal on your machine. Automated export and sanitization are deferred.

The v0.9.5 endurance milestone will revisit long-duration duty cycles, retention and recovery after replay capacity is reached. [Offline measurements](V089_ASSESSMENT.md)
