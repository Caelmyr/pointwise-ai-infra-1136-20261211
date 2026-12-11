from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest

from gaugewire.journal.contracts import JournalError
from gaugewire.journal.service import Journal, for_run, fresh, packet_info, save_issue


class TestJournal(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/'log.json'
        self.log=Journal(self.path)

    def test_reopen_has_issued_snapshot(self):
        with self.log.edit() as content:
            content.update(fresh())
            content['runs']['line']={'segments':{'first':[]}}
            save_issue(content,'line/first','opaque',{'header':[-3,2],'sha256':'reference',
                                                     'run':'line','segment':'first','revision':0})
        loaded=Journal(self.path).read()
        self.assertEqual(packet_info(loaded,'line','first'),('opaque',{'header':[-3,2],'sha256':'reference',
                                                       'run':'line','segment':'first','revision':0}))
        self.assertEqual(for_run(loaded,'line')[0]['segment'],'first')

    def test_broken_json_is_not_treated_as_empty_ledger(self):
        self.assertEqual(self.log.read(),{})
        for malformed in (b'{', b'\x80', b'[]',b'{"schema":99}'):
            self.path.write_bytes(malformed)
            with self.subTest(malformed=malformed), self.assertRaises(JournalError):
                self.log.read()

    def test_failed_operation_leaves_previous_snapshot_exact(self):
        with self.log.edit() as value:
            value.update(fresh())
        previous=self.path.read_bytes()
        with self.assertRaises(RuntimeError):
            with self.log.edit() as value:
                value['revision'] += 1
                raise RuntimeError('interrupted edit')
        self.assertEqual(self.path.read_bytes(),previous)
        self.assertEqual(list(self.path.parent.glob('*.part')),[])

    def test_index_mismatch_cannot_commit(self):
        with self.assertRaisesRegex(JournalError,'issuance index'):
            with self.log.edit() as content:
                content.update(fresh())
                content['issues']['id']='payload'
        self.assertFalse(self.path.exists())

    def test_readers_only_see_committed_editor_snapshots(self):
        with self.log.edit() as data:
            data.update(fresh())
        with self.log.edit() as data:
            data['revision'] += 1
            self.assertEqual(Journal(self.path).read()['revision'],0)
        self.assertEqual(Journal(self.path).read()['revision'],1)

    def test_simultaneous_updates_have_no_lost_revision(self):
        with self.log.edit() as data:
            data.update(fresh())
        def append(index):
            with Journal(self.path).edit() as data:
                data['runs'][f'round-{index}']={'segments':{}}
                data['revision']+=1
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(append,range(6)))
        outcome=self.log.read()
        self.assertEqual(len(outcome['runs']),6)
        self.assertEqual(outcome['revision'],6)
