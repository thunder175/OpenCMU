"""Regression checks for the new physical CONFIG event and opt-in lease."""
import asyncio, json, tempfile, unittest, sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
from opencmu.core.session import Session
from opencmu.aircraft.flightfactor_menu import synthetic_menu
from tests.test_core import Fake

stub=ModuleType('opencmu.aircraft.flightfactor');stub.ff=SimpleNamespace()
with patch.dict(sys.modules,{'opencmu.aircraft.flightfactor':stub}):
    from opencmu.interfaces.lua_bridge import Bridge, MODE_REF, SEQ_REF, SLOT_REFS
    from opencmu.interfaces import menu_lease
    from opencmu.interfaces.menu_lease import eligible, watch_menu_lease

class RouterTests(unittest.TestCase):
    def test_config_route(self):
        s=Session(lambda:None,link=Fake())
        state=SimpleNamespace(app=s.cdu,current=s.render,changed=asyncio.Event(),mode='AOC')
        b=Bridge(state)
        b.update({MODE_REF:0,SEQ_REF:0,**{k:0 for k in SLOT_REFS}})
        b.update({MODE_REF:2,SEQ_REF:2,SLOT_REFS[0]:192,SLOT_REFS[1]:293})
        self.assertEqual((s.cdu.mode,s.cdu.screen),(2,'SYSTEM CONFIG'))
        s.key(1);self.assertEqual(s.cdu.screen,'STATUS')
        s.key(6);self.assertEqual(s.cdu.screen,'SYSTEM CONFIG')
        s.key(6);self.assertEqual((s.cdu.mode,s.cdu.screen),(2,'HOME'))
        b.update({MODE_REF:0,SEQ_REF:3,SLOT_REFS[2]:390});self.assertEqual(s.cdu.mode,0)
    def test_single_config_event_split_updates(self):
        s=Session(lambda:None,link=Fake())
        state=SimpleNamespace(app=s.cdu,current=s.render,changed=asyncio.Event(),menu_changed=asyncio.Event(),mode='AOC')
        b=Bridge(state)
        b.update({MODE_REF:0,SEQ_REF:0,**{k:0 for k in SLOT_REFS}})
        b.update({MODE_REF:2});self.assertEqual(s.cdu.mode,0)
        b.update({SEQ_REF:1});self.assertEqual(s.cdu.mode,0)
        b.update({SLOT_REFS[0]:193});self.assertEqual((s.cdu.mode,s.cdu.screen),(2,'SYSTEM CONFIG'))
        self.assertTrue(state.menu_changed.is_set())
        b.update({SEQ_REF:1});self.assertEqual(len(s.cdu.stack),1)
        b.update({MODE_REF:0,SEQ_REF:2,SLOT_REFS[1]:290});self.assertEqual(s.cdu.mode,0)
        b.update({SEQ_REF:3,SLOT_REFS[2]:393});self.assertEqual((s.cdu.mode,s.cdu.screen),(2,'SYSTEM CONFIG'))
        b.update({MODE_REF:2});self.assertEqual(s.cdu.screen,'SYSTEM CONFIG')
    def test_overlay_opt_in_and_conditions(self):
        with tempfile.TemporaryDirectory() as d:
            s=SimpleNamespace(link=SimpleNamespace(root=Path(d)),bridge_ready=True,display_ready=True,app=SimpleNamespace(mode=0),native=synthetic_menu())
            self.assertFalse(eligible(s))
            (Path(d)/'enable_native_menu.flag').touch();self.assertTrue(eligible(s))
            for name in ('bridge_ready','display_ready'):
                setattr(s,name,False);self.assertFalse(eligible(s));setattr(s,name,True)
            s.app.mode=2;self.assertFalse(eligible(s));s.app.mode=0
            s.native='other page';self.assertFalse(eligible(s))
    def test_exclusive_project(self):
        p=Path(__file__).resolve().parents[1]/'tests'/'fixtures'/'router_current.json'
        project=json.loads(p.read_text())
        items=next(x['ConfigItems'] for x in project['ConfigFiles'] if x['Label']=='CDU')
        for code in (2,3,10,26):
            rows=[c for c in items if c.get('Controller',{}).get('Name')=='WINWING PFP-4-CAPTAIN' and c.get('Device',{}).get('Name')==f'Button {code}' and c['Active']]
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['Preconditions'],[])
            for action,edge in [('onPress','press'),('onRelease','release')]:
                self.assertEqual(rows[0]['button'][action]['Path'],f'opencmu/cdu/route{code}_{edge}')


class LeaseWakeTests(unittest.IsolatedAsyncioTestCase):
    async def test_menu_wake_and_ack_retry(self):
        import time
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'enable_native_menu.flag').touch()
            state=SimpleNamespace(link=SimpleNamespace(root=p),bridge_ready=True,display_ready=True,
                app=SimpleNamespace(mode=2),native=synthetic_menu(),overlay_ready=False,
                changed=asyncio.Event(),menu_changed=asyncio.Event())
            sent=[]
            def exchange(base,ids,token):
                sent.append(token)
                return sent[-2] if len(sent)>1 and token else 0
            with patch.object(menu_lease,'discover',return_value=('mock',{})), patch.object(menu_lease,'exchange',side_effect=exchange):
                task=asyncio.create_task(watch_menu_lease(state))
                try:
                    await asyncio.sleep(.02)
                    self.assertFalse(sent)
                    start=time.monotonic(); state.app.mode=0; state.menu_changed.set()
                    await asyncio.wait_for(state.changed.wait(),1)
                    self.assertTrue(state.overlay_ready)
                    self.assertGreaterEqual(len(sent),2)
                    # Test behavior, not a hard hardware latency guarantee.
                    self.assertLess(time.monotonic()-start,.24)
                    state.changed.clear();state.app.mode=2;state.menu_changed.set()
                    await asyncio.wait_for(state.changed.wait(),1)
                    self.assertFalse(state.overlay_ready);self.assertEqual(sent[-1],0)
                finally:
                    task.cancel();await asyncio.gather(task,return_exceptions=True)
