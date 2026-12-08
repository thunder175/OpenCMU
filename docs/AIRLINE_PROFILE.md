# Portable airline profiles

An OpenCMU portable profile is a JSON object with `schema: "opencmu-airline-profile"`, integer `version: 1`, and one `airline` object. See [examples](profiles/). The utility validates the whole envelope and rejects unsupported keys. Unknown private config keys are preserved when importing.

| Airline field | Meaning and limits |
|---|---|
| `preset` | `generic` (no default addresses), `pagani-air-cargo` (PGI filing prefix and existing PACLD / REQ LS setup), or `custom` (default if omitted). Explicit fields override defaults. |
| `name` | Display name, 1–24 printable ASCII characters. |
| `icao_prefix` | Empty or three uppercase letters. Informational and independent of the active flight callsign. |
| `load_control`, `dispatch`, `operations`, `maintenance` | Empty or 1–8 uppercase letters/digits. Specify only authorized simulation recipients. |
| `loadsheet_request` | Literal printable ASCII request text, up to 80 characters. Double-check the existing transmission preview. |
| `loadsheet_format` | Empty for raw TELEX or `pagani` for the built-in parser. External plugins are unsupported. |
| `services` | Unique array drawn from `loadsheet`, `dispatch`, `operations`, `maintenance`. If omitted, populated addresses enable the corresponding services. Pagani and custom profiles also retain manually addressed dispatch. Generic has no default recipients. A loadsheet also requires request text. Operations and maintenance affect default addressing. Generic TELEX remains manual. |
| `templates` | Object keyed by `telex`, `dispatch`, `operations` or `maintenance`. Values are literal text of 1–5 lines, each up to 24 printable ASCII characters. The CDU loads a template into an empty draft on request. There is no placeholder evaluation or automatic send. |

For an offline transfer, close OpenCMU and use the same settings directory the runtime uses.

```sh
python tools/airline_profile.py export my-airline.json --settings-dir PATH_TO_OPENCMU_SETTINGS
python tools/airline_profile.py import my-airline.json --settings-dir PATH_TO_OPENCMU_SETTINGS
```

Export copies only the schema fields from the airline section, creates a new file, and excludes credentials, SimBrief account settings, flight history, and CPDLC profiles. Use synthetic or airline-approved content in text fields. Import atomically updates the airline section in `config.json` and leaves other sections and `credentials.json` untouched. Invalid JSON or a changed config snapshot stops the update. Restart to load the new profile.

## Automatic flight progress

Add an optional `progress` object within the private `airline` section. This
is a private runtime setting. The portable v1 interchange utility transfers
the documented v1 fields above. The following example uses a synthetic recipient.

```json
{
  "airline": {
    "preset": "custom",
    "progress": {
      "recipient": "SIMOPS",
      "triggers": ["OFF", "IN"],
      "format": "lines"
    }
  }
}
```

Choose a 1–8 character recipient address and one or more of OUT, OFF, ON and
IN. OFF and IN are the default triggers. **lines** uses separate lines and
**compact** uses a single line. Both carry flight identity, route and the UTC
times through the selected event. Confirm eligibility and recipient equipment
before granting permission. Authorize the recipient from the live CDU's OOOI
configuration after restart. Authorization belongs to the private `oooi`
section and is separate from the airline configuration. [Reporting lifecycle](OOOI.md#airline-progress-reporting)
