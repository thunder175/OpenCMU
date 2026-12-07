# Weather providers

OpenCMU weather is for flight simulation. D-ATIS, METAR and TAF remain separate products. Received weather opens from the ordinary ACARS inbox and uses the shared MSG indication. METAR, TAF and D-ATIS review shows the bulletin with receipt time and review status. The pilot sends a separate METAR request if no usable ATIS is available.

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

OpenCMU starts with the common airport selector. A usable general bulletin satisfies DEP or ARR and retains its COMBINED or UNSPECIFIED classification. When the common reply supplies only the opposite direction or explicitly reports no data, the lookup can issue one preferred directional request. A compatible station listing can identify that selector. An ordinary lookup uses at most two Hoppie weather queries.

STATIONS appears at 4R when the lookup needs a pilot selection. Select a rendered station row. An unqualified choice sends the exact displayed identifier. Each selector is attempted at most once per pilot-initiated lookup, subject to the existing three-second Hoppie pacing. Follow-ups stop on authentication, rate limiting, transport failure or connection change. A repeated station list cannot start a retry loop. Live unqualified selector behavior remains unverified. This release uses the corroborated Hoppie selectors and has no separate VATSIM station discovery dependency.

The request page shows a concise scratchpad status. Open CONFIG → DIAGNOSTICS → ATIS RESULTS at 4R to review the last lookup in the current connection. Use NEXT for the individual VATSIM selectors. A successful bulletin remains available when a later selector fails. For example, the request can show PARTIAL ATIS while diagnostics show OK for arrival and TIMEOUT for departure. Inbox metadata retains the classification, provenance and selector outcomes separately from the original bulletin.

[Directional payload corroboration in garmin3kacars at 1128923](https://github.com/liz3/garmin3kacars/blob/112892336faed5002388d255d61c98a8b94a48d1/src/Hoppie.mjs#L328-L354)

## Source selection and configuration

**AUTO** tries VATSIM first. If configured, it can consider enabled and authorized real-world providers. **VATSIM** uses the existing Hoppie weather service exclusively. **REAL** selects from the aggregate real-world category and shows REAL UNAVAILABLE when it has no authorized provider. ATIS.info and ATIS.guru are gated in live operation.

The fixed selection limit is 120 minutes for reports with a dated issuance time. Future issue timestamps are excluded. A live VATSIM report can carry an HHMMZ time without a date. Real-world reports require a usable dated issue time. This policy does not affect review of received bulletins already in the ACARS inbox.

Use CONFIG → FLT PLANNING → WEATHER to edit the default source, directional preference and AUTO fallback. Keep provider enablement in the private JSON. The capability gate still applies independently of enablement. Existing profiles are interpreted on load. Saved BOTH becomes DEP, VATSIM ONLY becomes VATSIM, and REAL WORLD, ATIS.INFO, ATIS.GURU and FAA D-ATIS ONLY become REAL. Saved ARRIVAL and DEPARTURE values continue to apply. The next weather configuration save writes the migrated preferences and removes obsolete history and age-management keys. Unrelated settings and provider flags are preserved.

Example backend settings

```json
{
  "weather": {
    "policy": "AUTO",
    "report_type": "DEPARTURE",
    "real_world_fallback": true,
    "providers": {"vatsim": true, "atis_info": false, "atis_guru": false},
    "diagnostics": false
  }
}
```

METAR and TAF use the same Hoppie weather envelope decoder as D-ATIS. The inbox stores the decoded bulletin with source information in metadata. D-ATIS provider errors do not reset ACARS, CPDLC or loadsheet scopes. Weather actions share the serialized request worker, so another operation can briefly show LINK BUSY while a provider deadline runs. Delayed results are discarded after any connection-generation change.

Development Lab and Integrated Preview always inject synthetic providers, including when the private settings specify live access. Choose **Development → Weather fixtures** and select a scenario, then request from the shared D-ATIS page. The controls cover international, split, stale, unknown-age, timeout and unavailable cases. Select VATSIM or REAL on the CDU to exercise the source categories with fixtures.


## Diagnostic capture

Set `weather.diagnostics` to `true` in the private `config.json` and restart. Both SoftCDU and MobiFlight write `weather-diagnostics.jsonl` to the active settings directory. Logs rotate at 128 KiB and retain one `.1` backup. Set the option to false or remove it and restart to stop logging.

Entries use UTC and record lookup intent, attempted selectors, redacted response framing, normalized outcomes, parser failures, provider access, selection and freshness decisions. The framing summary preserves known protocol markers and masks other tokens. Authenticated URLs and credentials are removed and ordinary ACARS and CPDLC traffic is outside the diagnostic path. Bulletins remain in normal ACARS history for review. The trace can correlate a live retest with its lookup. Unsupported or redacted response shapes may still need investigation.
