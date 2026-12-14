"""Local integration tests; no Hoppie traffic or real credentials."""
import asyncio
import tempfile
import time
import tkinter as tk
from pathlib import Path
from opencmu.interfaces.softcdu import Emulator


def exercise(live):
    loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop)
    calls=[]
    def mock(code,owner,kind,peer,body):
        assert code=='FAKE-TEST-KEY'
        calls.append((owner,kind,peer,body))
        if kind=='inforeq': return [('SERVER','INFO','MOCK WEATHER')]
        if kind=='poll': return [('TESTPAL','TELEX','MOCK REPLY'),('MOCK','CPDLC','INERT TEST RECORD')]
        return []
    with tempfile.TemporaryDirectory() as path:
        root=tk.Tk()
        app=Emulator(root,loop,Path(path),live=live,credential='FAKE-TEST-KEY',exchange=mock)
        def wait():
            end=time.monotonic()+5
            while app.link.busy and time.monotonic()<end:
                root.update(); time.sleep(.01)
            assert not app.link.busy, 'timed out'
            root.update()
            assert not app.link.error, app.link.error
        def typechars(s):
            from opencmu.core.keys import CHARS
            reverse={v:k for k,v in CHARS.items()}
            for c in s: app.key(reverse[c])
        try:
            assert not calls and not app.link.active
            assert app.link.mode==('live' if live else 'demo')
            assert app.cdu.screen=='SYSTEM MENU'
            app.key(1); app.key(12); assert app.cdu.screen=='SYSTEM MENU'
            app.key(10); assert app.cdu.screen=='SYSTEM CONFIG'
            app.key(1); assert app.cdu.screen=='STATUS'
            app.key(6); app.key(6); assert app.cdu.screen=='SYSTEM MENU'
            app.key(2); assert app.cdu.screen=='HOME'
            app.key(11); typechars('CMUTST1'); app.key(1); app.key(11); wait()
            assert app.link.status==('LINK READY' if live else 'DEMO ONLINE')
            app.key(6); app.key(8); app.key(10); app.key(1)
            typechars('KSBD'); app.key(1); app.link.last_request=0; app.key(11); wait()
            assert any(m['kind']=='INFO' for m in app.link.history)
            app.key(6); app.key(9); app.key(4); typechars('TESTPAL'); app.key(1)
            app.key(8); typechars('HELLO TEST'); app.key(1); app.key(11)
            app.link.last_request=0; app.key(11); app.key(11); wait()
            assert any(m['direction']=='TX' and m['body']=='HELLO TEST' for m in app.link.history)
            assert not any(app.cdu.drafts['TELEX'])
            assert app.cdu.recipients['TELEX']=='TESTPAL'
            if live:
                app.link.last_request=0; assert not app.link.submit('poll'); wait()
                assert [c[1] for c in calls]==['ping','inforeq','telex','poll']
                assert app.link.history[-1]['body']=='MOCK REPLY'
                assert [m['kind'] for m in app.link.dispatcher.held]==['CPDLC']
                assert not app.cdu.atc.service.messages and not app.cdu.atc.service.active
                count=len(app.link.history); app.inject(); assert len(app.link.history)==count
                app.cdu.open_message(app.link.history[-1])
                app.key(12)
                assert app.cdu.screen=='TELEX'
                assert app.cdu.recipients['TELEX']=='TESTPAL'
                assert app.link.recent_recipients.entries==('TESTPAL',)
                app.key(8); typechars('TEST REPLY'); app.key(1); app.key(11)
                app.link.last_request=0; app.key(11); app.key(11); wait()
                assert calls[-1]==('CMUTST1','telex','TESTPAL','TEST REPLY')
                assert not any(app.cdu.drafts['TELEX'])
                app.key(7); assert app.cdu.recipients['TELEX']=='TESTPAL'
                app.key(6); assert app.cdu.screen=='DETAIL' and app.cdu.selected['body']=='MOCK REPLY'
            else:
                assert not calls; assert app.link.history[-1]['body']=='LOCAL ECHO: HELLO TEST'
            app.menu(); app.key(3); assert app.cdu.screen=='ATC HOME'
            assert app.link.active and app.cdu.fields['flight']=='CMUTST1'
            app.menu(); app.key(2); assert app.cdu.screen=='HOME'
            assert app.cdu.unread()
            assert app.msg.cget('fg')=='#ffc45b'
            app.key(11); app.key(11); wait()
            assert not app.link.active and app.link.next_poll is None
            assert 'FAKE-TEST-KEY' not in (Path(path)/'history.json').read_text()
        finally:
            app.close(); loop.run_until_complete(loop.shutdown_default_executor()); loop.close()
    print(('LIVE MOCK' if live else 'OFFLINE')+' PASS')

def exercise_integrated():
    loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop)
    with tempfile.TemporaryDirectory() as path:
        root=tk.Tk()
        app=Emulator(root,loop,Path(path),integrated_preview=True)
        try:
            assert app.overlay.enabled
            app.key(1); assert app.native_page=='FMC' and app.cdu.mode==0
            app.menu(); app.key(12); assert app.native_page=='MENU'
            app.key(11); assert app.native_page=='SETTINGS'
            app.menu(); app.key(10); assert app.cdu.screen=='SYSTEM CONFIG'
            app.key(10); app.key(2); app.key(11)
            assert app.cdu.screen == 'CONFIG SAVE'
            app.key(12)
            assert app.cdu.screen == 'SYSTEM CONFIG' and not (Path(path)/'config.json').exists()
            app.key(1); assert app.cdu.screen=='STATUS'
            app.key(6); app.key(6); assert app.cdu.mode==0 and app.overlay.enabled
            app.key(2); assert app.cdu.screen=='HOME'
            app.cdu.fields['flight']='CMUTST1'
            app.menu(); app.key(3); assert app.cdu.screen=='ATC HOME'
            assert app.cdu.fields['flight']=='CMUTST1'
            app.menu(); assert app.cdu.mode==0 and app.overlay.enabled
        finally:
            app.close(); loop.run_until_complete(loop.shutdown_default_executor()); loop.close()
    print('INTEGRATED SYNTHETIC GUI PASS')

def exercise_atc():
    loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop)
    with tempfile.TemporaryDirectory() as path:
        root=tk.Tk(); app=Emulator(root,loop,Path(path))
        from opencmu.core.keys import CHARS
        rev={v:k for k,v in CHARS.items()}
        def typechars(text):
            for c in text: app.key(rev[c])
        try:
            app.key(3); assert app.cdu.atc.screen=='LOGON'
            typechars('DEMO'); app.key(1); typechars('CPXTST1'); app.key(2); app.key(7)
            assert app.cdu.atc.service.active and app.msg.cget('fg')=='#ffc45b'
            app.key(6); app.key(11); app.key(4); app.key(7)
            while app.cdu.atc.page<len(app.cdu.atc.body_pages())-1: app.key(29)
            app.key(5); assert app.cdu.atc.screen=='VERIFY RESPONSE'; app.key(11)
            assert app.cdu.atc.selected.status=='WILCO'
            app.key(12); app.key(9); assert app.cdu.atc.selected.status=='INFO'
            assert app.msg.cget('fg')!='#ffc45b'
            app.menu(); app.key(2); assert app.cdu.atc.service.active
            app.menu(); app.key(3); assert app.cdu.atc.screen=='INDEX'
            app.key(2); app.key(7); app.key(11)
            assert app.cdu.atc.screen == 'VERIFY REQUEST'
            app.key(11); app.key(7)
            assert app.cdu.atc.selected.status == 'PENDING'
            app.key(5)
            assert app.cdu.atc.selected.status == 'ACCEPTED'
            assert app.msg.cget('fg') == '#ffc45b'
            app.key(12); app.key(7)
            assert app.cdu.atc.selected.body == 'SIM REQUEST ACCEPTED'
            assert app.msg.cget('fg') != '#ffc45b'
            app.key(12); app.key(6)
            app.key(2); app.key(1); app.key(2)
            typechars('380'); app.key(1); app.key(10); app.key(12)
            assert app.cdu.atc.request_draft.body == 'REQUEST CLIMB TO FL380\nDUE TO WEATHER'
            app.key(11); app.key(6); app.key(8); app.key(10); app.key(12)
            assert app.cdu.atc.request_draft.body == 'WHEN CAN WE EXPECT BACK ON ROUTE'
            app.key(6); app.key(6); app.key(3); app.key(4); app.key(10); app.key(1)
            typechars('350'); app.key(1); app.key(12); app.key(11)
            assert app.cdu.atc.service.messages[-1].body == 'PRESENT ALTITUDE FL350'
            app.key(6)
            app.key(7)
            assert app.cdu.atc.screen == 'POS RPT'
            for key, text in ((1,'FIX1'), (7,'2359'), (2,'350'), (8,'.80'), (3,'FIX2'), (9,'0015'), (4,'FIX3')):
                typechars(text)
                app.key(key)
            app.key(12)
            assert app.cdu.atc.screen == 'VERIFY POS'
            app.key(11)
            assert app.cdu.atc.service.messages[-1].body.startswith('LOCAL POS REPORT')
            app.key(5); app.key(10)
            assert app.cdu.atc.screen == 'ADS LAB'
            app.key(7); app.key(11)
            assert app.cdu.atc.service.periodic.state == 'PENDING'  # no telemetry
            app.key(5); app.key(6)
            app.key(7); app.key(11); assert not app.cdu.atc.service.active
            assert not app.link.active
        finally:
            app.close(); loop.run_until_complete(loop.shutdown_default_executor()); loop.close()
    print('LOCAL ATC GUI PASS')

def exercise_mock_atc():
    loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop)
    with tempfile.TemporaryDirectory() as path:
        root=tk.Tk(); app=Emulator(root,loop,Path(path),mock_atc=True)
        a=app.cdu.atc; svc=a.service
        try:
            app.key(3); app.cdu.scratch='DEMO'; app.key(1)
            app.cdu.scratch='TEST1'; app.key(2); app.key(7)
            assert svc.active and 'MOCK ATC' in root.title()
            app.key(6); app.key(3); app.key(10); assert not svc.online
            app.key(1); assert len(svc.messages)==1
            app.key(3); app.key(10); assert svc.online and len(svc.messages)==2
            app.key(4); assert svc.duplicates==1 and len(svc.messages)==2
            app.key(11); app.key(6); app.key(4); app.key(7)
            while a.page<len(a.body_pages())-1: app.key(29)
            app.key(5); assert a.screen=='VERIFY RESPONSE'
            app.key(11); assert a.screen=='VERIFY RESPONSE' and svc.error=='MOCK ACK LOST - RETRY'
            app.key(11); assert a.selected.status=='WILCO'
            app.key(12); app.key(6); app.key(5); app.key(7); app.key(11)
            assert not svc.active
        finally:
            app.close(); loop.run_until_complete(loop.shutdown_default_executor()); loop.close()
    print('MOCK ATC TRANSPORT GUI PASS')

def exercise_protocol_lab():
    loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop)
    with tempfile.TemporaryDirectory() as path:
        root=tk.Tk(); app=Emulator(root,loop,Path(path),protocol_lab=True)
        a=app.cdu.atc; svc=a.service
        try:
            assert 'CPDLC LAB' in root.title() and not app.live
            app.key(3); app.cdu.scratch='KUSA'; app.key(1)
            app.cdu.scratch='TEST1'; app.key(2); app.key(7)
            assert svc.state=='LOGON PENDING' and not svc.active
            app.key(8); assert svc.active
            app.key(6); app.key(3); app.key(7); app.key(4); app.key(7)
            assert a.response_keys()[5]=='ROGER' and 11 not in a.response_keys()
            app.key(5); app.key(11); assert a.selected.status=='ROGER'
            app.key(12); app.key(6); app.key(5); app.key(7); app.key(11)
            assert svc.state=='END PENDING'; app.key(8); assert svc.state=='CLOSED'
            assert not app.link.active
        finally:
            app.close(); loop.run_until_complete(loop.shutdown_default_executor()); loop.close()
    print('OFFLINE CPDLC PROTOCOL LAB GUI PASS')

def exercise_live_simulation():
    loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop)
    calls=[]
    def exchange(key,owner,kind,peer,body):
        calls.append((kind,peer,body)); return []
    with tempfile.TemporaryDirectory() as path:
        root=tk.Tk(); app=Emulator(root,loop,Path(path),live=True,credential='FAKE',exchange=exchange)
        a=app.cdu.atc; svc=a.service
        def wait():
            end=time.monotonic()+3
            while app.link.busy and time.monotonic()<end: root.update(); time.sleep(.01)
            assert not app.link.busy
            root.update()
        try:
            assert 'LIVE SIMULATION' in root.title()
            app.cdu.fields['flight']='TEST1'; app.key(3); app.key(7); assert not calls
            app.menu(); app.key(10); app.key(1); app.key(11); wait()
            assert app.link.active=='TEST1'
            app.menu(); app.key(3); app.cdu.scratch='KUSA'; app.key(1); app.key(7)
            assert a.screen=='VERIFY LOGON' and [x[0] for x in calls]==['ping']
            app.link.last_request=0; app.key(11); wait()
            assert svc.state=='LOGON RELAYED' and not svc.active
            app.link.receive([('KUSA','cpdlc','/data2/12/1/NE/LOGON ACCEPTED')]); root.update(); assert svc.active
            app.key(6); app.key(3); app.key(11); assert a.screen=='INDEX'
            assert not svc.request_ready
            app.link.receive([('KUSA','cpdlc','/data2/13//NE/ATC COMMS ESTABLISHED.')]); root.update()
            app.key(2); app.key(1); app.cdu.scratch='FL350'; app.key(1); app.key(11)
            assert a.screen=='VERIFY REQUEST'
            app.link.last_request=0; app.key(11); wait()
            assert calls[-1]==('cpdlc','KUSA','/data2/2//Y/REQUEST FL350')
            app.link.receive([('KUSA','cpdlc','/data2/14/2/NE/UNABLE. REVERT TO VOICE.'),
                              ('KUSA','cpdlc','/data2/15//WU/LOCAL TEST')])
            app.draw()
            app.key(7); app.key(11)
            assert a.screen=='VERIFY RESPONSE'
            app.link.last_request=0; app.key(11); wait()
            assert a.selected.status=='RELAYED'
            app.key(12); app.key(6); app.key(5); app.key(7); app.link.last_request=0; app.key(11); wait()
            assert svc.state=='END RELAYED' and app.link.active=='TEST1'
            assert svc.can_start and not svc.can_confirm_closure
            assert [x[0] for x in calls]==['ping','cpdlc','cpdlc','cpdlc','cpdlc']
        finally:
            app.close(); loop.run_until_complete(loop.shutdown_default_executor()); loop.close()
    print('LIVE SIMULATION CPDLC GUI MOCK PASS')

def exercise_response_validation():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    station = 'OCMUT1'
    with tempfile.TemporaryDirectory() as path:
        root = tk.Tk()
        app = Emulator(root, loop, Path(path), development='Response Validation Mock')
        peer = app.lab.peer

        def drain():
            app.link.last_request = 0
            deadline = time.monotonic() + 2
            while app.link.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(.01)
            assert not app.link.busy
            root.update()

        try:
            assert 'Response Validation Mock' in root.title() and not app.live
            app.cdu.fields['flight'] = 'TEST1'
            app.link.active, app.link.status = 'TEST1', 'LINK READY'
            app.key(3)
            app.cdu.scratch = station
            app.key(1)
            app.key(7)
            assert app.cdu.atc.screen == 'VERIFY LOGON' and not peer.outgoing
            app.key(11)
            drain()
            peer.uplink(station, 'NE', 'LOGON ACCEPTED')
            packet = peer.uplink(station, 'WU', 'SIMULATED RESPONSE CHECK')
            assert not app.link.submit('poll')
            drain()
            app.key(6)
            app.key(4)
            root.update()
            app.key(7)
            root.update()
            app.key(4)
            root.update()
            app.key(11)
            drain()
            assert app.cdu.atc.selected.status == 'STANDBY'
            app.key(11)
            root.update()
            app.key(11)
            drain()
            assert app.cdu.atc.selected.status == 'RELAYED'
            assert [(p.body, p.mrn) for _, _, p in peer.outgoing[-2:]] == [
                ('STANDBY', packet.min), ('WILCO', packet.min)]
        finally:
            app.close()
            loop.run_until_complete(loop.shutdown_default_executor())
            loop.close()
    print('CPDLC RESPONSE VALIDATION GUI MOCK PASS')


def exercise_offline_config():
    from unittest.mock import patch

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    with tempfile.TemporaryDirectory() as path:
        root = tk.Tk()
        app = Emulator(root, loop, Path(path))
        try:
            app.key(10)
            app.key(10)
            app.key(2)
            app.key(11)
            assert app.cdu.screen == 'CONFIG SAVE'
            assert not (Path(path)/'config.json').exists()
            while app.cdu.page + 1 < len(app.cdu.config.review_pages()):
                app.key(29)
            app.key(11)
            assert app.cdu.config.restart_required
            assert app.link.loadsheet is None
            app.key(6)
            app.key(6)
            assert app.cdu.screen == 'SYSTEM MENU'
            app.key(10)
            app.key(2)
            app.key(1)
            for key in (30, 31, 32, 33, 34, 35):
                app.key(key)
            app.key(2)
            app.key(11)
            assert app.cdu.screen == 'CONFIG SIMBRIEF'
            app.key(11)
            assert app.cdu.notice == 'SIMBRIEF ACCOUNT SAVED'
            with patch('opencmu.interfaces.softcdu.open_config_directory') as launch:
                app.open_settings()
                launch.assert_called_once_with(Path(path))
        finally:
            app.close()
            loop.run_until_complete(loop.shutdown_default_executor())
            loop.close()
        root = tk.Tk()
        reopened = Emulator(root, asyncio.new_event_loop(), Path(path))
        try:
            assert reopened.link.loadsheet.structured
            assert reopened.link.loadsheet.profile.load_control == 'PACLD'
            assert reopened.cdu.config.simbrief.configured
        finally:
            reopened.close()
            reopened.loop.run_until_complete(reopened.loop.shutdown_default_executor())
            reopened.loop.close()
    print('OFFLINE CDU CONFIG GUI PASS')


def exercise_development_startup_and_fixtures():
    import json
    from unittest.mock import patch
    from opencmu.interfaces.startup import CONFIG, LAB, LIVE, PREVIEW, StartupSelector
    from opencmu.services.hoppie import http_exchange

    with tempfile.TemporaryDirectory(prefix='OpenCMU profile with spaces ') as folder:
        settings = Path(folder)/'Private Settings'
        settings.mkdir()
        private = settings/'config.json'
        private.write_text(json.dumps({'mode': 'live', 'simbrief': {'username': 'PRIVATE TEST'},
                                       'airline': {'preset': 'pagani-air-cargo'}}))
        (settings/'credentials.json').write_text('{"hoppie_code":"PRIVATE-FAKE"}')
        original = private.read_bytes()
        root = tk.Tk()
        root.withdraw()
        selector = StartupSelector(root, settings)
        assert selector.mode.get() == LAB
        selector.show_advanced.set(True)
        for mode in (LIVE, PREVIEW, CONFIG, LAB):
            selector.mode.set(mode)
            selector.refresh()
        selector.transport.set('Response Validation Mock')
        selector.start()
        assert selector.result.mode == LAB
        root.destroy()

        def run(path, transport, scenarios, airline=None):
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            window = tk.Tk()
            app = Emulator(window, loop, path, profile_root=settings, development=transport, dev_airline=airline)

            def wait(predicate):
                deadline = time.monotonic()+2
                while not predicate() and time.monotonic() < deadline:
                    window.update()
                    time.sleep(.01)
                assert predicate()
                window.update()

            try:
                assert 'OFFLINE' in window.title() and not app.live
                assert app.link.exchange is not http_exchange
                app.mode(2)
                app.cdu.go('STATUS')
                for enabled in (False, True):
                    app.cdu.config.diagnostic_mode = enabled
                    cells = json.loads(app.session.render())['Data']
                    text = ''.join(cell[0] if cell else ' ' for cell in cells)
                    assert 'OFFLINE FIXTURE' in text and 'NETWORK MODE' not in text
                app.cdu.config.diagnostic_mode = False
                app.menu()
                assert app.session.flight.simbrief.params == {'userid': '1'}
                assert app.session.flight.simbrief.path.parent == path
                scenarios(app, wait)
            finally:
                app.close()
                loop.run_until_complete(loop.shutdown_default_executor())
                loop.close()

        def pac_and_atc(app, wait):
            app.mode(2)
            app.cdu.go('INIT')
            app.key(11)
            app.lab.fetch_ofp()
            wait(lambda: app.session.flight.simbrief.task.done())
            app.key(11)
            app.key(11)
            assert app.cdu.fields['flight'] == 'PGI42'
            app.cdu.go('STATUS')
            app.key(11)
            wait(lambda: not app.link.busy)
            app.cdu.go('LOADSHEET')
            app.key(7)
            app.key(7)
            wait(lambda: not app.link.busy)
            assert app.link.loadsheet.status == 'REQUESTED'
            app.lab.pac_sheet()
            app.lab.revised()
            app.lab.conflicting_sheet()
            assert app.link.loadsheet.reply_status == 'EDITION CONFLICT'
            assert app.link.loadsheet.latest_valid(app.cdu.fields, app.session.flight.adopted).result.sheet.edition == 1
            app.lab.no_flight()
            assert app.link.loadsheet.reply_status == 'NO PAC FLIGHT FOUND'
            app.lab.weather_scenario('international')
            app.key(11)
            wait(lambda: not app.link.busy)
            assert app.link.history[-1]['weather']['provider'] == 'ATIS.GURU'
            assert app.link.history[-1]['weather']['synthetic']
            assert app.session.msg
            app.lab.weather()
            app.lab.telex()
            assert any(record['kind'] == 'INFO' for record in app.link.history)

            app.mode(1)
            app.cdu.scratch = 'OCMUT1'
            app.key(1)
            app.key(7)
            app.key(11)
            wait(lambda: not app.link.busy)
            app.lab.accept()
            wait(lambda: not app.link.busy)
            app.lab.multiple()
            wait(lambda: not app.link.busy)
            service = app.cdu.atc.service
            assert len(service.pending) == 3
            app.lab.replay()
            wait(lambda: not app.link.busy)
            assert service.duplicates == 1
            app.lab.conflict()
            wait(lambda: not app.link.busy)
            assert any(message.status == 'CONFLICT' for message in service.messages)
            app.lab.interrupt()
            wait(lambda: not app.link.busy)
            assert service.state == 'RECOVERY REQUIRED'
            app.lab.interrupt()
            wait(lambda: not app.link.busy)
            assert service.can_confirm_closure
            app.lab.close_peer()
            assert service.confirm_peer_closed()
            assert service.connect('OCMUT2', 'PGI42')
            wait(lambda: not app.link.busy)
            app.lab.reject()
            wait(lambda: not app.link.busy)
            assert service.state == 'LOGON REJECTED'

        def raw_loadsheet(app, wait):
            app.mode(2)
            app.cdu.fields['flight'] = 'SIM42'
            app.cdu.go('STATUS')
            app.key(11)
            wait(lambda: not app.link.busy)
            app.cdu.go('LOADSHEET')
            app.key(7)
            app.key(7)
            wait(lambda: not app.link.busy)
            app.lab.raw_sheet()
            app.key(8)
            assert app.cdu.screen == 'LOADSHEET REVIEW'
            assert 'SYNTHETIC RAW LOADSHEET' in app.cdu.loadsheet_review['body']
            app.key(11)
            assert app.link.loadsheet.status == 'RECEIVED'

        def fresh(app, wait):
            assert not app.link.history and not app.link.active
            assert app.session.flight.adopted is None
            assert not app.session.flight.simbrief.path.exists()

        with (patch('urllib.request.urlopen', side_effect=AssertionError('External OFP attempted')),
              patch('urllib.request.OpenerDirector.open', side_effect=AssertionError('External relay attempted'))):
            run(Path(folder)/'First Fixture', 'Response Validation Mock', pac_and_atc)
            run(Path(folder)/'Reset Fixture', 'Protocol Lab', fresh)
            run(Path(folder)/'Raw Fixture', 'Local ATC', raw_loadsheet, 'Raw loadsheet fixture')
        assert private.read_bytes() == original
        assert (settings/'credentials.json').read_text() == '{"hoppie_code":"PRIVATE-FAKE"}'
        assert not (settings/'simbrief_ofp.json').exists()
    print('UNIFIED STARTUP, ISOLATED DEVELOPMENT FIXTURES AND RESET GUI PASS')


def exercise_archive_desktop():
    import contextlib
    import io
    import subprocess
    import sys
    from zipfile import ZipFile
    from tools import build_release

    with tempfile.TemporaryDirectory(prefix='OpenCMU archive with spaces ') as folder:
        root = Path(folder)
        with contextlib.redirect_stdout(io.StringIO()):
            archive_path = build_release.main(root)
        extracted = root/'Extracted Runtime'
        with ZipFile(archive_path) as archive:
            archive.extractall(extracted)
        smoke = """
import runpy
from unittest.mock import patch
import opencmu.interfaces.softcdu as desktop

Original = desktop.Emulator
class Smoke(Original):
    def __init__(self, root, loop, path, **options):
        super().__init__(root, loop, path, **options)
        assert self.lab and not self.live
        assert self.cdu.screen == 'SYSTEM MENU'
        assert self.session.flight.simbrief.params == {'userid': '1'}
        root.after(40, self.close)

with patch.object(desktop, 'Emulator', Smoke):
    runpy.run_path('softcdu.py', run_name='__main__')
"""
        subprocess.run([sys.executable, '-c', smoke, '--development-lab',
                        '--settings-dir', str(root/'Private Settings')], cwd=extracted, check=True, timeout=15)
    print('EXTRACTED ARCHIVE DESKTOP GUI PASS')


def exercise_frame_updates():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    with tempfile.TemporaryDirectory() as folder:
        root = tk.Tk()
        app = Emulator(root, loop, Path(folder))
        try:
            app.mode(2)
            first = tuple(app.canvas.find_all())
            app.draw()
            assert tuple(app.canvas.find_all()) == first
            app.key(42)
            scratch = app.glyphs[13 * 24]
            assert app.canvas.itemcget(scratch, 'text') == 'A'
            assert app.canvas.itemcget(scratch, 'state') != 'hidden'
            app.key(71)
            assert app.canvas.itemcget(scratch, 'state') == 'hidden'
            app.key(43)
            assert app.glyphs[13 * 24] == scratch
            assert app.canvas.itemcget(scratch, 'text') == 'B'
            app.menu()
            assert app.canvas.itemcget(scratch, 'state') == 'hidden'
        finally:
            app.close()
            loop.close()
    print('INCREMENTAL FRAME UPDATE GUI PASS')


def exercise_telemetry_fixtures():
    import json
    from unittest.mock import patch
    from opencmu.aircraft.xplane import XPlaneTelemetry
    from opencmu.pages.telemetry import TELEMETRY
    from opencmu.services.telemetry.model import State

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    with tempfile.TemporaryDirectory() as folder:
        settings = Path(folder)
        (settings/'config.json').write_text(json.dumps({'telemetry': {'enabled': True}}))
        with patch.object(XPlaneTelemetry, 'run', side_effect=AssertionError('Lab opened native transport')):
            root = tk.Tk()
            app = Emulator(root, loop, settings, profile_root=settings, development='Protocol Lab')
            try:
                app.telemetry_scenario('Cruise')
                assert app.cdu.screen == TELEMETRY and app.telemetry_task is None
                assert app.session.telemetry.snapshot().value('altitude_msl_ft') == 35000
                app.key(29)
                assert app.cdu.page == 1
                app.telemetry_scenario('Replay')
                assert app.session.telemetry.snapshot().state == State.REPLAY
                app.telemetry_scenario('Stale')
                assert app.session.telemetry.snapshot().value('fuel_kg') is None
            finally:
                app.close()
        loop.close()
    print('OFFLINE TELEMETRY LAB GUI PASS')


def exercise_standalone_offline_flight_record():
    import json
    from unittest.mock import patch

    from opencmu.aircraft.xplane import XPlaneTelemetry
    from opencmu.interfaces.softcdu import parse_startup
    from opencmu.interfaces.startup import STANDALONE

    with tempfile.TemporaryDirectory() as folder:
        settings = Path(folder)
        (settings / 'config.json').write_text(json.dumps({'mode': 'live', 'telemetry': {'enabled': True}}))
        assert parse_startup(['--standalone-offline'])[1].mode == STANDALONE
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        with patch.object(XPlaneTelemetry, 'run', autospec=True):
            app = Emulator(tk.Tk(), loop, settings, standalone_offline=True)
            try:
                assert app.telemetry_task is not None and not app.live
                app.session.select(2)
                app.cdu.fields.update(flight='SIM123', origin='KSEA', destination='KPDX')
                app.cdu.go('FLIGHT LOG')
                app.key(11)
                app.key(11)
                app.key(29)
                app.cdu.scratch = '123000Z'
                app.key(1)
                app.key(1)
                assert app.session.lifecycle.record.events['OUT'].method == 'MAN'
                assert app.link.mode == 'demo' and app.link.progress is None
            finally:
                app.close()
        loop.close()
        record = json.loads((settings / 'current_flight.json').read_text())
        assert record['flight'] == 'SIM123' and record['events']['OUT']['at'] == 45000
    print('STANDALONE OFFLINE FLIGHT RECORD GUI PASS')


def exercise_maintenance_and_history_windows():
    from opencmu.interfaces.maintenance import open_flight_history, open_maintenance
    from opencmu.services.flight_store import encode
    from opencmu.services.oooi import Detector

    with tempfile.TemporaryDirectory() as folder:
        settings = Path(folder)
        history = settings / 'flight_history'
        history.mkdir()
        flight = Detector()
        flight.start('SIM42', 'KSEA', 'KPDX')
        flight.manual('OUT', '1200')
        flight.close_incomplete()
        (history / (flight.record.identifier + '.json')).write_bytes(encode(flight.record))
        root = tk.Tk()
        try:
            root.withdraw()
            window = open_flight_history(root, settings)
            panel = next(widget for widget in window.winfo_children() if isinstance(widget, tk.Text))
            assert 'INCOMPLETE' in panel.get('1.0', 'end')
            assert 'IN   MISSING' in panel.get('1.0', 'end')
            companion = open_maintenance(root, settings)
            assert companion.title() == 'OpenCMU installation maintenance'
            controls = {widget.cget('text') for widget in companion.winfo_children()
                        if widget.winfo_class() == 'TButton'}
            assert {'Verify', 'Repair', 'Rollback'} <= controls
        finally:
            root.destroy()
    print('MAINTENANCE AND FLIGHT HISTORY GUI PASS')


def exercise_avionics_profile_configuration():
    import json
    from tkinter import ttk
    from opencmu.interfaces.profile_dialog import open_profile_dialog
    from opencmu.profiles.registry import BOEING_747
    from tools.build_page_atlas import text_rows

    with tempfile.TemporaryDirectory() as folder:
        settings = Path(folder)
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        app = Emulator(tk.Tk(), loop, settings, configuration_only=True)
        try:
            dialog = open_profile_dialog(app.root, settings, app.cdu)
            panel = dialog.winfo_children()[0]
            choices = next(child for child in panel.winfo_children() if isinstance(child, ttk.Combobox))
            choices.current(1)
            choices.event_generate('<<ComboboxSelected>>')
            app.root.update()
            controls = panel.winfo_children()[-1]
            next(child for child in controls.winfo_children() if child.cget('text') == 'Save').invoke()
            assert app.session.presentation.identifier != BOEING_747.identifier
        finally:
            app.close()
        app = Emulator(tk.Tk(), loop, settings)
        try:
            assert app.session.presentation is BOEING_747 and not app.live
            app.session.menu()
            app.key(2)
            rows = lambda: text_rows(json.loads(app.session.render())['Data'])
            assert 'FMC COMM' in rows()[0] and '1/2' in rows()[0]
            app.key(29)
            assert '2/2' in rows()[0] and 'WIND REQUEST' in rows()[4]
            app.key(28)
            app.key(10)
            app.key(9)
            app.key(4)
            assert app.cdu.screen == 'TELEX'
        finally:
            app.close()
            loop.close()
    print('AVIONICS PROFILE CONFIGURATION AND RESTART GUI PASS')


if __name__=='__main__':
    exercise(False); exercise(True); exercise_integrated(); exercise_atc(); exercise_mock_atc(); exercise_protocol_lab(); exercise_live_simulation(); exercise_response_validation(); exercise_offline_config(); exercise_development_startup_and_fixtures(); exercise_archive_desktop(); exercise_frame_updates(); exercise_telemetry_fixtures(); exercise_standalone_offline_flight_record(); exercise_maintenance_and_history_windows(); exercise_avionics_profile_configuration()
