from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest

from gaugewire.inspection.contracts import DeskError
from gaugewire.journal.service import Journal
from gaugewire.transport.service import execute


class TestInspection(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log=Journal(Path(folder.name)/'inspect.json')
        self.send('load',batch='stand',shard='west',bins=[[6,7],[8,2]])
        self.ticket={'run':'r','segment':'first'}
        self.send('queue',run='r',segments={'first':[['ex',12,'fine'],['lost',None,'fine']], 'second':[]})

    def send(self,action,**payload):
        return execute(self.log,action,payload)

    def test_no_active_dial_never_writes_packet(self):
        with self.assertRaisesRegex(DeskError,'no active'):
            self.send('issue',**self.ticket)
        self.assertEqual(self.send('status')['issued'],0)

    def test_sign_and_reception_retains_nominal_measurement(self):
        self.send('calibrate',batch='stand')
        packed=self.send('issue',**self.ticket)
        repeated=self.send('read',**self.ticket)
        self.assertEqual(repeated,packed)
        product=self.send('receive',header=[6,2],**self.ticket)
        self.assertEqual(product['rows'][0]['value'],12)
        self.assertIsNone(product['rows'][1]['value'])

    def test_calibrating_after_an_issue_does_not_change_old_pack(self):
        self.send('calibrate',batch='stand')
        prior=self.send('issue',**self.ticket)
        self.send('load',batch='another',shard='rack',bins=[[100,8]])
        self.send('calibrate',batch='another')
        self.assertEqual(self.send('issue',**self.ticket),prior)
        self.assertEqual(self.send('receive',**self.ticket)['header'],[6,2])

    def test_duplicate_import_does_not_advance_revision(self):
        start=self.send('status')['revision']
        accepted=self.send('load',batch='stand',shard='west',bins=[[8,2],[6,7]])
        self.assertFalse(accepted['changed'])
        self.assertEqual(accepted['revision'],start)

    def test_concurrent_same_segment_never_builds_multiple_receipts(self):
        self.send('calibrate',batch='stand')
        with ThreadPoolExecutor(max_workers=3) as tasks:
            published=list(tasks.map(lambda _:self.send('issue',**self.ticket),range(4)))
        self.assertTrue(all(item==published[0] for item in published))
        self.assertEqual(self.send('status')['issued'],1)

    def test_itinerary_maps_catalog_and_original_readings(self):
        self.send('calibrate',batch='stand')
        self.send('issue',**self.ticket)
        record=self.send('itinerary',run='r')
        self.assertEqual(record['formats'],[[6,2]])
        self.assertEqual(record['packets'][0]['counts'],{'ready':1,'missing':1,'review':0})
        self.assertEqual(record['planned'][1]['segment'],'second')
        self.assertEqual(self.send('reading',run='r',reading='ex')['reading'],12)
