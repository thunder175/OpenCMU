import json, unittest
from pathlib import Path
from opencmu.aircraft.flightfactor_menu import enhance, synthetic_menu, row_text, capture_menu
from opencmu.core.session import Session
from tests.test_core import Fake

class MenuTests(unittest.TestCase):
    def test_overlay_preserves_native_cells(self):
        raw=Path(__file__).with_name("native_menu_fixture.json").read_text(); result=enhance(raw)
        self.assertTrue(result.enabled)
        old=json.loads(raw)['Data']; new=json.loads(result.display)['Data']
        self.assertEqual(row_text(new,4).strip(),'<ACARS')
        self.assertEqual(row_text(new,6).strip(),'<ATC')
        self.assertEqual(row_text(new,8).strip(),'CONFIG>')
        for i,(a,b) in enumerate(zip(old,new)):
            if i not in set(range(96,102))|set(range(144,148))|set(range(209,216)):
                self.assertEqual(a,b)
        self.assertEqual(result.route(1,raw),'native')
        self.assertEqual(result.route(11,raw),'native')
        self.assertEqual(result.route(12,raw),'native')
        self.assertEqual(result.route(2,raw),'acars')
        self.assertEqual(result.route(3,raw),'atc')
        self.assertEqual(result.route(10,raw),'config')
        self.assertEqual(result.route(10,'changed'),'stale')
        self.assertEqual(result.route(2,'changed'),'stale')
    def test_refuse_collision_or_wrong_page(self):
        for index in (0,48,72,96,119,120,144,192,209,215,216,240,257,263,288):
            msg=json.loads(synthetic_menu()); msg['Data'][index]=['X','g',0]
            raw=json.dumps(msg); result=enhance(raw)
            self.assertFalse(result.enabled); self.assertEqual(result.display,raw)
            self.assertEqual(result.route(2,raw),'native')
        for raw in ('garbage','{}','[]','null','{"Target":"Display","Data":[]}'):
            self.assertFalse(enhance(raw).enabled)
    def test_capture_redacts_scratchpad(self):
        msg=json.loads(synthetic_menu()); msg['Data'][312]=['X','g',0]
        new=json.loads(capture_menu(json.dumps(msg)))['Data']
        self.assertEqual(new[:312],msg['Data'][:312]); self.assertEqual(new[312:],[[]]*24)
        self.assertIsNone(capture_menu('{}'))
    def test_standalone_menu(self):
        session=Session(lambda:None,link=Fake()); session.menu()
        cells=json.loads(session.render())['Data']
        self.assertEqual(row_text(cells,0).strip(),'MENU')
        self.assertEqual(row_text(cells,2).strip(),'')
        self.assertEqual(row_text(cells,4).strip(),'<ACARS')
        self.assertEqual(row_text(cells,6).strip(),'<ATC')
        self.assertEqual(row_text(cells,8).strip(),'CONFIG>')
        self.assertEqual(row_text(cells,10).strip(),'')
        self.assertEqual(row_text(cells,12).strip(),'')
        session.key(1); session.key(12); self.assertEqual(session.cdu.screen,'SYSTEM MENU')
        session.key(11); self.assertEqual(session.cdu.screen,'SYSTEM MENU')
        session.key(10); self.assertEqual(session.cdu.screen,'SYSTEM CONFIG')
        session.key(1); self.assertEqual(session.cdu.screen,'STATUS')
        session.key(6); session.key(6); self.assertEqual(session.cdu.screen,'SYSTEM MENU')
        session.key(2); self.assertEqual(session.cdu.screen,'HOME')
        session.cdu.fields['flight']='TEST123'; session.menu(); session.key(3)
        self.assertEqual(session.cdu.screen,'ATC HOME'); self.assertEqual(session.cdu.fields['flight'],'TEST123')
        self.assertTrue(session.msg)

    def test_actual_capture_signature_and_preview(self):
        raw=Path(__file__).with_name('native_menu_fixture.json').read_text()
        cells=json.loads(raw)['Data']
        self.assertEqual(cells,json.loads(synthetic_menu())['Data'])
        self.assertEqual(cells,json.loads(capture_menu(raw))['Data'])
        self.assertEqual(row_text(cells,10),'               SETTINGS>')
        msg=json.loads(raw); msg['Data'][312]=['Z','g',0]
        result=enhance(json.dumps(msg)); self.assertTrue(result.enabled)
        self.assertEqual(json.loads(result.display)['Data'][312],['Z','g',0])
        self.assertIsNone(capture_menu(json.dumps({'Target':'Display','Data':[[]]*336})))
