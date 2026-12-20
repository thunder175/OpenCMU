# BeyondATC offline fixture pack

Most exchanges use independently authored simulation data. The direct-clearance request, reply and preceding logon vectors preserve the message fields recorded by BeyondATC Player.log in the reported 17:01 trial. Callsign and facility are replaced and poll envelopes are reconstructed. Negative and replay variants are synthetic. The reference-derived framing is described in the [interface assessment](../../../docs/BEYONDATC_ICD.md).

- `exchanges.json` contains relative paths, decoded query dictionaries, HTTP status and body, and expected outcomes. The encoded-query example pins one valid representation. Query order has no known protocol significance. A null status with a fault injects a transport failure. Send timeout, redirect, HTTP error and empty-body cases exercise uncertainty without replay.
- `scenarios.json` supplies ordered trace IDs, optional provider configuration and injected events, with future adapter acceptance assertions. A repeated ID replays the same bytes. BeyondATC weather is invoked on demand, including the weather-only scenario.
- `tests/test_beyondatc_fixtures.py` checks fixture consistency and feeds selected ACARS records into the existing OpenCMU parsers. It exercises the literal candidates and malformed records in-process. The outcome entries for new transport, routing and authority behavior are prospective assertions.

Run `python -m unittest tests.test_beyondatc_fixtures` from the repository root. For a future adapter, replay via an injected fake exchange and clock. Abort on an unexpected request. None of the fixture consumers should open a socket or use operator settings. Use fresh IDs, generations and fixture state between scenarios.
