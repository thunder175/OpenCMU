# Weather providers

OpenCMU weather is for flight simulation. D-ATIS, METAR and TAF remain separate products. Received weather opens from the ACARS inbox and uses the shared MSG indication. WEATHER offers LATEST ATIS at 2R for the current flight. The pilot sends a separate METAR request if no usable ATIS is available.

## Provider evidence and limits

| Source | Verified evidence | OpenCMU behavior |
|---|---|---|
| Hoppie VATSIM | The integrated adapter already uses an HTTPS Hoppie `inforeq` with `vatatis ICAO`. The primary page and VATSIM forum were blocked by the workspace proxy. Review of garmin3kacars corroborates `vatatis ICAO_A`, `vatatis ICAO_D` and the wording `THIS ATIS IS NOT AVAILABLE`. | Uses the existing Link, credentials, queue and single poller. The ATIS-only decoder recognizes exact request echoes and bounded envelopes and checks station and airport identifiers. It distinguishes verified no data, ambiguous station lists, malformed responses, authentication, rate limiting and transport failures. |
| atis.info | LocalTC calls `https://atis.info/api/{ICAO}`. Dated vATIS-Sync captures show arrays containing `airport`, `type`, `code`, `time`, `updatedAt`, and `datis`. LocalTC handles a 404 and a no-results object. First-party API documentation, access terms, attribution and rate limits could not be verified. | The shipped capability gate blocks HTTP calls even when the operator preference is on. The adapter is exercised offline with dynamic ICAO lookup, verified TLS, no redirects, a 6-second socket timeout, an async deadline and a 64 KiB response limit. Empty results and HTTP 404 mean NO DATA. They leave coverage unknown. Unknown types remain unspecified. |
| ATIS.guru | LocalTC describes broad international ACARS D-ATIS coverage, including 68 countries. Its implementation parses HTML cards from airport pages and does not establish a supported API. | Live integration remains disabled. Offline fixtures exercise international coverage, separate arrival and departure reports, and fallback. OpenCMU makes no requests to ATIS.guru airport webpages. |

The Cloud proxy denied direct reads of the Hoppie documentation, the VATSIM forum, and the atis.info landing and airport API pages. Earlier review also found the ATIS.guru home, stats and airport pages inaccessible from this environment. The checked-in evidence supports a conservative implementation and offline testing. Authorization, attribution, supported schemas and request limits still need first-party confirmation before live real-world access can be enabled. The two-minute bounded cache suppresses duplicate pilot lookups. It carries no claim about a provider's permitted request frequency.

The KIAD Hoppie message log supplied the no-data wording. The KCLT report identified two online directional stations. Neither included the HTTP response bytes. The old generic decoder removed only the outermost braces and passed request echoes and nested fields to the bulletin parser. The new offline fixtures reproduce how these shapes can hide a no-data notice. Live acceptance is needed to establish which framing the relay actually returned.

The v0.8.7c live diagnostics captured balanced `ok {… info {…}}` replies containing a multiline KIAD no-data notice and an ordinary KRDU ATIS header. An offline reproduction with `acars info` in that position returned MALFORMED after framing succeeded. v0.8.7d recognizes that prefix and retains the ACARS marker in redacted shapes.

The operator's December 7, 2026 live Hoppie simulation retest confirmed the v0.8.7d envelope correction.

- **KIAD.** The airport, arrival and departure selectors all returned NO DATA. Bounded directional fallback completed as expected.
- **KRDU.** The bulletin reached the ACARS inbox and activated MSG. It retained source provenance, the information identifier and the dayless UTC time. Its type remained UNSPECIFIED.
- **KCLT.** The airport selector returned NO DATA. Both directional selectors retrieved bulletins whose compact `CLT ARR INFO H 1752Z.` and `CLT DEP INFO U 1752Z.` headings failed normalization in v0.8.7d.

The operator's December 7, 2026 v0.8.7e live retest passed KIAD's bounded no-data lookup, KRDU's general ATIS lookup, and KCLT's separate arrival and departure retrieval, normalization and inbox delivery. At KIND, Hoppie returned a valid general bulletin with classification UNSPECIFIED. Selecting DEPARTURE produced TYPE UNAVAILABLE during selection. v0.8.7f exercises the corrected KIND behavior offline. Live KIND retesting and physical CDU weather acceptance are pending. [Acceptance procedures](INSTALL.md)

- [Hoppie technical documentation](https://www.hoppie.nl/acars/system/tech.html) · [VATSIM Flight Sim Messenger discussion](https://forum.vatsim.net/t/flight-sim-messenger-fsm-web-based-acars-client/6362?page=2) · [VATSIM Italy relay implementation](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/hoppie.go) · [EasyCPDLC relay implementation](https://github.com/fresH229a/EasyCPDLC-Modernized/blob/6e6d141086cde345717d5c862be77b5cbcd43597/EasyCPDLC/MainForm.cs#L29361-L29415)
- [atis.info API reference](https://atis.info/api) · [LocalTC atis.info and ATIS.guru client at f9429b8](https://github.com/duckiest428/LocalTC/blob/f9429b87ea572894f6840225cd00166d2f8ba33c/src/localtc/metar_data.py#L91-L171) · [vATIS-Sync observed JSON schema and coverage](https://github.com/hattoriganso/vATIS-Sync/blob/252b9d6ae6f141a5b8b03822b02a9baaac6b5706/tests/VatisSync.Tests/Fixtures/atis-info-all-2026-11-29.json)
- [ATIS.guru home](https://atis.guru/) · [Statistics](https://atis.guru/stats) · [EGLL airport page](https://atis.guru/atis/EGLL)

## VATSIM station resolution

Directional bulletin headings accept ARR INFO, DEP INFO, ARRIVAL INFORMATION and DEPARTURE INFORMATION with a matching airport identifier. A three-letter identifier is accepted only when adding the prefix K reconstructs the requested ICAO identifier exactly. Four-letter headings must match the requested ICAO identifier exactly. Explicit arrival or departure must agree with the requested direction. The raw bulletin retains the original header and punctuation. The request selector remains separate from an actual station identifier.

OpenCMU starts with the plain airport lookup. A verified no-data reply can trigger one `ICAO_A` request for ARRIVAL, one `ICAO_D` request for DEPARTURE, or both for BOTH. If the plain reply covers one direction, BOTH requests the missing direction and a single-direction request only follows up if the reply covers the opposite direction. A usable general reply satisfies any preference without another lookup and keeps its COMBINED or UNSPECIFIED classification. A valid station list can trigger the supported selector for a unique matching direction. Accepted list identifiers are ICAO_A or ICAO_A_ATIS, ICAO_D or ICAO_D_ATIS, and the unqualified ICAO_ATIS. The parser validates all listed identifiers against the requested airport. It separates a requested selector from an actual station when the latter has not been established.

STATIONS appears at 4R when the lookup needs a pilot selection. Select a rendered station row. An unqualified choice sends the exact displayed identifier. Each selector is attempted at most once per pilot-initiated lookup, subject to the existing three-second Hoppie pacing. Follow-ups stop on authentication, rate limiting, transport failure or connection change. A repeated station list cannot start a retry loop. Live unqualified selector behavior remains unverified. This release uses the corroborated Hoppie selectors and has no separate VATSIM station discovery dependency.

The request page shows a concise scratchpad status. Open CONFIG → DIAGNOSTICS → ATIS RESULTS at 4R to review the last lookup in the current connection. Use NEXT for the individual VATSIM selectors. A successful bulletin remains available when a later selector fails. For example, the request can show PARTIAL ATIS while diagnostics show OK for arrival and TIMEOUT for departure. Inbox review retains the selector outcomes alongside the original bulletin.

[Directional payload corroboration in garmin3kacars at 1128923](https://github.com/liz3/garmin3kacars/blob/112892336faed5002388d255d61c98a8b94a48d1/src/Hoppie.mjs#L328-L354)

## Selection and age

- **AUTO** tries VATSIM first. If real-world fallback is allowed, it considers enabled providers with verified access and makes a bounded airport lookup where coverage is unknown. Explicitly split arrival and departure reports stay separate, and a combined report keeps its label. A VATSIM error that leads to fallback displays VATSIM UNVERIFIED. Ambiguity remains distinct from a verified no-data response.
- **VATSIM ONLY** uses the shared Hoppie request. **REAL WORLD** considers only enabled real-world providers and selects the freshest eligible report for each available type. **ATIS.INFO** and **ATIS.GURU** explicitly select the named source. `FAA D-ATIS ONLY` in settings is an alias for ATIS.INFO. Both real-world adapters are gated in live operation.
- **CURRENT** accepts applicable live VATSIM bulletins whose issue day is missing, including dayless HHMMZ, with AGE UNVERIFIED. Live-source retrieval establishes provider provenance independently of the bulletin's issuance age. Malformed and mismatched replies remain excluded.
- A known issue age above 60 minutes shows a warning by default. Above 120 minutes the report is excluded from automatic selection. Future dated issue times are rejected in CURRENT mode. The date-free atis.info issue time and provider update timestamp stay separate. The latter does not prove issuance or source reception.
- Real-world reports with unknown issuance age remain excluded by default. **ALLOW AGE-UNVERIFIED REAL WX** explicitly enables them for authorized sources with AGE UNVERIFIED and REAL WX - SIM REFERENCE in the inbox. The setting cannot enable live access or bypass a known excessive age.
- **HISTORICAL** is available at 2R after selecting a named source. It permits the pilot to review stale or age-unverified data with a visible label. Results retain the original text, dated issue time where verified, source reception time where supplied, source update where available, and retrieval time. Age is checked again when cached reports are considered and when inbox reports are viewed.

## Configuration

Use CONFIG → FLT PLANNING → WEATHER to edit policy, default type, fallback, age limits and age-unverified real-world eligibility. DEP is the default if the profile has no saved type. Existing ARRIVAL, DEPARTURE and BOTH values still apply. PROVIDERS at 4R shows the staged preference on the left and the corresponding live access status on the right. An off preference shows DISABLED. An on preference shows ACCESS VERIFIED or ACCESS UNVERIFIED according to the provider capability gate. Return to WEATHER, choose VERIFY, review the switches, save and restart to apply. VATSIM defaults on. Real-world provider preferences default off and cannot override the supported-access gate. Legacy `atis_info_airports` entries are retained in existing JSON and ignored. They grant no new provider access.

```json
{
  "weather": {
    "policy": "AUTO",
    "report_type": "DEPARTURE",
    "real_world_fallback": true,
    "warning_minutes": 60,
    "max_auto_minutes": 120,
    "allow_age_unverified_real_weather": false,
    "providers": {"vatsim": true, "atis_info": false, "atis_guru": false},
    "diagnostics": false
  }
}
```

METAR and TAF retain their Hoppie request path. D-ATIS provider errors do not reset ACARS, CPDLC or loadsheet scopes. Weather actions share the serialized request worker, so another operation can briefly show LINK BUSY while a provider deadline runs. Delayed results are discarded after any connection-generation change.

Development Lab and Integrated Preview always inject synthetic providers, including when the private settings specify live access. Choose **Development → Weather fixtures** and select a scenario, then request from the shared D-ATIS page. The controls cover international, split, stale, unknown-age, timeout and unavailable cases. Temporarily select VATSIM ONLY or ATIS.INFO on the CDU to exercise forced-source cases.


## Diagnostic capture

Set `weather.diagnostics` to `true` in the private `config.json` and restart. Both SoftCDU and MobiFlight write `weather-diagnostics.jsonl` to the active settings directory. Logs rotate at 128 KiB and retain one `.1` backup. Set the option to false or remove it and restart to stop logging.

Entries use UTC and record lookup intent, attempted selectors, redacted response framing, normalized outcomes, parser failures, provider access, selection and freshness decisions. The framing summary preserves known protocol markers and masks other tokens. Authenticated URLs and credentials are removed and ordinary ACARS and CPDLC traffic is outside the diagnostic path. Bulletins remain in normal ACARS history for review. The trace can correlate a live retest with its lookup. Unsupported or redacted response shapes may still need investigation.
