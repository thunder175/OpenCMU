# Boeing local position reports and ADS-C lab

Simulation only. Use Development Lab → Advanced options → Local ATC.
Select Flight telemetry → Cruise from Development before composing.
At ATC LOGON enter DEMO at 1L and a synthetic flight at 2L, start
with 1R and return via 6L. Repeat after restarting in each profile.

## Manual report

Select ATC INDEX 1R POS RPT. This is independent of requested altitude
and speed confirmations at 4R REPORT. Record a voluntary local report
without a prior uplink. No live DM48 or company send exists.

| Row | Left entry | Right entry |
|---|---|---|
| 1 | LAST sequenced fix, e.g. FIX01 | Actual crossing time, e.g. 2359 |
| 2 | Pegasus altitude at LAST, e.g. 340. 747 current pressure level | Current speed, e.g. 250 or .78 |
| 3 | TO active fix, e.g. FIX02 | Crew ETA for TO, e.g. 0010 |
| 4 | NEXT following fix, e.g. FIX03 | Optional destination ETA, e.g. 0300 |
| 5 | Optional ambient °C, e.g. -49 | Optional true wind in degrees/kt, e.g. 250/032 |
| 6 | ATC INDEX, abandon entry | VERIFY when complete and scratchpad clear |

For LAST, TO or NEXT enter a name or an explicit geographic point.
Names use 2–5 ASCII letters or digits starting with a letter. Avoid
N, S, E or W followed by a digit and numeric-leading shorthand. These
are reserved to avoid interpreting partial coordinates as names.
There is no database lookup or validation of route order.

Enter latitude then longitude without spaces. Use two and three degree
digits respectively. Either axis may include two minute digits with an
optional tenth. Use both prefixes (N4730W110) or both suffixes (4730N110W).
Minutes must be below 60. At 90° or 180° only zero minutes are allowed.
Review uses uppercase suffixes and omits redundant zeros, for example
n5200.0w12000 becomes 52N120W. LAST FUEL INOP means that no historical
fuel is recorded. Current fuel is never substituted.

Times are
HHMM optionally suffixed Z. They do not establish dates. Local FL180–450,
100–400 kt or Mach .40–.95 use catalog validators. Temperature range is
−120 to +80, wind 000–360 and 0–400 kt. These are simulator limits.
Dashes indicate missing data. An asterisk marks manual input. DEL then
the LSK removes an override and restores a usable default if available.

The heading reports snapshot health. FRESH describes the stream, individual
fields may still be missing. With no telemetry enter all required fields
manually. VERIFY freezes displayed values for up to 90 seconds. Watch
the remaining seconds beside DEMO. Calculated fields still require a
healthy stream and valid source fields throughout review. New readings
never change the frozen numbers. After expiry or interruption, use 6L
and verify again. See [timing limits](POSITION_DATA_REQUIREMENTS.md#review-timing). Review the flight, DEMO destination and all values. Select 5R RECORD
once to create a local informational downlink. Check ATC LOG at 4L.
6L cancels review and keeps entries. Context changes require starting over.
The existing local history policy applies. No contract is created.

A standalone DEMO needs no flight record. Starting a leg clears the
standalone exercise. IN or incomplete closure ends the exercise even
if the record stays on display. Start a new leg and make a new offer
or report, including when reusing the callsign.

## Periodic demonstration

From INDEX select 5L LOGON/STATUS then 4R ADS LAB or NEXT PAGE. At 1R
OFFER inject a synthetic DEMO request for one report every ten monotonic
seconds. 5R ACCEPT appears with valid position, aircraft, pressure altitude,
UTC and unpaused non-replay telemetry. Check the contract serial, local
state, count and simulator UTC of the last sample. A stationary fixture
can repeat the same UTC. Leave with 6L or PREV PAGE. Reporting continues
off-page. Return after ten seconds and check the count. 5L CANCEL removes
the offer or contract, count and last observation immediately.

Within the same context, interruption suspends reports. Require 5R RESUME
after recovery. Fixture scenario changes create a new telemetry generation
and close the old agreement. Reopen the page. Session end or restart must
leave no contract. Only one periodic demonstration is available. No demand,
event, emergency, company, CPDLC reply or network action is attached.

See [reference deviations](PAGE_FIDELITY.md#095-position-and-ads-c-lab)
and [clearance concepts](OCEANIC_CLEARANCE.md).
