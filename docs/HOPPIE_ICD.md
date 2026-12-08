# Hoppie simulation interface

OpenCMU uses Hoppie for flight simulation datalink. The relay carries messages independently of the aircraft simulation, through a single serialized worker shared by ACARS, Hoppie weather and CPDLC.

## Documented relay behavior

- The Hoppie technical reference describes the `connect.html` interface and the `logon`, `from`, `to`, `type` and `packet` fields. The logon code is private. `ping` checks the link without registering the station online. `poll` retrieves waiting messages. The queue can retain messages for up to 24 hours, depending on traffic volume. [Hoppie technical reference](https://www.hoppie.nl/acars/system/tech.html)
- Hoppie recommends starting aircraft polls after an indication of crew readiness, randomizing polls between 45 and 75 seconds, and using a 15-second HTTP(S) timeout. After a poll timeout it advises waiting for the normal interval before trying again. Hoppie discourages bursts and routine use of `peek`. [Hoppie technical reference](https://www.hoppie.nl/acars/system/tech.html)
- A callsign can be held by only one logon code in the same network. Hoppie documents a 100-second lock renewed by requests other than `peek` and `ping`, and the error text `callsign already in use`. A successful ping therefore cannot establish that a callsign is available. [Hoppie technical reference](https://www.hoppie.nl/acars/system/tech.html)

## Corroborated implementation evidence

- The VATSIM Italy proxy uses HTTPS form POST fields, a 15-second client timeout, and a poll envelope of `ok {SENDER type {payload}}` repeated for each message. It parses `/data2/MIN/MRN/RA/text` as an opaque text payload after the header fields. A non-success relay response is separate from the contents of a CPDLC message. [VATSIM Italy proxy at 64cf4c3](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/hoppie.go)
- EasyCPDLC Modernized independently sends the same form fields. Its CPDLC reply uses a fresh message identification number (MIN), the received MIN as the message reference number (MRN), and response attribute `N`. Its logoff uses a blank MRN with `N`. Its WU, R and AN choices corroborate the reply families used by OpenCMU. [EasyCPDLC Modernized at 6e6d141](https://github.com/fresH229a/EasyCPDLC-Modernized/blob/6e6d141086cde345717d5c862be77b5cbcd43597/EasyCPDLC/MainForm.cs#L28592-L28609)

## OpenCMU transport policy

- The crew connects explicitly. After a successful ping, each normal poll uses a fresh 45–75-second interval. Requests share one worker and begin at least three seconds apart. The HTTP timeout is 15 seconds.
- The first poll failure keeps the normal delay. Consecutive failures use randomized 90–150, 180–300 and finally 360–600-second intervals. Each further failure uses the capped range. A successful poll restores normal ACARS polling. Existing CPDLC actions invalidated by an interruption still require session reconciliation.
- Explicit credential rejection, missing credentials or callsign conflict stops polling and clears the connection. Other poll errors degrade the link and use backoff. No failed TELEX, loadsheet request, or CPDLC transmission is automatically retransmitted. Relay success confirms submission to Hoppie. Independent peer evidence is needed to confirm receipt or session closure.

## Unverified details

The exact credential rejection phrases, other than the documented callsign conflict, are compatibility cases and may vary by deployment. OpenCMU handles recognized rejection text and HTTP 401. Other HTTP errors can also originate upstream of the relay. The relay documentation and proxy framing do not establish peer-specific station addressing, session management text, or universal support for CPDLC requests. The timing and error tests use local fixtures.
