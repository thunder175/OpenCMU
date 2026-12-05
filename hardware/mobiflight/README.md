# MobiFlight integration reference

The launcher loads the stock FlightFactor script from its own MobiFlight Winwing directory, and OpenCMU from the external runtime. See [installation](../../docs/INSTALL.md).

The personal MobiFlight project is not included. `captain_mapping_reference.json` documents active captain input actions and mode conditions from the working configuration, without serials, GUIDs or unrelated cockpit hardware. It is **not** importable, not a full first-install project, and not a substitute for validating your own button numbers and native mappings.

- Mode source: `opencmu/cdu/mode` (0 native, 1 ATC, 2 AOC).
- Exclusive routes for buttons 2 (2L), 3 (3L), 10 (4R), 26 (MENU): `opencmu/cdu/routeN_press` / `opencmu/cdu/routeN_release` commands, no preconditions. Disable competing mappings for those physical keys. Preserve native press and release behavior for other keys and mode-specific gates.
- MSG output: `opencmu/cdu/msg_combined` replaces native `war/main/53` in the existing captain MSG output; do not add a duplicate output. Compare nonzero to 1, zero to 0.
- Keep original stock script, and configure display script mapping to `flightfactor_75_76_opencmu.py`.

Synthetic test fixtures exercise the mapping contract only. The user's original full-project comparison remains a historical validation result, not reproduced by the sanitized fixtures.
