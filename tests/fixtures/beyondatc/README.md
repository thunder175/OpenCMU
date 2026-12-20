# BeyondATC offline fixture pack

All traffic here is independently authored simulation data. Names, weather and message IDs are fictional. The exchanges describe candidate inputs and expected OpenCMU outcomes. They are neither captured BeyondATC responses nor a server specification. The reference-derived framing and the proposed behavior are described in the [interface assessment](../../../docs/BEYONDATC_ICD.md).

- `exchanges.json` contains relative paths, decoded query dictionaries, HTTP status and body, and expected outcomes. The encoded-query example pins one valid representation. Query order has no known protocol significance. A null status with a fault injects a transport failure. Send timeout, redirect, HTTP error and empty-body cases exercise uncertainty without replay.
- `scenarios.json` supplies ordered trace IDs, optional provider configuration and injected events, with future adapter acceptance assertions. A repeated ID replays the same bytes. BeyondATC weather is invoked on demand, including the weather-only scenario.
- `tests/test_beyondatc_fixtures.py` checks fixture consistency and feeds selected ACARS records into the existing OpenCMU parsers. It exercises the literal candidates and malformed records in-process. The outcome entries for new transport, routing and authority behavior are prospective assertions.

Run `python -m unittest tests.test_beyondatc_fixtures` from the repository root. For a future adapter, replay via an injected fake exchange and clock. Abort on an unexpected request. None of the fixture consumers should open a socket or use operator settings. Use fresh IDs, generations and fixture state between scenarios.
