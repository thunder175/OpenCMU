# Weather providers

OpenCMU weather is for flight simulation. D-ATIS, METAR and TAF remain separate products. Received weather opens from the ACARS inbox and uses the shared MSG indication. The pilot sends a separate METAR request if no usable ATIS is available.

## Provider evidence and limits

| Source | Verified evidence | OpenCMU behavior |
|---|---|---|
| Hoppie VATSIM | OpenCMU already uses an HTTPS Hoppie `inforeq` with `vatatis ICAO`. The primary technical page was blocked by the workspace proxy. The independent review identifies the live VATSIM source and multiple station identifiers. Existing clients corroborate directional Hoppie request syntax. | Uses the existing Link, credentials, queue and single poller. Explicit no-data, ambiguous station lists, malformed responses, authentication failures and timeouts receive separate statuses. The adapter requires an identifiable ATIS heading. Unrecognized patterns require peer verification. |
| atis.info | LocalTC requests `https://atis.info/api/{ICAO}`. Dated response captures from vATIS-Sync contain an array of `airport`, `type`, `code`, `time`, `updatedAt`, and `datis`. Observed types are `arr`, `dep` and `combined`. LocalTC reports a 404 or a no-results object for absent reports. | Third-party FAA-sourced data. Live requests use JSON HTTPS, an ICAO-only path, verified TLS, no redirects, a 6-second socket timeout, an async deadline and a 64 KiB response limit. Unknown types remain unspecified. An explicit local allowlist intersects the November 29 capture coverage. No default real-world HTTP calls or airport-prefix probes. |
| ATIS.guru | LocalTC describes broad international ACARS D-ATIS coverage, including 68 countries. Its actual implementation parses HTML cards from airport pages and identifies that path as a public page with no API. Its fixtures show arrival/departure cards, a dated card timestamp and a separate time in the bulletin. | Live integration is disabled. The manager supports international providers and the offline fixtures exercise ATIS.guru, coverage and fallback. No HTML fetching or scraping is included. |

The Cloud proxy denied direct requests to atis.info's API pages, ATIS.guru's home, stats and EGLL pages, and the Hoppie technical page. This describes the review environment. Current service availability, ownership contacts, first-party response schemas, credential requirements, permission to automate, attribution terms, and request limits could not all be verified. Confirm atis.info's applicable access conditions before configuring a live airport. Treat the two-minute per-provider/airport cache as OpenCMU request suppression. It carries no claim about the provider's permitted frequency. There is no background weather polling or automatic retry. ATIS.guru remains disabled until its developer confirms a supported interface, terms, attribution, rate limits, timestamps and coverage.

- [Hoppie technical documentation](https://www.hoppie.nl/acars/system/tech.html) · [VATSIM Italy relay implementation](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/hoppie.go) · [EasyCPDLC relay implementation](https://github.com/fresH229a/EasyCPDLC-Modernized/blob/6e6d141086cde345717d5c862be77b5cbcd43597/EasyCPDLC/MainForm.cs#L29361-L29415)
- [atis.info API reference](https://atis.info/api) · [LocalTC atis.info and ATIS.guru client at f9429b8](https://github.com/duckiest428/LocalTC/blob/f9429b87ea572894f6840225cd00166d2f8ba33c/src/localtc/metar_data.py#L91-L171) · [vATIS-Sync observed JSON schema and coverage](https://github.com/hattoriganso/vATIS-Sync/blob/252b9d6ae6f141a5b8b03822b02a9baaac6b5706/tests/VatisSync.Tests/Fixtures/atis-info-all-2026-11-29.json)
- [ATIS.guru home](https://atis.guru/) · [Statistics](https://atis.guru/stats) · [EGLL airport page](https://atis.guru/atis/EGLL)

## VATSIM station resolution

The reviewed garmin3kacars source issues directional Hoppie VATATIS ICAO_A and VATATIS ICAO_D requests alongside its plain ICAO request. OpenCMU starts with the existing plain lookup, validates only station identifiers belonging to the requested airport, and follows at most one unique arrival or departure match. Accepted list identifiers are ICAO_A or ICAO_A_ATIS, ICAO_D or ICAO_D_ATIS, and the unqualified ICAO_ATIS. Explicit selection of an unqualified station sends that exact identifier. Its live behavior and alternate response formats remain unverified. Controller text does not authorize a station lookup.

If the choice remains ambiguous, use STATIONS at 4R and choose a rendered station row. The result retains any explicit station and report type. An unresolved list remains distinct from NO DATA even if AUTO obtains real-world fallback. All lookups use the shared serialized Hoppie queue and pacing. A follow-up that returns another list does not trigger an automatic retry.

[Directional payload corroboration in garmin3kacars at 1128923](https://github.com/liz3/garmin3kacars/blob/112892336faed5002388d255d61c98a8b94a48d1/src/Hoppie.mjs#L328-L354)

## Selection and age

- **AUTO** tries VATSIM first. If real-world fallback is allowed, it considers enabled providers covering that airport. Explicitly split arrival and departure reports stay separate, and a combined report keeps its label. A VATSIM error that leads to fallback displays VATSIM UNVERIFIED. Ambiguity remains distinct from a verified no-data response.
- **VATSIM ONLY** uses the shared Hoppie request. **REAL WORLD** considers only enabled real-world providers and selects the freshest eligible report for each available type. **ATIS.INFO** and **ATIS.GURU** explicitly select the named source. `FAA D-ATIS ONLY` in settings is an alias for ATIS.INFO. In live operation ATIS.GURU is disabled.
- **CURRENT** accepts applicable live VATSIM bulletins whose issue day is missing, including dayless HHMMZ, with AGE UNVERIFIED. Live-source retrieval establishes provider provenance independently of the bulletin's issuance age. Malformed and mismatched replies remain excluded.
- A known issue age above 60 minutes shows a warning by default. Above 120 minutes the report is excluded from automatic selection. Future dated issue times are rejected in CURRENT mode. The date-free atis.info issue time and provider update timestamp stay separate. The latter does not prove issuance or source reception.
- Real-world reports with unknown issuance age remain excluded by default. **ALLOW AGE-UNVERIFIED REAL WX** explicitly enables them for authorized sources with AGE UNVERIFIED and REAL WX - SIM REFERENCE in the inbox. The setting cannot enable live access or bypass a known excessive age.
- **HISTORICAL** requires a specific source. It permits the pilot to review stale or age-unverified data with a visible label. Results retain the original text, dated issue time where verified, source reception time where supplied, source update where available, and retrieval time. Age is checked again when cached reports are considered and when inbox reports are viewed.

## Configuration

Use CONFIG → FLT PLANNING → WEATHER to edit policy, default type, fallback permission and age limits. PROVIDERS at 4R shows actual runtime states and the saved atis.info opt-in count. The list remains a deliberate private JSON edit so the pilot can review coverage and current provider terms before enabling any airport. Review and explicitly save. Restart to apply changes. Unsupported or unobserved airport codes never trigger an atis.info request. The default opt-in list is empty. After confirming applicable terms, add a permitted observed airport to the private `config.json` as needed.

```json
{
  "weather": {
    "policy": "AUTO",
    "report_type": "BOTH",
    "real_world_fallback": true,
    "warning_minutes": 60,
    "max_auto_minutes": 120,
    "allow_age_unverified_real_weather": false,
    "atis_info_airports": ["KJFK"]
  }
}
```

METAR and TAF retain their Hoppie request path. D-ATIS provider errors do not reset ACARS, CPDLC or loadsheet scopes. Weather actions share the serialized request worker, so another operation can briefly show LINK BUSY while a provider deadline runs. Delayed results are discarded after any connection-generation change.

Development Lab and Integrated Preview always inject synthetic providers, including when the private settings specify live access. Choose **Development → Weather fixtures** and select a scenario, then request from the shared D-ATIS page. The controls cover international, split, stale, unknown-age, timeout and unavailable cases. Temporarily select VATSIM ONLY or ATIS.INFO on the CDU to exercise forced-source cases.
