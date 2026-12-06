local refs, commands = {}, {}
local t = 100
os.time = function() return t end
function create_dataref_table(name, _) local r={reference=name,[0]=0}; refs[name]=r; return r end
function dataref_table(name) return assert(refs[name], name) end
function create_command(name, desc, begin, cont, finish) commands[name]=begin end
function do_every_frame(_) end
function do_on_exit(_) end
local logs = {}
function logMsg(msg) logs[#logs+1] = msg end
local expected = '        MCDU MENU       '..string.rep(' ',24)..'<FMC  <ACT>             '..string.rep(' ',24*7)..'               SETTINGS>'..string.rep(' ',24*2)
assert(#expected==312)
local symbols={reference='symbols',[0]=expected..string.rep(' ',24)}
refs['1-sim/cduL/display/symbols']=symbols
for _,name in ipairs({'LLSK2','LLSK3','RLSK4','mcdu_menu'}) do refs['757Avionics/CDU/'..name]={reference=name,[0]=0} end
refs['war/main/53']={reference='war/main/53',[0]=0}
dofile('hardware/flywithlua/OpenCMU.lua')
local function ref(name) return refs['opencmu/cdu/'..name] end
local function native(name) return refs['757Avionics/CDU/'..name][0] end
local function press(n) assert(load(commands['opencmu/cdu/route'..n..'_press']))() end
local function release(n) assert(load(commands['opencmu/cdu/route'..n..'_release']))() end
-- Initial native-only operation and independent native annunciator.
local lamp=ref('msg_combined')
refs['war/main/53'][0]=1;opencmu_menu_tick();assert(lamp[0]==1)
refs['war/main/53'][0]=0;opencmu_menu_tick();assert(lamp[0]==0)
opencmu_select_aoc();assert(ref('mode')[0]==0)
ref('runtime_status')[0]=2
ref('bridge_probe')[0]=100;opencmu_menu_tick();assert(ref('bridge_echo')[0]==-100)
opencmu_select_aoc();assert(ref('mode')[0]==0)
ref('bridge_probe')[0]=101;opencmu_menu_tick();assert(ref('bridge_echo')[0]==101)
-- ordinary native press/release
press(2); assert(native('LLSK2')==1); release(2); assert(native('LLSK2')==0)
-- lease with unverified page must not swallow native input
symbols[0]='';ref('menu_lease')[0]=1;opencmu_menu_tick();assert(ref('menu_ready')[0]==0)
press(3);assert(native('LLSK3')==1);release(3);assert(native('LLSK3')==0)
-- Direct positive leases (older Python) cannot arm, even with a valid signature.
symbols[0]=expected..string.rep(' ',24);ref('menu_lease')[0]=2;opencmu_menu_tick();assert(ref('menu_ready')[0]==0)
-- A native press made before verification still releases to its recipient.
press(2);assert(native('LLSK2')==1)
ref('menu_lease')[0]=-2;opencmu_menu_tick();assert(ref('menu_ready')[0]==-2)
release(2);assert(native('LLSK2')==0)
-- Reserved keys are suppressed during publication and until Lua arms them.
press(2);assert(native('LLSK2')==0 and ref('mode')[0]==0)
release(2)
ref('menu_lease')[0]=2
press(2);assert(native('LLSK2')==0 and ref('mode')[0]==0)
opencmu_menu_tick();assert(ref('menu_ready')[0]==2)
press(2);assert(ref('mode')[0]==0);release(2)
press(2);assert(ref('mode')[0]==2 and native('LLSK2')==0);release(2)
-- app-mode keys still emit ordinary ring events
press(3);release(3);assert(ref('event02')[0]==203)
-- physical MENU resets and forwards real menu press/release
press(26);assert(ref('mode')[0]==0 and native('mcdu_menu')==1);release(26);assert(native('mcdu_menu')==0)
-- CONFIG uses one event 93; native key is not written
local before_config=ref('sequence')[0]
ref('menu_lease')[0]=-3;opencmu_menu_tick();ref('menu_lease')[0]=3;opencmu_menu_tick();press(10);release(10);assert(ref('mode')[0]==2 and native('RLSK4')==0)
local seq=ref('sequence')[0];assert(seq==before_config+1);assert(ref(string.format('event%02d',((seq-1)%16)+1))[0]==seq*100+93)
press(26);release(26)
-- stale native page with existing lease drops ambiguous press, never routes both
ref('menu_lease')[0]=-4;opencmu_menu_tick();ref('menu_lease')[0]=4;opencmu_menu_tick();symbols[0]='not menu';opencmu_menu_tick();press(2);release(2);assert(ref('mode')[0]==0 and native('LLSK2')==0)
-- expiry restores native
 t=103;opencmu_menu_tick();press(2);assert(native('LLSK2')==1);release(2);assert(native('LLSK2')==0)
-- Renew verification during a slow frame publication, then arm only the
-- verified token. A late positive renewal cannot bypass lease expiry even
-- when the probe and runtime heartbeat remain fresh.
symbols[0]=expected..string.rep(' ',24)
ref('bridge_probe')[0]=201;ref('runtime_status')[0]=18
ref('menu_lease')[0]=-5;opencmu_menu_tick();assert(ref('menu_ready')[0]==-5)
t=105;ref('bridge_probe')[0]=202;ref('runtime_status')[0]=20
ref('menu_lease')[0]=-6;opencmu_menu_tick();assert(ref('menu_ready')[0]==-6)
press(2);assert(native('LLSK2')==0);release(2)
t=106;ref('menu_lease')[0]=6;opencmu_menu_tick();assert(ref('menu_ready')[0]==6)
t=109;ref('bridge_probe')[0]=203;ref('runtime_status')[0]=22
ref('menu_lease')[0]=7;opencmu_menu_tick();assert(ref('menu_ready')[0]==0)
assert(string.find(logs[#logs], "reason=lease expired observed=7 verified=0", 1, true))
assert(string.find(logs[#logs], "armed=false reserved=false runtime=true", 1, true))
assert(string.find(logs[#logs], "native_menu=true", 1, true))
local count_before = #logs
opencmu_menu_tick();opencmu_menu_tick();assert(#logs==count_before)
press(2);assert(native('LLSK2')==1 and ref('mode')[0]==0);release(2)
-- Losing the native signature after verification requires a fresh negative
-- handshake even if the signature returns before the positive write.
t=111;ref('bridge_probe')[0]=204;ref('runtime_status')[0]=24
ref('menu_lease')[0]=-8;opencmu_menu_tick();assert(ref('menu_ready')[0]==-8)
symbols[0]='transient page';opencmu_menu_tick()
symbols[0]=expected..string.rep(' ',24)
ref('menu_lease')[0]=8;opencmu_menu_tick();assert(ref('menu_ready')[0]==0)
assert(string.find(logs[#logs], "reason=native MENU signature or mode changed", 1, true))
-- A fresh subscription probe alone cannot replace a stale runtime heartbeat.
t=114;ref('bridge_probe')[0]=205;ref('menu_lease')[0]=9
opencmu_menu_tick();assert(ref('bridge_echo')[0]==205 and ref('menu_ready')[0]==0)
assert(string.find(logs[#logs], "reason=runtime unhealthy", 1, true))
-- Heartbeat and MSG truth table: native OR OpenCMU, not dependent on menu or mode.
ref('bridge_probe')[0]=102;ref('runtime_status')[0]=4;opencmu_menu_tick();assert(lamp[0]==0)
ref('runtime_status')[0]=7;opencmu_menu_tick();assert(lamp[0]==1)
refs['war/main/53'][0]=1;opencmu_menu_tick();assert(lamp[0]==1)
ref('runtime_status')[0]=8;opencmu_menu_tick();assert(lamp[0]==1)
refs['war/main/53'][0]=0;opencmu_menu_tick();assert(lamp[0]==0)
ref('runtime_status')[0]=11;opencmu_menu_tick();opencmu_select_aoc();assert(ref('mode')[0]==2 and lamp[0]==1)
t=t+3;opencmu_menu_tick();assert(ref('mode')[0]==0 and lamp[0]==0 and ref('menu_ready')[0]==0)
opencmu_select_atc();assert(ref('mode')[0]==0)
refs['war/main/53'][0]=1;opencmu_menu_tick();assert(lamp[0]==1)
ref('bridge_probe')[0]=103;ref('runtime_status')[0]=12;opencmu_menu_tick();opencmu_select_atc();assert(ref('mode')[0]==1)
ref('runtime_status')[0]=0;opencmu_menu_tick();assert(ref('mode')[0]==0 and lamp[0]==1)
press(2);assert(native('LLSK2')==1);release(2);assert(native('LLSK2')==0)
-- Crossing the wire wrap preserves the previous slot and advances the cursor.
ref('runtime_status')[0]=14;opencmu_menu_tick();opencmu_select_aoc()
ref('sequence')[0]=99999;ref('event_cursor')[0]=99999
opencmu_key(42);opencmu_key(43)
assert(ref('sequence')[0]==1 and ref('event_cursor')[0]==100001)
assert(ref('event16')[0]==10000042 and ref('event01')[0]==143)
-- A fresh display heartbeat alone cannot keep routing live after probes stop.
t=t+3;ref('runtime_status')[0]=16;opencmu_menu_tick()
assert(ref('mode')[0]==0 and ref('menu_ready')[0]==0 and lamp[0]==1)
dofile('hardware/flywithlua/OpenCMU.lua')
assert(ref('sequence')[0]==0 and ref('event_cursor')[0]==0 and ref('bridge_echo')[0]==0)
print('Lua router, rollover and heartbeat/MSG mock PASS')
