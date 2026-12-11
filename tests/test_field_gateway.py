import base64
import hashlib
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from gaugewire.journal.service import Journal
from gaugewire.receiver.service import open_packet
from gaugewire.transport.service import execute, handler


class TestFieldGateway(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)
        self.journal=Journal(self.path/'field.json')

    def test_http_register_issue_and_offline_play_on_copied_packet(self):
        with ThreadingHTTPServer(('127.0.0.1',0),handler(self.journal)) as server:
            worker=Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True)
            worker.start()
            host,port=server.server_address
            base=f'http://{host}:{port}'

            def post(action,payload,media='application/json'):
                body=payload if isinstance(payload,bytes) else json.dumps(payload).encode('utf-8')
                command=Request(base+'/records/'+action,data=body,headers={'Content-Type':media})
                with urlopen(command,timeout=2) as response:
                    self.assertEqual(response.headers['Content-Type'],'application/json')
                    return json.load(response)

            try:
                with urlopen(base+'/healthz',timeout=2) as response:
                    self.assertFalse(json.load(response)['archive']['exists'])
                added=post('load',{'batch':'shop','shard':'measure','bins':[[10,8],[12,1]]})
                self.assertTrue(added['changed'])
                self.assertEqual(post('calibrate',{'batch':'shop'})['center'],10)
                planned=post('queue',{'run':'work','segments':{'first':[['strainer',14,'fine']]}})
                self.assertEqual(planned['segments'],1)
                ticket={'run':'work','segment':'first'}
                shipped=post('issue',ticket)
                copied=post('read',ticket)
                self.assertEqual(shipped,copied)
                receiver=post('receive',dict(ticket,header=[10,2]))
                self.assertEqual(receiver['rows'][0]['value'],14)
                file=self.path/'copy.gwr'
                file.write_bytes(base64.b64decode(copied['packet']))
                self.assertEqual(open_packet(file,[10,2]),receiver)
                self.assertEqual(post('verify-copy',ticket)['expected'],hashlib.sha256(file.read_bytes()).hexdigest())
                with urlopen(base+'/healthz',timeout=2) as response:
                    activity=json.load(response)['archive']
                self.assertTrue(activity['exists'])
                self.assertGreater(activity['size'],0)
                self.assertEqual(activity['revision'],2)
                for args,status in [(('read',ticket,'text/plain'),415),(('read',b'{invalid'),400),
                                    (('receive',dict(ticket,header=[20,2])),422)]:
                    with self.subTest(status=status),self.assertRaises(HTTPError) as caught:
                        post(*args)
                    self.assertEqual(caught.exception.code,status)
                    caught.exception.close()
            finally:
                server.shutdown()
                worker.join(timeout=2)

    def test_reordered_histogram_load_retains_packet_under_matching_shard(self):
        parts=[[-10,10],[-8,7],[18,1],[-10,2]]
        comparisons=[]
        for number, fragment in enumerate([parts, list(reversed(parts)),[[-10,12],[-8,7],[18,1]]]):
            journal=Journal(self.path/f'target-{number}.json')
            common={'batch':'bench','shard':'fixture'}
            record=execute(journal,'load',dict(common,bins=fragment))
            self.assertTrue(record['changed'])
            self.assertEqual(record['revision'],1)
            source=execute(journal,'frequency',{'batch':'bench','point':-10})
            self.assertEqual(source['population_at_coordinate'],12)
            basis=execute(journal,'calibrate',{'batch':'bench'})
            self.assertEqual(basis['center'],-10)
            execute(journal,'queue',{'run':'t','segments':{'p':[['q',-14,'survey']]}})
            ticket={'run':'t','segment':'p'}
            actual=execute(journal,'issue',ticket)
            consumed=execute(Journal(journal.path),'receive',ticket)
            self.assertEqual(consumed['rows'][0]['code'],-2)
            self.assertEqual(consumed['rows'][0]['value'],-14)
            comparisons.append(actual['packet'])
        self.assertEqual(len(set(comparisons)),1)

    def test_bad_material_failures_do_not_leak_new_partition_or_ticket(self):
        execute(self.journal,'load',{'batch':'main','shard':'a','bins':[[11,2],[16,1]]})
        baseline=self.journal.path.read_bytes()
        invalid=[('load',{'batch':'orphan','shard':'bad','bins':[[2,-1]]}),
                 ('load',{'batch':'main','shard':'a','bins':[[99,1]]}),
                 ('calibrate',{'batch':'unknown'}),
                 ('queue',{'run':'identity','segments':{'a':[['same',0,'fine']],'b':[['same',3,'fine']]}})]
        for action,args in invalid:
            with self.subTest(action=action,args=args),self.assertRaises(ValueError):
                execute(self.journal,action,args)
            self.assertEqual(self.journal.path.read_bytes(),baseline)
            status=execute(self.journal,'status',{})
            self.assertEqual(status['revision'],1)
            self.assertEqual(status['batches'],1)
            self.assertEqual(status['runs'],0)
            self.assertIsNone(status['active'])

    def test_review_grid_coordinates_are_consistent_at_signed_ties(self):
        execute(self.journal,'load',{'batch':'grid','shard':'neg','bins':[[-10,4]]})
        execute(self.journal,'calibrate',{'batch':'grid'})
        issued={'run':'grid','segment':'test'}
        execute(self.journal,'queue',{'run':'grid','segments':{'test':[
            ['negative',-14,'survey'],['zero',-10,'survey'],['positive',-6,'survey'],['tie',-8,'survey'],
        ]}})
        expected={'negative':-1,'zero':0,'positive':1,'tie':0}
        survey=execute(self.journal,'grid',{'grade':'survey','step':4})
        for key,code in expected.items():
            with self.subTest(key=key):
                inspection=execute(self.journal,'reading',dict(issued,reading=key,step=4))
                amount=inspection['reading']
                self.assertEqual(inspection['grid']['rounded_code'],code)
                around=next(row for row in survey['intervals'] if row['code']==code)
                self.assertGreaterEqual(amount,around['first'])
                self.assertLessEqual(amount,around['last'])
                self.assertTrue(inspection['valid'])

    def test_archived_packet_detects_valid_but_unrelated_bytes(self):
        execute(self.journal,'load',{'batch':'ref','shard':'root','bins':[[6,5]]})
        execute(self.journal,'calibrate',{'batch':'ref'})
        execute(self.journal,'queue',{'run':'job','segments':{
            'first':[['gauge',8,'fine']], 'other':[['different',10,'fine']],
        }})
        first={'run':'job','segment':'first'}
        other={'run':'job','segment':'other'}
        normal=execute(self.journal,'issue',first)
        alternate=execute(self.journal,'issue',other)
        self.assertNotEqual(normal,alternate)
        self.assertEqual(execute(self.journal,'read',first),normal)
        with self.journal.edit() as data:
            data['issues']['job/first']=alternate['packet']
        verification=execute(self.journal,'verify-copy',first)
        self.assertFalse(verification['verified'])
        self.assertEqual(verification['observed']['segment'],'other')
        self.assertNotEqual(verification['observed']['sha256'],verification['expected'])
        for action in ('read','receive','audit','packet-row','packet-range'):
            with self.subTest(action=action),self.assertRaisesRegex(ValueError,'digest'):
                execute(self.journal,action,dict(first,reading='gauge'))
        self.assertEqual(execute(self.journal,'read',other),alternate)
