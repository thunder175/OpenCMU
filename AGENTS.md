# OpenCMU engineering

Flight simulation only. Read DESIGN.md and docs/AVIONICS_PROFILE_ARCHITECTURE.md.
Check status, preserve operator edits and verified baselines, branch from verified
upstream and record baseline tests first. Use focused commits. Update release
assessments and burndowns. Merges and release publication need operator approval.

- Keep one communications engine and one CPDLC catalog. Select presentation,
  aircraft adapter, hardware terminal and airline configuration independently.
  Keep terminal navigation local and leave room for multiple terminals sharing
  services. Selecting a profile must never duplicate polling, subscriptions or writers.
- Match the installed avionics and aircraft references. Inspect rendered diagrams
  alongside text. Record installation limits, missing sources and intentional
  simulator deviations in docs/PAGE_FIDELITY.md. Never invent data or claim
  unverified fidelity. Use protocol and controller evidence for network claims.
- Preserve session and authority isolation, MIN/MRN matching, pacing, duplicate
  detection, late-packet rejection, automatic handoff, full review and explicit
  confirmation, uncertain delivery and read-only history in every presentation.
  See docs/HOPPIE_ICD.md and docs/CPDLC_INTEROPERABILITY.md.
- Preserve old settings, unrelated keys and authorized repair and rollback.
  Prefer accessible configuration controls and atomic writes. Protect secrets,
  sanitize exports and keep private data, manuals and illustrations outside Git.
- Follow docs/DEVELOPMENT.md. Run applicable regressions and audit logical
  frames for every profile. Compare relevant performance baselines. Verify
  hardware separately. Distinguish mocked checks from live acceptance. Use
  offline synthetic traffic only. Never send automated synthetic requests
  to active VATSIM controllers.
