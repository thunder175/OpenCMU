"""Development-only stdio launcher for upstream c57da99. No OpenCMU imports."""
import os
import re

import httpx
from mcp.server.mcpserver import MCPServer
from xplane_dataref_mcp.client import XPlaneClient, set_client
from xplane_dataref_mcp.tools import register_all

TOOLS = frozenset({'search_datarefs', 'read_dataref', 'read_datarefs'})
PATH = re.compile(r'/api/v2/datarefs(?:/[0-9]+/value)?')


class ReadTransport(httpx.AsyncHTTPTransport):
    def __init__(self, endpoint):
        super().__init__(trust_env=False)
        self.endpoint = httpx.URL(endpoint).copy_with(path='/')

    async def handle_async_request(self, request):
        url = request.url
        if (request.method != 'GET' or url.copy_with(path='/', query=None) != self.endpoint
                or not PATH.fullmatch(url.path)):
            raise ValueError('outside read-only dataref scope')
        return await super().handle_async_request(request)


class Registration:
    def __init__(self, server):
        self.server = server

    def tool(self):
        def register(fn):
            if fn.__name__ in TOOLS:
                return self.server.tool()(fn)
            return fn
        return register


def main():
    for name in tuple(os.environ):
        if name.lower() in {'http_proxy', 'https_proxy', 'all_proxy'}:
            del os.environ[name]
    endpoint = os.environ['XPLANE_URL']
    set_client(XPlaneClient(endpoint, transport=ReadTransport(endpoint)))
    server = MCPServer(name='xplane-datarefs', instructions='Discover and read simulator datarefs.')
    register_all(Registration(server))
    server.run(transport='stdio')


if __name__ == '__main__':
    main()
