# Weather providers

OpenCMU weather is for flight simulation. D-ATIS, METAR and TAF remain separate products. Received weather opens from the ACARS inbox and uses the shared MSG indication. The pilot sends a separate METAR request if no usable ATIS is available.

## Provider evidence and limits

| Source | Verified evidence | OpenCMU behavior |
|---|---|---|
| Hoppie VATSIM | OpenCMU already uses an HTTPS Hoppie `inforeq` with `vatatis ICAO`. The primary technical page was blocked by the workspace proxy. The existing wire format is corroborated by two simulation client implementations. | Uses the existing Link, credentials, queue and single poller. Explicit no-data, ambiguous station lists, malformed responses, authentication failures and timeouts receive separate statuses. The adapter requires an identifiable ATIS heading. Unrecognized patterns require peer verification. |
| atis.info | LocalTC requests `https://atis.info/api/{ICAO}`. Dated response captures from vATIS-Sync contain an array of `airport`, `type`, `code`, `time`, `updatedAt`, and `datis`. Observed types are `arr`, `dep` and `combined`. LocalTC reports a 404 or a no-results object for absent reports. | Third-party FAA-sourced data. Live requests use JSON HTTPS, an ICAO-only path, verified TLS, no redirects, a 6-second socket timeout, an async deadline and a 64 KiB response limit. Unknown types remain unspecified. An explicit local allowlist intersects the November 29 capture coverage. No default real-world HTTP calls or airport-prefix probes. |
| ATIS.guru | LocalTC describes broad international ACARS D-ATIS coverage, including 68 countries. Its actual implementation parses HTML cards from airport pages and identifies that path as a public page with no API. Its fixtures show arrival/departure cards, a dated card timestamp and a separate time in the bulletin. | Live integration is disabled. The manager supports international providers and the offline fixtures exercise ATIS.guru, coverage and fallback. No HTML fetching or scraping is included. |

The Cloud proxy denied direct requests to atis.info's API pages, ATIS.guru's home, stats and EGLL pages, and the Hoppie technical page. This describes the review environment. Current service availability, ownership contacts, first-party response schemas, credential requirements, permission to automate, attribution terms, and request limits could not all be verified. Confirm atis.info's applicable access conditions before configuring a live airport. Treat the two-minute per-provider/airport cache as OpenCMU request suppression. It carries no claim about the provider's permitted frequency. There is no background weather polling or automatic retry. ATIS.guru remains disabled until its developer confirms a supported interface, terms, attribution, rate limits, timestamps and coverage.

- [Hoppie technical documentation](https://www.hoppie.nl/acars/system/tech.html) · [VATSIM Italy relay implementation](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/hoppie.go) · [EasyCPDLC relay implementation](https://github.com/fresH229a/EasyCPDLC-Modernized/blob/6e6d141086cde345717d5c862be77b5cbcd43597/EasyCPDLC/MainForm.cs#L29361-L29415)
- [atis.info API reference](https://atis.info/api) · [LocalTC atis.info and ATIS.guru client at f9429b8](https://github.com/duckiest428/LocalTC/blob/f9429b87ea572894f6840225cd00166d2f8ba33c/src/localtc/metar_data.py#L91-L171) · [vATIS-Sync observed JSON schema and coverage](https://github.com/hattoriganso/vATIS-Sync/blob/252b9d6ae6f141a5b8b03822b02a9baaac6b5706/tests/VatisSync.Tests/Fixtures/atis-info-all-2026-11-29.json)
- [ATIS.guru home](https://atis.guru/) · [Statistics](https://atis.guru/stats) · [EGLL airport page](https://atis.guru/atis/EGLL)

## Selection and age

- **AUTO** tries VATSIM first. If real-world fallback is allowed, it considers enabled providers covering that airport. Explicitly split arrival and departure reports stay separate, and a combined report keeps its label. A VATSIM error that leads to fallback displays VATSIM UNVERIFIED. Ambiguity remains distinct from a verified no-data response.
- **VATSIM ONLY** uses the shared Hoppie request. **REAL WORLD** considers only enabled real-world providers and selects the freshest eligible report for each available type. **ATIS.INFO** and **ATIS.GURU** explicitly select the named source. `FAA D-ATIS ONLY` in settings is an alias for ATIS.INFO. In live operation ATIS.GURU is disabled.
- **CURRENT** requires a dated issue time. The default stale warning starts after 60 minutes. Reports older than 120 minutes cannot be selected automatically. Unknown and future issue ages are unverified. The date-free `time` and source `updatedAt` from atis.info stay separate. `updatedAt` does not prove report issuance or source reception. Live reports carrying only the observed date-free field will need explicit historical review.
- **HISTORICAL** requires a specific source. It permits the pilot to review stale or age-unverified data with a visible label. Results retain the original text, dated issue time where verified, source reception time where supplied, source update where available, and retrieval time. Age is checked again when cached reports are considered and when inbox reports are viewed.

## Configuration

Use CONFIG → FLT PLANNING → WEATHER to edit policy, default type, fallback permission and age limits. Review and explicitly save. Restart to apply changes. Unsupported or unobserved airport codes never trigger an atis.info request. The default opt-in list is empty. After confirming applicable terms, add a permitted observed airport to the private `config.json` as needed.

```json
{
  "weather": {
    "policy": "AUTO",
    "report_type": "BOTH",
    "real_world_fallback": true,
    "warning_minutes": 60,
    "max_auto_minutes": 120,
    "atis_info_airports": ["KJFK"]
  }
}
```

METAR and TAF retain their Hoppie request path. D-ATIS provider errors do not reset ACARS, CPDLC or loadsheet scopes. Weather actions share the serialized request worker, so another operation can briefly show LINK BUSY while a provider deadline runs. Delayed results are discarded after any connection-generation change.

Development Lab and Integrated Preview always inject synthetic providers, including when the private settings specify live access. Choose **Development → Weather fixtures** and select a scenario, then request from the shared D-ATIS page. The controls cover international, split, stale, unknown-age, timeout and unavailable cases. Temporarily select VATSIM ONLY or ATIS.INFO on the CDU to exercise forced-source cases.
