"""Run in the isolated MCP environment with unittest discovery in this directory."""
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from readonly import ReadTransport


class ScopeTest(unittest.IsolatedAsyncioTestCase):
    async def test_only_dataref_gets_reach_the_configured_host(self):
        origin = 'http://localhost:8086'
        transport = ReadTransport(origin)
        with patch.object(httpx.AsyncHTTPTransport, 'handle_async_request', new_callable=AsyncMock) as send:
            for path in ('/api/v2/datarefs?start=0', '/api/v2/datarefs/7/value?index=0'):
                await transport.handle_async_request(httpx.Request('GET', origin + path))
            for method, url in [('POST', origin + '/api/v2/command/7/activate'),
                                ('PATCH', origin + '/api/v2/datarefs/7/value'),
                                ('GET', origin + '/api/v2/commands'),
                                ('GET', 'http://localhost:8087/api/v2/datarefs')]:
                with self.assertRaises(ValueError):
                    await transport.handle_async_request(httpx.Request(method, url))
            self.assertEqual(send.await_count, 2)
        await transport.aclose()
