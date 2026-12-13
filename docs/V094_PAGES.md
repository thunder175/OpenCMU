# CDU concepts for review

Original OpenCMU design targets. For implemented offline paths see the
[walkthrough](V094_ASSESSMENT.md). Local ATC uses 6R verification
on the four sequential forms. 5R is inert there. Live requests, legacy
Mock ATC and Protocol Lab forms and Pegasus voice keep 5R verification.
Local REPORT is at 4R because 3L retains TEST CASES. POSITION and
rejection-reason pages remain concepts. The live ATC layouts remain unchanged. Both profiles
retain 24 columns and 14 rows. Zero-based row 0 carries title and page,
rows 1/2 through 11/12 pair labels with LSK data, row 13 is scratchpad.
Use short prompts, actual hardware alignment, NEXT/PREV and explicit return.
Keep disabled keys INOP and preserve blank positions.

```text
INDEX 2L -> REQUEST -> 1L ALT / 2L SPEED / 3L OFFSET / 4L ROUTE
                     -> local entry 6R or menu 1R -> VERIFY -> CONFIRM
INDEX 2R -> EXPECT -> query -> VERIFY -> CONFIRM
INDEX 4R -> REPORT -> outstanding item -> review -> VERIFY
INDEX 1R -> POS RPT -> fields -> provenance -> VERIFY
LOG -> uplink -> reject -> reason -> VERIFY RESPONSE -> CONFIRM
```

| Concept | Left keys | Right keys | Review cases |
|---|---|---|---|
| ALT REQUEST | 1 target, 2 upper, 3 AT | 1 direction, 2 block, 3 reason | FL, block, conflicting time and fix |
| SPEED REQUEST | 1 speed, 2 upper | 1 IAS/Mach, 3 reason | unit mismatch, range unavailable |
| OFFSET REQUEST | 1 distance, 2 AT | 1 side, 3 deviation | no direction, conditional disabled |
| ROUTE REQUEST | 1 direct, 2 heading | 1 via, 3 weather | exclusive inputs, unsupported route |
| EXPECT | 1 level, 2 speed, 3 back on route | 1 higher/lower, 2 range | one query, informational answer |
| REPORT | 1–5 pending summaries | 1–5 inspect matching item | empty, multiple pages, cancelled, uncertain |
| POS RPT | 1 fix, 2 UTC, 3 level, 4 next | 1 source, 2 ETA, 3 ensuing, 4 details | missing, manual, stale, revised |
| REJECT REASON | 1 weather, 2 performance | 1 additional text | plain rejection, edit, unsupported suffix |
| VERIFY n/m | 1–5 wrapped content, 6 return | reserve final action until complete review | long values, partial response, edited after review |

Keep menu 5L erase and shared entry 6L return. A new review page must
retain the original peer and message identity, show every element in wire
order without truncation, invalidate progress after edits and require a
distinct final confirmation. Use the existing review controller and its
key assignments. Keep Pegasus archive 6L and live 3R text placeholder.
747 has blank 3R and 6R on INDEX, archive at LOG 6R, a distinct verification
title and separate FMC COMM entry. Neither profile gains a native key.

Generate a searchable atlas per profile for each row above in empty,
valid, invalid and unsupported states plus the listed cases. Include
first/middle/last review, return, confirmation, loss of authority and
in-flight cancellation. Compare all cells, size, color, controls and
scratchpad. Test key paths separately on hardware.
