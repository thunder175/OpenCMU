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
    from opencmu.interfaces.lua_bridge import Bridge, MODE_REF, SEQ_REF, CURSOR_REF, SLOT_REFS
    from opencmu.interfaces.menu_lease import eligible

class RouterTests(unittest.TestCase):
    def test_config_route(self):
        s=Session(lambda:None,link=Fake())
        state=SimpleNamespace(app=s.cdu,current=s.render,changed=asyncio.Event(),menu_changed=asyncio.Event(),mode='AOC',withdraw_overlay=lambda:None)
        b=Bridge(state)
        b.update({MODE_REF:0,SEQ_REF:0,CURSOR_REF:0,**{k:0 for k in SLOT_REFS}})
        b.update({MODE_REF:2,SEQ_REF:2,CURSOR_REF:2,SLOT_REFS[0]:192,SLOT_REFS[1]:293})
        self.assertEqual((s.cdu.mode,s.cdu.screen),(2,'SYSTEM CONFIG'))
        s.key(1);self.assertEqual(s.cdu.screen,'STATUS')
        s.key(6);self.assertEqual(s.cdu.screen,'SYSTEM CONFIG')
        s.key(6);self.assertEqual((s.cdu.mode,s.cdu.screen),(2,'HOME'))
        b.update({MODE_REF:0,SEQ_REF:3,CURSOR_REF:3,SLOT_REFS[2]:390});self.assertEqual(s.cdu.mode,0)
    def test_single_config_event_split_updates(self):
        s=Session(lambda:None,link=Fake())
        state=SimpleNamespace(app=s.cdu,current=s.render,changed=asyncio.Event(),menu_changed=asyncio.Event(),mode='AOC',withdraw_overlay=lambda:None)
        b=Bridge(state)
        b.update({MODE_REF:0,SEQ_REF:0,CURSOR_REF:0,**{k:0 for k in SLOT_REFS}})
        b.update({MODE_REF:2});self.assertEqual(s.cdu.mode,0)
        b.update({SEQ_REF:1,CURSOR_REF:1});self.assertEqual(s.cdu.mode,0)
        b.update({SLOT_REFS[0]:193});self.assertEqual((s.cdu.mode,s.cdu.screen),(2,'SYSTEM CONFIG'))
        self.assertTrue(state.menu_changed.is_set())
        b.update({SEQ_REF:1,CURSOR_REF:1});self.assertEqual(len(s.cdu.stack),1)
        b.update({MODE_REF:0,SEQ_REF:2,CURSOR_REF:2,SLOT_REFS[1]:290});self.assertEqual(s.cdu.mode,0)
        b.update({SEQ_REF:3,CURSOR_REF:3,SLOT_REFS[2]:393});self.assertEqual((s.cdu.mode,s.cdu.screen),(2,'SYSTEM CONFIG'))
        b.update({MODE_REF:2});self.assertEqual(s.cdu.screen,'SYSTEM CONFIG')
    def test_overlay_opt_in_and_conditions(self):
        with tempfile.TemporaryDirectory() as d:
            s=SimpleNamespace(link=SimpleNamespace(root=Path(d)),bridge_ready=True,display_ready=True,display_reset=None,app=SimpleNamespace(mode=0),native=synthetic_menu())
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


class RolloverTests(unittest.TestCase):
    def setUp(self):
        self.app = SimpleNamespace(mode=0, key=unittest.mock.Mock())
        self.app.select = lambda mode: setattr(self.app, 'mode', mode)
        self.state = SimpleNamespace(app=self.app, changed=asyncio.Event(),
            menu_changed=asyncio.Event(), mode='FMC', withdraw_overlay=lambda: None)
        self.bridge = Bridge(self.state)
        self.bridge.update({MODE_REF: 2, SEQ_REF: 99999, CURSOR_REF: 99999,
                            **dict.fromkeys(SLOT_REFS, 0)})

    def test_rollover_waits_for_split_updates_and_orders_both_sides(self):
        self.bridge.update({SEQ_REF: 1})
        self.bridge.update({CURSOR_REF: 100001})
        self.bridge.update({SLOT_REFS[0]: 143})
        self.app.key.assert_not_called()
        self.bridge.update({SLOT_REFS[15]: 10000042})
        self.assertEqual(self.app.key.call_args_list, [unittest.mock.call(42), unittest.mock.call(43)])
        self.bridge.update({SEQ_REF: 1, CURSOR_REF: 100001, SLOT_REFS[0]: 143})
        self.assertEqual(self.app.key.call_count, 2)

    def test_rollover_with_slot_first(self):
        self.bridge.update({SEQ_REF: 100000, CURSOR_REF: 100000, SLOT_REFS[15]: 10000042})
        self.bridge.update({SLOT_REFS[0]: 143})
        self.bridge.update({CURSOR_REF: 100001})
        self.assertEqual(self.app.key.call_count, 1)
        self.bridge.update({SEQ_REF: 1})
        self.assertEqual(self.app.key.call_args_list, [unittest.mock.call(42), unittest.mock.call(43)])

    def test_restart_and_reconnect_do_not_replay(self):
        self.bridge.update({SEQ_REF: 1, SLOT_REFS[0]: 143})
        with self.assertRaisesRegex(RuntimeError, 'cursor reset'):
            self.bridge.update({CURSOR_REF: 1, MODE_REF: 0})
        self.app.key.assert_not_called()
        reconnect = Bridge(self.state)
        reconnect.update({MODE_REF: 2, SEQ_REF: 1, CURSOR_REF: 100001,
                          **(dict.fromkeys(SLOT_REFS, 0) | {SLOT_REFS[0]: 143})})
        self.app.key.assert_not_called()
        reconnect.update({SEQ_REF: 2, CURSOR_REF: 100002, SLOT_REFS[1]: 244})
        self.app.key.assert_called_once_with(44)
