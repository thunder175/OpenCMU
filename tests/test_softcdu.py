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
            if live:
                app.link.last_request=0; assert not app.link.submit('poll'); wait()
                assert [c[1] for c in calls]==['ping','inforeq','telex','poll']
                assert app.link.history[-1]['body']=='MOCK REPLY'
                assert [m['kind'] for m in app.link.dispatcher.held]==['CPDLC']
                assert not app.cdu.atc.service.messages and not app.cdu.atc.service.active
                count=len(app.link.history); app.inject(); assert len(app.link.history)==count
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
            app.key(5); app.key(7); app.key(11); assert not app.cdu.atc.service.active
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

def exercise_live_trial():
    loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop)
    calls=[]
    def exchange(key,owner,kind,peer,body):
        calls.append((kind,peer,body)); return []
    with tempfile.TemporaryDirectory() as path:
        root=tk.Tk(); app=Emulator(root,loop,Path(path),live=True,credential='FAKE',exchange=exchange,trial_peer='TESTPEER')
        a=app.cdu.atc; svc=a.service
        def wait():
            end=time.monotonic()+3
            while app.link.busy and time.monotonic()<end: root.update(); time.sleep(.01)
            assert not app.link.busy
            root.update()
        try:
            assert 'LIVE CPDLC TRIAL' in root.title()
            app.cdu.fields['flight']='TEST1'; app.key(3); app.key(7); assert not calls
            app.menu(); app.key(10); app.key(1); app.key(11); wait()
            assert app.link.active=='TEST1'
            app.menu(); app.key(3); app.link.last_request=0; app.key(7); wait()
            assert svc.state=='LOGON RELAYED' and not svc.active
            app.link.receive([('TESTPEER','cpdlc','/data2/12/1/NE/LOGON ACCEPTED')]); root.update(); assert svc.active
            app.key(6); app.key(3); app.key(11); assert a.screen=='INDEX'
            app.link.receive([('TESTPEER','cpdlc','/data2/13//WU/LOCAL TEST')]); root.update()
            app.key(4); app.key(7); app.key(5); app.link.last_request=0; app.key(11); wait()
            assert a.selected.status=='RELAYED'
            app.key(12); app.key(6); app.key(5); app.key(7); app.link.last_request=0; app.key(11); wait()
            assert svc.state=='END RELAYED' and app.link.active=='TEST1'
            app.key(8); assert a.screen=='PEER CLOSE VERIFY'
            app.key(11); assert svc.state=='PEER CLOSED'
            assert [x[0] for x in calls]==['ping','cpdlc','cpdlc','cpdlc']
        finally:
            app.close(); loop.run_until_complete(loop.shutdown_default_executor()); loop.close()
    print('LIVE CPDLC CONTROLLED PEER GUI MOCK PASS')

def exercise_response_validation():
    from opencmu.services.cpdlc_lab import ResponseValidationPeer

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    station = 'OCMUT1'
    config = {'profile': 'response-validation', 'peers': [station], 'peer_consent': True}
    peer = ResponseValidationPeer(station)
    with tempfile.TemporaryDirectory() as path:
        root = tk.Tk()
        app = Emulator(root, loop, Path(path), live=True, credential='FAKE',
                       exchange=peer.exchange, response_config=config)

        def drain():
            app.link.last_request = 0
            deadline = time.monotonic() + 2
            while app.link.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(.01)
            assert not app.link.busy
            root.update()

        try:
            assert 'CPDLC RESPONSE VALIDATION' in root.title()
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
            app.key(5)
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
            app.key(11)
            assert app.cdu.config.restart_required
            assert app.link.loadsheet is None
            app.key(6)
            app.key(6)
            assert app.cdu.screen == 'SYSTEM MENU'
        finally:
            app.close()
            loop.run_until_complete(loop.shutdown_default_executor())
            loop.close()
        root = tk.Tk()
        reopened = Emulator(root, asyncio.new_event_loop(), Path(path))
        try:
            assert reopened.link.loadsheet.structured
            assert reopened.link.loadsheet.profile.load_control == 'PACLD'
        finally:
            reopened.close()
            reopened.loop.run_until_complete(reopened.loop.shutdown_default_executor())
            reopened.loop.close()
    print('OFFLINE CDU CONFIG GUI PASS')


if __name__=='__main__':
    exercise(False); exercise(True); exercise_integrated(); exercise_atc(); exercise_mock_atc(); exercise_protocol_lab(); exercise_live_trial(); exercise_response_validation(); exercise_offline_config()
