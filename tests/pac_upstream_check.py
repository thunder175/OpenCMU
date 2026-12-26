"""Optional contract check with an isolated PAC checkout and its own dependencies.

Run from OpenCMU with PAC's Python environment:
    python tests/pac_upstream_check.py /path/to/pac-acars
"""
import asyncio
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import urllib.error

OPENCMU = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(OPENCMU))

from opencmu.core.session import Session
from opencmu.services.communications import Providers
from opencmu.services.pac import HELLO, TOKEN, PACClient


def sign_release(staff, requested_at):
    release = staff.get('/api/dispatch').json
    if release.get('signature_required'):
        signed = staff.post('/api/dispatch/sign', json={
            'requested_at': requested_at, 'revision': release['revision'], 'reviewed': True, 'notoc': True,
        })
        assert signed.status_code == 200, signed.json


async def exercise(app, root, origin):
    from flightgen import fly
    from tracker import FlightRecorder

    password = 'Synthetic integration fixture 2026'
    staff = app.app.test_client()
    assert staff.post('/api/auth/setup', json={'password': password}).status_code == 200
    pilot = app.founder_pid()
    client = PACClient(origin, root)
    try:
        client.request(TOKEN, body={'pilot_id': pilot, 'password': 'invalid'})
    except urllib.error.HTTPError as error:
        assert error.code == 401
        error.close()
    else:
        raise AssertionError('Invalid credentials were accepted')
    token = client.request(TOKEN, body={'pilot_id': pilot, 'password': password})['token']
    competing = client.request(TOKEN, body={'pilot_id': pilot, 'password': password})['token']
    with closing(app.db()) as connection, connection:
        connection.execute("UPDATE pilots SET location='KCVG' WHERE id=?", (pilot,))
        connection.execute("INSERT INTO airframes(reg,type,location,status) VALUES ('NTESTPC','B733F','KCVG','Available')")
    body = dict(mission_id='PAC1022', aircraft='B733F', airframe='NTESTPC')
    response = staff.post('/api/booking', json=body)
    assert response.status_code == 200, response.json
    booking = client.request(HELLO, token=token)['booking']
    assert booking['airframe'] == 'NTESTPC' and booking['asset_id']
    with app.app.test_request_context():
        error, edition, _ = app.uplink_loadsheet(booking, 'PGI1022', pilot, send_hoppie=False)
    assert error is None and edition
    settings = {'va_reporting': {'provider': 'pac', 'server': origin}}
    (root / 'config.json').write_text(json.dumps(settings))
    changed = asyncio.Event()
    session = Session(changed.set, profile_root=root, record_root=root, external_weather=False,
                      communications=Providers(atc='off', aoc='pac', metar='off', datis='off', taf='off'))
    try:
        assert not session.va.connect(pilot, password)
        async with asyncio.timeout(10):
            while session.va.booking is None:
                changed.clear()
                await changed.wait()
        session.select(2)
        session.cdu.go('INIT')
        session.cdu.set_field('flight', 'PGI1022')
        session.key(10)
        session.render()
        session.key(11)
        session.key(11)
        leg = session.lifecycle.record
        assert leg.va_booking.asset_id == str(booking['asset_id'])
        assert any(item['kind'] == 'LOADSHEET' for item in session.cdu.pac_messages())
        print('OpenCMU authenticated, adopted the PAC booking and received the native loadsheet.')

        # Use the upstream recorder and wire contract for the reference flight.
        # OpenCMU has no authority to start or file a flight in this candidate.
        ident = {'requested_at': booking['requested_at']}
        api = '/api/acars/app/'
        sign_release(staff, booking['requested_at'])
        start = {**ident, 'source': 'X-Plane'}
        assert client.request(api + 'start', token=token, body=start)['ok']
        assert client.request(api + 'start', token=competing, body=start)['ok']
        print('PAC accepted two active tracking starts for the same pilot and booking.')
        rec = FlightRecorder(booking)
        runways = app.analysis.runways(app.RESOURCE_DATA)
        for sample in fly('KCVG', runways['KCVG'][0][0], 'KCLT', runways['KCLT'][0][0],
                          t0=time.time() - 7200):
            rec.update(sample)
            if rec.oooi['off'] and not getattr(rec, 'checked_checkpoint', False):
                assert client.request(api + 'live', token=token, body={
                    **ident, 'status': rec.status(), 'communications': [],
                })['ok']
                assert client.request(api + 'checkpoint', token=token, body={
                    **start, 'record': rec.export(),
                })['ok']
                cp = client.request(api + 'checkpoint', token=token)
                assert cp['requested_at'] == ident['requested_at']
                rec = FlightRecorder.from_export(booking, cp['record'])
                rec.checked_checkpoint = True
        assert rec.complete and all(rec.oooi.values())
        draft = client.request(api + 'complete', token=token, body={**start, 'record': rec.export()})['draft']
        assert draft and 'score' in draft
        # This call represents the reference client. The current upstream route uses server
        # state rather than the client's expected booking or the draft it reviewed.
        filed = client.request('/api/pirep', token=token, body={**ident, 'remarks': 'Synthetic contract check'})
        assert filed['id'] and filed['score'] == draft['score']
        try:
            client.request('/api/pirep', token=token, body=ident)
        except urllib.error.HTTPError as error:
            assert error.code in (400, 409)
            error.close()
        else:
            raise AssertionError('Upstream unexpectedly returned a receipt for the identical retry')
        with closing(app.db()) as connection:
            assert connection.execute('SELECT COUNT(*) FROM pireps').fetchone()[0] == 1
            assert connection.execute('SELECT COUNT(*) FROM pirep_effects').fetchone()[0] == 1
            moved = connection.execute("SELECT location, cycles FROM airframes WHERE reg='NTESTPC'").fetchone()
            assert tuple(moved) == ('KCLT', 1)
            for name, sql in {
                'cargo arrivals': "SELECT COUNT(*) FROM cargo_movements WHERE event_type='FLIGHT_ARRIVAL'",
                'wallet pay rows': "SELECT COUNT(*) FROM wallet WHERE kind='flight_pay'",
            }.items():
                print(f'Reference {name} = {connection.execute(sql).fetchone()[0]}')
        print(f'Upstream reference scored, filed and settled one PIREP ({filed["review_status"]}).')
        # Reissue the same route with the same callsign. The old key cannot select it.
        with closing(app.db()) as connection, connection:
            connection.execute("UPDATE pilots SET location='KCVG' WHERE id=?", (pilot,))
            connection.execute("UPDATE airframes SET location='KCVG',status='Available' WHERE reg='NTESTPC'")
        response = staff.post('/api/booking', json=body)
        assert response.status_code == 200, response.json
        replacement = client.request(HELLO, token=token)['booking']
        assert replacement['flight_number'] == booking['flight_number'] and replacement['requested_at'] != ident['requested_at']
        try:
            client.request(api + 'start', token=token, body=start)
        except urllib.error.HTTPError as error:
            assert error.code == 409
            error.close()
        else:
            raise AssertionError('Stale start accepted')
        print('PAC rejected the obsolete booking key after a replacement with the same flight number.')
        new_start = {**start, 'requested_at': replacement['requested_at']}
        sign_release(staff, replacement['requested_at'])
        assert client.request(api + 'start', token=token, body=new_start)['ok']
        assert client.request(api + 'abort', token=token, body={**new_start, 'reason': 'Synthetic cancellation'})['ok']
        assert client.request(HELLO, token=token)['remote'] is None
        print('PAC aborted the replacement tracking session and retained its booking.')
    finally:
        await session.close()


def main():
    upstream = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(upstream / 'tests'))
    sys.path.insert(0, str(upstream))
    with tempfile.TemporaryDirectory(prefix='opencmu-pac-contract-') as temporary:
        root = Path(temporary)
        data, profile = root / 'pac-data', root / 'profile'
        data.mkdir()
        profile.mkdir()
        shutil.copyfile(upstream / 'data' / 'runways.json', data / 'runways.json')
        os.environ.update(PAC_DATA_DIR=str(data), PAC_STAGING='1')
        import app
        from werkzeug.serving import make_server

        assert app.DATA == data and app.STAGING
        http = make_server('127.0.0.1', 0, app.app)
        worker = threading.Thread(target=http.serve_forever, daemon=True)
        worker.start()
        try:
            asyncio.run(exercise(app, profile, f'http://127.0.0.1:{http.server_port}'))
        finally:
            http.shutdown()
            worker.join()
            http.server_close()


if __name__ == '__main__':
    main()
