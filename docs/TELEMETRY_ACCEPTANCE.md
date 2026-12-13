# X-Plane 12 telemetry acceptance

Run this checklist on the FlightFactor 757/767 and captain Winwing PFP-4. SoftCDU **Configuration** can perform the same read-only check through the local simulator without a Hoppie connection. Use default X-Plane loopback Web API port 8086 on the computer running OpenCMU. Keep Hoppie disconnected for this check. [Installation and setting](INSTALL.md#read-only-x-plane-telemetry)

1. Start OpenCMU with `telemetry.enabled` set to true and X-Plane shut down. Open **CONFIG → DIAGNOSTICS**, turn **DIAGNOSTIC MODE** on and select **TELEMETRY** at 2R. Check that an unavailable or disconnected provider has no plausible flight values. Start X-Plane 12, load an aircraft and wait for a full baseline.
2. On **AIRCRAFT STATUS**, record X-Plane build, aircraft model and the ICAO and ACF identity shown. Check that a healthy stationary aircraft stays fresh. Compare the identity with DataRefTool if the type or ACF identifier is missing.
3. On **POS / ENVIRONMENT**, compare latitude and longitude, geometric MSL altitude, ground speed, true airspeed and Mach with the native datarefs. Check pressure altitude separately on **FLIGHT PARAMETERS**. Make instrument comparisons at an appropriate stable condition and account for units and the difference between indicated and geometric altitude.
4. Compare ambient OAT, aircraft-local wind-from true direction and speed, and simulator UTC. Use DataRefTool and the simulator state as the references. Include a stable crosswind and real-time, accelerated and separately adjusted simulator UTC. Verify that UTC is displayed as time-of-day.
5. On **AIRCRAFT STATE**, compare contact and brake on the ground and in flight. Verify engines individually off, starting and running. Compare total fuel and gross weight in kg and available flow in kg/h. Record absent or inconsistent individual fields by identifier.
6. Pause, resume, enter replay and exit replay. Check explicit status and recovery. Reposition locally, reload the same aircraft and then load a different type. Check that the previous fuel and position never remain valid across a detected context boundary. Note any same-aircraft reload for which the native clocks and identity were unchanged.
7. Select the native FlightFactor FMC for several minutes. Return to **TELEMETRY** and verify a current sample. Exercise normal native keypad input and the captain display routing. Disconnect and reconnect the display during the run, then repeat.
8. Interrupt the simulator Web API or quit X-Plane, then restart and reload the aircraft. Verify freshness expiry and a new baseline. Keep the ACARS runtime in DEMO and exercise a local message before and after to check independence.
9. In **COMMS JOURNAL**, inspect status and compare a local excerpt to the lifecycle changes. Expect connection, outage, recovery and context evidence. Review the journal locally and share only manually sanitized excerpts. [Journal privacy](COMMS_JOURNAL.md)
10. To report a native-mapping problem, provide the aircraft and simulator build, operating condition, exact native dataref path, observed value or short transition, expected units and contemporaneous cockpit reading. Request a FlightFactor-specific DataRefTool dump only for a demonstrated native gap. Remove personal paths, registrations and flight identifiers before sharing.

### Optional landing and mapping checks

1. In X-Plane, compare the standard read-only telemetry with and without `landing_capture`. Verify mixed available and unavailable names and behavior before loading the first flight. Routine field readings should remain available when one native reference is absent.
2. Enable landing capture and fly an approach below 500 ft AGL. Check **FLIGHT PARAMETERS** for the armed state, raw vertical speed, normal G and sample occupancy. On contact, verify a short post-contact state and occupancy at or below 50. Compare `local_vy` in m/s and `g_nrml` in G to DataRefTool at available update rates. The ordinary CDU page still refreshes at about 1 Hz.
3. Pause, enter replay and change aircraft during an approach. The old observation window should no longer be available. Check resumed telemetry and try an accelerated-time approach to observe the cadence limitation.
4. Check N1/N2 as unavailable on FlightFactor until evidence supports an override. Once the operator supplies verified paths and values, record the ACF path, array indices, observed units and cockpit comparison. With an override, load another aircraft with the same ICAO type and verify that the mapping source changes. [Aircraft definition format](TELEMETRY_ICD.md#aircraft-definitions)

Automated verification uses synthetic Web API responses, Tk and mocked MobiFlight. The checklist remains the operator acceptance for actual aircraft, simulator and PFP-4 behavior. [Mapping matrix and limits](TELEMETRY_ICD.md)

## v0.9.1 gate-to-gate flight and reporting

The operator observed the integrated menu, ACARS **LINK READY**, and fresh
native telemetry on the FlightFactor 767 with the captain Winwing PFP-4.
The same installation showed live KUSA **LOGON ACCEPTED** and controller
service **UNAVAILABLE**. This establishes partial hardware and KUSA logon
acceptance. Full hardware OUT/OFF/ON/IN, a staffed two-way CPDLC exchange,
and live dispatch receipt and timestamp interpretation remain pending.

The earlier acceptance items above remain open for operator verification. Record
aircraft build, X-Plane version, time acceleration, runtime, terminal and
whether optional landing capture was enabled.

1. Compare the configured native engine count and each running flag against
   known FlightFactor 757/767 engine states. Test shutdown, start and
   single-engine taxi. Confirm unused array slots and the APU do not affect IN.
   Check the beacon and parking brake at each meaningful cockpit transition.
2. With Hoppie disconnected, start a leg before pushback and record independent
   simulator UTC references. Verify OUT reflects first qualifying movement,
   OFF and ON reflect first qualified contact transitions, and IN reflects gate
   stop even if shutdown and beacon OFF occur later. Compare event fuel, flight
   and block time. Repeat with landing capture disabled and enabled.
3. Use the native FMC during part of the flight. Change mode, return to Flight
   Log, and compare the PFP-4 and SoftCDU pages with the same scenario. Exercise
   recovery after a telemetry interruption, then verify manual correction and a
   second leg. Review rejected takeoff, go-around or touch-and-go, and a prolonged
   brake-set taxi-in stop while a propulsion engine remains running.
4. Separately verify authorized dispatch reporting with the network and intended
   recipient's approval. Confirm the receiving dispatch system's contents and
   time interpretation for the departure and arrival reports. Compare the
   outgoing Hoppie record with displayed relay state. Repeat with reports disabled
   and confirm local OOOI continues. Record dispatch receipt separately from
   relay acknowledgement. [Network use and reporting](HOPPIE_ICD.md#airline-flight-progress)

## December 12, 2026 group flight

The operator reported extended FF757/PFP-4 operation with native FMC
coexistence, two-way ACARS TELEX, persistent recent recipients, METAR, and
load control connectivity. Staffed CPDLC covered logon, altitude request,
clearance, MIN/MRN correlation, WILCO, dialogue closure, EDGN → EDYB transfer,
controller termination, and logon timeout and recovery. Native telemetry
reconnected automatically. A full automatic OUT/OFF/ON/IN sequence, fuel and
duration calculations, and landing observations were observed.

Full automatic dispatch reporting and completed records across subsequent legs
still need equivalent live acceptance. The cause of earlier missing OOOI events
is unconfirmed. ENO6 was rejected at entry on v0.9.1c. A successful network logon
to ENO6 still needs operator verification.

## v0.9.2a physical acceptance

- On Windows, open graphical maintenance in SoftCDU Configuration. Verify
  both 757/767 rows and package component results. Check that an active
  simulator or MobiFlight process blocks writing. Close both, exercise a
  confirmed repair and backup, restart to check native FMC and OpenCMU
  routing, then close both before testing rollback.
- On the PFP-4, verify the ATC INDEX and the four request page positions.
  Check scratchpad transfer, erase, request review, archive navigation and
  the INOP indications. Verify heading, offset and modifiers offer no send
  action. Use an authorized supported station for any live exchange.
- Complete one leg and manually close a second with events missing. Start a
  third leg and verify both prior records in SoftCDU Flight History. Check
  observed times, source attribution and fuel against the original logs.
- Repeat ground interruption and airborne reconnect tests. Verify existing
  Hoppie pacing, KUSA separation of logon and service, CPDLC isolation and
  native FMC coexistence. Confirm dispatch receipt independently.

## v0.9.3 operator acceptance

- On the existing PFP-4 and FlightFactor 757/767 installation, confirm
  Pegasus startup, native FMC coexistence, unchanged supported ATC and AOC
  key flows, and the CONFIG AIRCRAFT display and restart semantics.
- In SoftCDU, save the 747 preset, close normally and reopen. Verify FMC
  COMM page 1/2 and use NEXT PAGE and PREV PAGE to visit the request page.
  Verify COMPANY AOC, weather, TELEX, SimBrief, load control, ATC review and
  the archive at ATC LOG 6R. Check that unavailable controls stay inert. Compare actual
  aircraft identity, active airline and callsign before and after selection.
- Select and save Pegasus again. Verify fallback and rollback behavior
  without touching aircraft associations or credentials.
- Use the documented 747 reference comparison to review the live ATC
  index and FMC COMM organization. Record physical acceptance separately
  from SoftCDU verification. [747 comparison](747_PROFILE_COMPARISON.md)
