-- OpenCMU v0.7.4d router alpha: simulator-only command bridge.
local mode = create_dataref_table("opencmu/cdu/mode", "Int")
local seq = create_dataref_table("opencmu/cdu/sequence", "Int")
local cursor = create_dataref_table("opencmu/cdu/event_cursor", "Int")
local probe = create_dataref_table("opencmu/cdu/bridge_probe", "Int")
local echo = create_dataref_table("opencmu/cdu/bridge_echo", "Int")
local slots = {}
for i=1,16 do
    slots[i] = create_dataref_table(string.format("opencmu/cdu/event%02d", i), "Int")
    slots[i][0] = 0
end
mode[0] = 0
seq[0] = 0
cursor[0] = 0; probe[0] = 0; echo[0] = 0
local probe_seen = 0
local probe_at = 0
local function echo_probe()
    local n = probe[0]
    if n > 0 and n ~= probe_seen then
        echo[0] = probe_seen == 0 and -n or n
        probe_seen = n
        probe_at = os.time()
    end
end
-- Heartbeat is independent of the native MENU lease. Low bit is CMU MSG.
local runtime_status = create_dataref_table("opencmu/cdu/runtime_status", "Int")
local combined_msg = create_dataref_table("opencmu/cdu/msg_combined", "Int")
runtime_status[0] = 0; combined_msg[0] = 0
local runtime_seen = 0
local runtime_at = 0
local runtime_was_live = false
local function runtime_live()
    local n = runtime_status[0]
    if n ~= runtime_seen then runtime_seen = n; runtime_at = os.time() end
    return n > 0 and echo[0] > 0 and os.time() - probe_at < 3
        and os.time() - runtime_at < 3
end
local function emit(code)
    local n = seq[0] + 1
    if n > 100000 then
        n = 1
    end
    slots[((n-1) % 16)+1][0] = n*100 + code
    seq[0] = n
    cursor[0] = cursor[0] + 1
end
local function select_mode(m)
    if mode[0] == m then return end
    mode[0] = m
    emit(90+m)
end
function opencmu_select_atc()
    if not runtime_live() then select_mode(0); return end
    if mode[0] == 1 then select_mode(0) else select_mode(1) end
end
function opencmu_select_aoc()
    if not runtime_live() then select_mode(0); return end
    if mode[0] == 2 then select_mode(0) else select_mode(2) end
end
function opencmu_select_fmc() select_mode(0) end
function opencmu_key(code)
    if mode[0] ~= 0 and runtime_live() then emit(code) end
end
create_command("opencmu/cdu/atc", "OpenCMU: toggle ATC", "opencmu_select_atc()", "", "")
create_command("opencmu/cdu/comm", "OpenCMU: toggle AOC", "opencmu_select_aoc()", "", "")
create_command("opencmu/cdu/fmc", "OpenCMU: native FMC", "opencmu_select_fmc()", "", "")
create_command("opencmu/cdu/lsk1l", "OpenCMU: lsk1l", "opencmu_key(1)", "", "")
create_command("opencmu/cdu/lsk2l", "OpenCMU: lsk2l", "opencmu_key(2)", "", "")
create_command("opencmu/cdu/lsk3l", "OpenCMU: lsk3l", "opencmu_key(3)", "", "")
create_command("opencmu/cdu/lsk4l", "OpenCMU: lsk4l", "opencmu_key(4)", "", "")
create_command("opencmu/cdu/lsk5l", "OpenCMU: lsk5l", "opencmu_key(5)", "", "")
create_command("opencmu/cdu/lsk6l", "OpenCMU: lsk6l", "opencmu_key(6)", "", "")
create_command("opencmu/cdu/lsk1r", "OpenCMU: lsk1r", "opencmu_key(7)", "", "")
create_command("opencmu/cdu/lsk2r", "OpenCMU: lsk2r", "opencmu_key(8)", "", "")
create_command("opencmu/cdu/lsk3r", "OpenCMU: lsk3r", "opencmu_key(9)", "", "")
create_command("opencmu/cdu/lsk4r", "OpenCMU: lsk4r", "opencmu_key(10)", "", "")
create_command("opencmu/cdu/lsk5r", "OpenCMU: lsk5r", "opencmu_key(11)", "", "")
create_command("opencmu/cdu/lsk6r", "OpenCMU: lsk6r", "opencmu_key(12)", "", "")
create_command("opencmu/cdu/exec", "OpenCMU: exec", "opencmu_key(25)", "", "")
create_command("opencmu/cdu/prev", "OpenCMU: prev", "opencmu_key(28)", "", "")
create_command("opencmu/cdu/next", "OpenCMU: next", "opencmu_key(29)", "", "")
create_command("opencmu/cdu/digit1", "OpenCMU: digit1", "opencmu_key(30)", "", "")
create_command("opencmu/cdu/digit2", "OpenCMU: digit2", "opencmu_key(31)", "", "")
create_command("opencmu/cdu/digit3", "OpenCMU: digit3", "opencmu_key(32)", "", "")
create_command("opencmu/cdu/digit4", "OpenCMU: digit4", "opencmu_key(33)", "", "")
create_command("opencmu/cdu/digit5", "OpenCMU: digit5", "opencmu_key(34)", "", "")
create_command("opencmu/cdu/digit6", "OpenCMU: digit6", "opencmu_key(35)", "", "")
create_command("opencmu/cdu/digit7", "OpenCMU: digit7", "opencmu_key(36)", "", "")
create_command("opencmu/cdu/digit8", "OpenCMU: digit8", "opencmu_key(37)", "", "")
create_command("opencmu/cdu/digit9", "OpenCMU: digit9", "opencmu_key(38)", "", "")
create_command("opencmu/cdu/point", "OpenCMU: point", "opencmu_key(39)", "", "")
create_command("opencmu/cdu/digit0", "OpenCMU: digit0", "opencmu_key(40)", "", "")
create_command("opencmu/cdu/plusminus", "OpenCMU: plusminus", "opencmu_key(41)", "", "")
create_command("opencmu/cdu/a", "OpenCMU: a", "opencmu_key(42)", "", "")
create_command("opencmu/cdu/b", "OpenCMU: b", "opencmu_key(43)", "", "")
create_command("opencmu/cdu/c", "OpenCMU: c", "opencmu_key(44)", "", "")
create_command("opencmu/cdu/d", "OpenCMU: d", "opencmu_key(45)", "", "")
create_command("opencmu/cdu/e", "OpenCMU: e", "opencmu_key(46)", "", "")
create_command("opencmu/cdu/f", "OpenCMU: f", "opencmu_key(47)", "", "")
create_command("opencmu/cdu/g", "OpenCMU: g", "opencmu_key(48)", "", "")
create_command("opencmu/cdu/h", "OpenCMU: h", "opencmu_key(49)", "", "")
create_command("opencmu/cdu/i", "OpenCMU: i", "opencmu_key(50)", "", "")
create_command("opencmu/cdu/j", "OpenCMU: j", "opencmu_key(51)", "", "")
create_command("opencmu/cdu/k", "OpenCMU: k", "opencmu_key(52)", "", "")
create_command("opencmu/cdu/l", "OpenCMU: l", "opencmu_key(53)", "", "")
create_command("opencmu/cdu/m", "OpenCMU: m", "opencmu_key(54)", "", "")
create_command("opencmu/cdu/n", "OpenCMU: n", "opencmu_key(55)", "", "")
create_command("opencmu/cdu/o", "OpenCMU: o", "opencmu_key(56)", "", "")
create_command("opencmu/cdu/p", "OpenCMU: p", "opencmu_key(57)", "", "")
create_command("opencmu/cdu/q", "OpenCMU: q", "opencmu_key(58)", "", "")
create_command("opencmu/cdu/r", "OpenCMU: r", "opencmu_key(59)", "", "")
create_command("opencmu/cdu/s", "OpenCMU: s", "opencmu_key(60)", "", "")
create_command("opencmu/cdu/t", "OpenCMU: t", "opencmu_key(61)", "", "")
create_command("opencmu/cdu/u", "OpenCMU: u", "opencmu_key(62)", "", "")
create_command("opencmu/cdu/v", "OpenCMU: v", "opencmu_key(63)", "", "")
create_command("opencmu/cdu/w", "OpenCMU: w", "opencmu_key(64)", "", "")
create_command("opencmu/cdu/x", "OpenCMU: x", "opencmu_key(65)", "", "")
create_command("opencmu/cdu/y", "OpenCMU: y", "opencmu_key(66)", "", "")
create_command("opencmu/cdu/z", "OpenCMU: z", "opencmu_key(67)", "", "")
create_command("opencmu/cdu/space", "OpenCMU: space", "opencmu_key(68)", "", "")
create_command("opencmu/cdu/delete", "OpenCMU: delete", "opencmu_key(69)", "", "")
create_command("opencmu/cdu/slash", "OpenCMU: slash", "opencmu_key(70)", "", "")
create_command("opencmu/cdu/clear", "OpenCMU: clear", "opencmu_key(71)", "", "")

-- Exclusive native MENU routing. Only simulator CDU inputs are touched.
-- Negative leases verify the page. Only a positive lease can arm selectors.
local lease = create_dataref_table("opencmu/cdu/menu_lease", "Int")
local ready = create_dataref_table("opencmu/cdu/menu_ready", "Int")
lease[0] = 0; ready[0] = 0
local observed = 0
local observed_at = 0
local verified_token = 0
local armed_lease = false
local reserved_lease = false
local verification_loss = "missing negative verification"
local previous_lease_age = 0
local last_positive_rejection = -2
local logged_probe = false
local native_refs = {}
local held = {}
local function native_ref(path)
    if native_refs[path] then return native_refs[path] end
    local ok, ref = pcall(dataref_table, path)
    if ok and ref and ref.reference then native_refs[path] = ref; return ref end
    return nil
end
local expected = "        MCDU MENU       " .. string.rep(" ",24) ..
    "<FMC  <ACT>             " .. string.rep(" ",24*7) ..
    "               SETTINGS>" .. string.rep(" ",24*2)
local function native_menu()
    local ref = native_ref("1-sim/cduL/display/symbols")
    if not ref then return false end
    local ok, text = pcall(function() return ref[0] end)
    if not logged_probe then
        logMsg("OpenCMU native symbols probe: type="..type(text).." length="..(type(text)=="string" and #text or 0))
        logged_probe = true
    end
    if not ok or type(text) ~= "string" or #text < 312 then return false end
    -- FWL implementations that truncate binary strings fail closed here.
    local normalized = string.gsub(string.sub(text,1,312), "%z", " ")
    return normalized == expected
end
local function clear_menu_lease(reason)
    if reserved_lease or armed_lease then
        verification_loss = reason
        logMsg("OpenCMU MENU reservation cleared: "..reason.." token="..observed)
    end
    verified_token = 0; armed_lease = false; reserved_lease = false
    ready[0] = 0
end
local function lease_live()
    local n = lease[0]
    local now = os.time()
    -- Expire the previous authorization before considering a new token.
    -- A late positive renewal must never resurrect an expired overlay.
    if observed ~= 0 and now - observed_at >= 3 then
        clear_menu_lease("lease expired")
    end
    if n ~= observed then
        previous_lease_age = now - observed_at
        observed = n; observed_at = now
    end
    if n == 0 then clear_menu_lease("lease revoked") end
    return n ~= 0 and now - observed_at < 3
end
function opencmu_menu_tick()
    echo_probe()
    local runtime_ok = runtime_live()
    if not runtime_ok then
        if mode[0] ~= 0 then select_mode(0) end
        if runtime_was_live then logMsg("OpenCMU runtime heartbeat expired; native key mode restored") end
    elseif not runtime_was_live then
        logMsg("OpenCMU runtime heartbeat active")
    end
    runtime_was_live = runtime_ok
    -- Never write the native annunciator dataref. Native MSG remains independent.
    local native_msg = false
    local ref = native_ref("war/main/53")
    if ref then
        local ok, value = pcall(function() return ref[0] end)
        native_msg = ok and type(value) == "number" and value ~= 0
    end
    local cmu_msg = runtime_ok and runtime_status[0] % 2 == 1
    local msg = (native_msg or cmu_msg) and 1 or 0
    if combined_msg[0] ~= msg then combined_msg[0] = msg end
    local fresh_lease = lease_live()
    if not runtime_ok then clear_menu_lease("runtime heartbeat or bridge probe unavailable") end
    local live = runtime_ok and fresh_lease
    local native_valid = (live or observed > 0) and native_menu()
    local valid = live and mode[0] == 0 and native_valid
    if live and observed < 0 then
        armed_lease = false
        if not valid then verification_loss = "native MENU signature or mode changed" end
        if valid then verification_loss = nil end
        verified_token = valid and -observed or 0
        if valid and not reserved_lease then
            reserved_lease = true
            logMsg("OpenCMU MENU selectors reserved token="..observed)
        end
    elseif not valid then
        if verified_token > 0 then
            verification_loss = "native MENU signature or mode changed"
            logMsg("OpenCMU MENU verification lost: native page or mode changed token="..observed)
        end
        verified_token = 0
    elseif not armed_lease and verified_token == observed then
        armed_lease = true
        logMsg("OpenCMU MENU selectors armed token="..observed)
    end
    local value = valid and (observed < 0 or (armed_lease and verified_token > 0)) and observed or 0
    if ready[0] ~= value then ready[0] = value end
    local now = os.time()
    if observed > 0 and value == 0 and now - last_positive_rejection >= 2 then
        last_positive_rejection = now
        local reason = not runtime_ok and "runtime unhealthy"
            or not fresh_lease and "lease expired"
            or mode[0] ~= 0 and "CDU left native mode"
            or not native_valid and "native MENU signature invalid"
            or verification_loss or "positive token does not match verification"
        logMsg(string.format(
            "OpenCMU MENU positive not acknowledged: reason=%s observed=%d verified=%d lease_age=%ds previous_age=%ds armed=%s reserved=%s runtime=%s heartbeat_age=%ds probe_age=%ds native_menu=%s mode=%d",
            reason, observed, verified_token, now - observed_at, previous_lease_age,
            tostring(armed_lease), tostring(reserved_lease), tostring(runtime_ok),
            now - runtime_at, now - probe_at, tostring(native_valid), mode[0]))
    end
end
local paths = {[2]="757Avionics/CDU/LLSK2",[3]="757Avionics/CDU/LLSK3",
    [10]="757Avionics/CDU/RLSK4",[26]="757Avionics/CDU/mcdu_menu"}
function opencmu_route_press(code)
    if code == 10 then
        logMsg("OpenCMU 4R press: mode="..mode[0].." ready="..ready[0].." held="..tostring(held[code] ~= nil))
    end
    if held[code] then return end
    if not runtime_live() and mode[0] ~= 0 then select_mode(0) end
    if code == 26 then
        select_mode(0)
    elseif mode[0] ~= 0 then
        held[code] = true; emit(code); return
    elseif runtime_live() and lease_live() and reserved_lease then
        held[code] = true
        -- Reserve injected positions before the frame can arrive. A press
        -- during publication or on a stale overlay is dropped.
        -- Never forward a selector both to OpenCMU and to the aircraft.
        if observed > 0 and armed_lease and ready[0] > 0 and verified_token > 0 and native_menu() then
            logMsg("OpenCMU MENU selector routed code="..code.." token="..observed)
            ready[0] = 0
            verified_token = 0
            if code == 2 then select_mode(2)
            elseif code == 3 then select_mode(1)
            elseif code == 10 then
                -- A single event selects AOC bridge mode AND CONFIG.
                mode[0] = 2; emit(93)
                logMsg("OpenCMU CONFIG routed: sequence="..seq[0])
            end
        end
        return
    end
    local ref = native_ref(paths[code])
    if ref then
        local ok = pcall(function() ref[0] = 1 end)
        if ok then held[code] = ref end
    end
end
function opencmu_route_release(code)
    local ref = held[code]
    held[code] = nil
    if type(ref) == "table" then pcall(function() ref[0] = 0 end) end
end
function opencmu_route_cleanup()
    for code,_ in pairs(held) do opencmu_route_release(code) end
    ready[0] = 0
    echo[0] = 0
    runtime_status[0] = 0
    combined_msg[0] = 0
    select_mode(0)
end
for _, code in ipairs({2,3,10,26}) do
    create_command("opencmu/cdu/route"..code.."_press", "OpenCMU exclusive press "..code,
        "opencmu_route_press("..code..")", "", "")
    create_command("opencmu/cdu/route"..code.."_release", "OpenCMU exclusive release "..code,
        "opencmu_route_release("..code..")", "", "")
end
do_every_frame("opencmu_menu_tick()")
do_on_exit("opencmu_route_cleanup()")

logMsg("OpenCMU v0.7.4d router alpha: command bridge loaded")
