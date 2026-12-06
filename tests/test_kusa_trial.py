"""KUSA probe regression: simulated network only."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from opencmu.services.hoppie import Link
from opencmu.services.live_atc import LiveATC
from opencmu.services.cpdlc_codec import decode

class KusaTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.calls=[]
        def exchange(key,owner,kind,peer,body):
            self.calls.append((owner,kind,peer,body)); return []
        self.link=Link(lambda:None,root=Path(self.tmp.name),exchange=exchange,credential='FAKE'); self.link.mode='live'
        self.link.active='TEST1'; self.link.status='LINK READY'
        self.task=asyncio.create_task(self.link.run())
    async def asyncTearDown(self):
        self.task.cancel(); await asyncio.gather(self.task,return_exceptions=True)
    async def drain(self):
        for _ in range(300):
            if not self.link.busy: return
            await asyncio.sleep(.01)
        self.fail('busy')
    async def start(self):
        s=LiveATC(self.link,'KUSA',kusa_trial=True)
        self.assertFalse(self.calls); self.assertTrue(s.connect('KUSA','TEST1')); await self.drain()
        self.assertEqual(s.state,'LOGON RELAYED'); self.assertFalse(s.active)
        self.assertEqual(self.calls[0][:3],('TEST1','cpdlc','KUSA'))
        self.assertEqual(decode(self.calls[0][3]).body,'REQUEST LOGON')
        return s
    async def test_explicit_profile(self):
        with self.assertRaises(ValueError): LiveATC(self.link,'KUSA')
        with self.assertRaises(ValueError): LiveATC(self.link,'TESTPEER',kusa_trial=True)
        s=await self.start(); self.assertFalse(s.connect('KUSA','TEST1')); self.assertEqual(len(self.calls),1)
    async def test_unverified_reply(self):
        s=await self.start()
        self.link.receive([('OTHER','cpdlc','/data2/1/1/N/LOGON ACCEPTED'),('KUSA','cpdlc','/data2/2//N/LOGON ACCEPTED'),('KUSA','cpdlc','INVALID')])
        self.assertFalse(s.active); self.assertEqual(s.error,'CHECK ATC LOG')
        self.assertEqual([m.status for m in s.messages[-2:]],['UNVERIFIED','UNVERIFIED'])
        self.assertEqual(len(self.link.dispatcher.held),3)
        self.assertEqual(len(self.calls),1)
    async def test_accepted_read_only(self):
        s=await self.start()
        self.link.receive([('KUSA','cpdlc','/data2/2/1/N/LOGON ACCEPTED')]); self.assertTrue(s.active)
        self.assertEqual(s.service_availability, 'UNKNOWN')
        self.link.receive([('KUSA','cpdlc','/data2/3//WU/LOCAL FIXTURE')]); m=s.messages[-1]; s.mark_read(m)
        self.assertFalse(s.respond(m,'WILCO')); self.assertFalse(s.inject()); self.assertFalse(s.request('TEST'))
        self.link.receive([('KUSA','cpdlc','/data2/4//NE/CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION')])
        self.assertEqual(s.state, 'LOGON ACCEPTED')
        self.assertEqual(s.service_availability, 'UNAVAILABLE')
        self.assertFalse(s.responses_enabled)
        self.assertEqual(len(self.calls),1)
        self.link.last_request=0; self.assertTrue(s.disconnect()); await self.drain()
        self.assertEqual(s.state,'END RELAYED'); self.assertEqual(decode(self.calls[-1][3]).body,'LOGOFF')
        self.assertTrue(s.confirm_peer_closed())
