# Boeing CDU concepts for scope review

No new keys are active. [Reference inventory](REFERENCE_MANIFEST.md).
Compared rendered D6-30151-400 5.33.31 and .42 and D632T001-56GEFF Rev 24
5.45.4 and .30 with accompanying descriptions through .33/.44 and .6/.32
respectively. Recheck against the installed 757 and Honeywell §17 before
claiming Pegasus fidelity. The 767 installation is a working comparison.

## Proposed navigation

| Route | Proposal and limits |
|---|---|
| ATC INDEX 1R → POS RPT | Both live layouts reserve this position as INOP. Use free 1R only in an explicitly enabled local fixture. Preserve Pegasus 1L archive and 747 archive under LOG |
| Requested report → POS RPT | Keep existing Local ATC 4R REPORT and due count. Carry original request identity through review. Reading the uplink cannot discharge it |
| ATC INDEX 4R → CLRNC | Live position remains inactive. Local 4R is occupied. Exercise any future regional scenario through TEST CASES without shadowing REPORT |
| ATC INDEX 5L → LOGON/STATUS | 747 5.33.31–33 shows ADS at 5L on status and emergency at 5R. 767 5.45.4–6 separates ADS from first-page logon. Preserve authority and link information. Prototype a separately labelled local status view via NEXT/PREV only in the lab |
| 747 FMC COMM 1/2 → POS REPORT | Keep unavailable. Company reporting requires its own data and authorization. Never redirect to ATC |

## Proposed local report frame

Use the shared 24 × 14 renderer. Reserve title and scratchpad. Pair each
label row with its value row. This is a layout study for synthetic data.

| LSK row | Left | Right |
|---|---|---|
| 1 | LAST fix | Actual UTC at LAST |
| 2 | Altitude with source | IAS or Mach |
| 3 | TO fix | TO ETA UTC |
| 4 | NEXT fix | Destination ETA UTC |
| 5 | Temperature and wind | Fuel at LAST if available |
| 6 | Return to origin | VERIFY when complete |

747 5.33.43 describes current altitude. 767 5.45.30 uses altitude at
the last sequenced fix. Keep separate semantic fields. Both references
distinguish historical fuel from current tank quantity. Display unavailable
values explicitly. Verify native defaults, overriding and deletion rules
per installation. When a default is unavailable, deletion clears the field.
Require source and age review on subsequent pages if space is insufficient.
Display LOCAL throughout. A present-coordinate report needs a distinct
schema review before it can replace any waypoint field.

Intentional deviations for review against [page fidelity](PAGE_FIDELITY.md)
include 6L return and 6R VERIFY in place of direct company/ATC sends.
Review all pages, recipient and changes before a single 5R local record
action. Cancel via 6L. Invalidate on edit or loss of eligibility. No resend
shortcut. Local status must distinguish OFF, ARM and simulated ACT, identify
the synthetic peer, mode, interval or trigger, last outcome and suspension.
No ADS emergency action, live indication or CPDLC logon side effect.

Audit both profiles with missing and longest fields, page counts, scratchpad,
return path, blank keys, capability revocation, stale data and reconnect.
Check no clipping, overlap, hidden 5R on entry or duplicate action.
Verify PFP-4 readability, MSG behavior and native MENU fallback separately.
