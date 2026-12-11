# OpenCMU 0.9.1c Alpha assessment

The release is based on draft PR #28 at `cd14a63`. The 0.9.1b source and archive remain the rollback baseline.

| Change | Implementation and verification |
| --- | --- |
| Reply from a received TELEX | MSG REVIEW offers REPLY at 6R for eligible aircraft and company messages, including previously viewed messages. The empty compose form uses the sender's address. A replacement confirmation protects unsent text, and RETURN restores the original message and page. An active worker inhibits starting or confirming a replacement. |
| Cycle recent recipients | AIR-TO-AIR shows a RECENT position and the existing ASCII-style NEXT prompt at 1R. The selection wraps, preserves text and scratchpad, and requires a fresh SEND confirmation. The current recipient determines the next selection, including after manual entry. |
| Keep local history | Confirmed outbound TELEX updates five normalized addresses in the private profile. Loadsheets, weather requests, CPDLC and automated progress use separate actions. A bounded read, short profile lock and atomic write handle missing files, malformed data and concurrent writers. A write error keeps the accepted recipient available in memory and leaves the relay result intact. Development Lab can use an in-memory fixture history. |
| Preserve established operations | The Hoppie protocol, pacing, CPDLC state machine, OOOI and cockpit scripts are unchanged from 0.9.1b. Mocked exchanges exercise reply and the recent selector in the SoftCDU and the captain runtime, including an active CPDLC session. |

Message review excludes weather, identifiable systems, CPDLC and loadsheets. Newly received load-control replies are marked in local message history. For legacy unclassified TELEX from the configured load-control station the reply action is conservatively inhibited. A historical free-text message from a former load-control station may be indistinguishable from ordinary company mail if it lacks a recognizable header.

History storage contains callsigns only. A damaged or oversized recipient file starts with an empty list and can be rebuilt by successful sends. Saved recipients appear on the next launch. An already running second terminal refreshes its in-memory list on its next successful send.

Local verification covered 331 Python tests, 14 offline Tk scenarios, the Lua router and watchdog mock, and a 24-column audit of all 220 atlas frames. Package tests covered first launch from a clean extraction path containing spaces and reuse of an existing private profile on upgrade. All automated datalink traffic used fixtures.

## Remaining acceptance

- During the event, confirm a live two-way TELEX, reply to a viewed message, draft cancellation and recent selection on the physical FF757/767 PFP-4. Synthetic tests verify logical frames and routing. They cannot verify physical inputs or actual receipt.
- The earlier open acceptance items remain full hardware OOOI, staffed CPDLC, and dispatch receipt and timestamp interpretation.
- The draft remains available for operator acceptance. Development is frozen pending the December 12 operational test.
