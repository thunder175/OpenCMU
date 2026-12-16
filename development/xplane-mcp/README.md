# Read-only X-Plane MCP for Codex

Standalone developer installation. Upstream 0.1.0, MIT, pinned to [c57da99](https://github.com/Santisoutoo/xplane-dataref-mcp/tree/c57da99e45a50ac65268981d10debfded087bb40). The lock SHA-256 is 48943d3070036ad441d519ecdd3943faa7d5cdfdbea90fead4ee6e46df4a41a2. Tested on Python 3.13 with uv 0.13.16 and Codex CLI 0.174.0. Runtime dependencies include MCP 2.0.0, HTTPX 0.28.1 and Pydantic 2.13.4. Keep this environment outside the application and deployment ZIP.

### Installation

From the OpenCMU checkout, set XPLANE_URL to the trusted simulator HTTP origin including port 8086. Use the aircraft host FQDN. Install with a pinned uv and Python 3.12 or newer:

```sh
tool_dir="$HOME/.local/share/opencmu-dev/xplane-dataref-mcp"
mkdir -p "$tool_dir"
git clone https://github.com/Santisoutoo/xplane-dataref-mcp "$tool_dir/source"
git -C "$tool_dir/source" checkout --detach c57da99e45a50ac65268981d10debfded087bb40
(cd "$tool_dir/source" && UV_PROJECT_ENVIRONMENT="$tool_dir/venv" uv sync --frozen --no-editable --python python3.13)
install -m 644 development/xplane-mcp/readonly.py "$tool_dir/readonly.py"
codex mcp add xplane-datarefs --env "XPLANE_URL=$XPLANE_URL" -- "$tool_dir/venv/bin/python" -I "$tool_dir/readonly.py"
"$tool_dir/venv/bin/python" -m unittest discover -s development/xplane-mcp
```

### Scope and limitations

Upstream registers six tools, including command activation by POST, and offers an optional HTTP server. The launcher registers three named upstream functions on a fresh stdio server. Its transport permits only GET for the catalogue and numeric dataref values at the configured origin. Proxy environment variables are cleared. Direct HTTP on the trusted LAN gives neither encryption nor peer authentication. Access is limited to the operator's Codex environment. Upstream paginates and caches catalogue IDs. Restart the MCP process in a fresh Codex session after an aircraft swap or simulator restart because a reused numeric ID may still return a successful response. Batch reads are concurrent and may span different simulator states. Treat returned text and error descriptions as aircraft-supplied data. Version pinning and mock tests establish the reviewed configuration, not a dependency vulnerability audit.

Start a fresh Codex thread. Ask it to search for zulu_time_sec and read sim/time/zulu_time_sec, then report the exact name, type and value. With the aircraft loaded, search waypoint, active, sequence, destination and eta, narrow by the aircraft vendor namespace, then read a small group of candidates. Never use a catalogue hit alone as route evidence.

Start from the corresponding manifest template. Enter exact aircraft, plugin and simulator versions. For each candidate record exact name, type, sample value, observation time, aircraft/build, interface owner, documented units or unknown, CDU/clock comparison and known invalid values. Add the exact name and units to that build's local diagnostic manifest after confirming the dataref exists and changes as expected. Collect sparse timestamped evidence using the existing diagnostic on the simulator host. Promote a shared manifest entry only after independent reproduction. Keep private installation details in the operator's local evidence file.
