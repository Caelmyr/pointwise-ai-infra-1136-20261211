import base64
import hashlib
from pathlib import Path
import tempfile
import unittest

from gaugewire.receiver.contracts import PacketError
from gaugewire.receiver.service import copy, decode, encode, info, open_packet, outcome, read


class TestReceiver(unittest.TestCase):
    def packet(self,rows):
        return {'run':'jan','segment':'shop','batch':'south','center':6,'step':2,'rows':rows}

    def test_real_signed_codes_read_back_with_original_center(self):
        booked=self.packet([{'id':'probe','code':-5,'state':'ready'}])
        restored=read(decode(encode(booked)),[6,2])
        self.assertEqual(restored,{'header':[6,2],'rows':[{'id':'probe','code':-5,'state':'ready','value':-4}]})

    def test_all_missing_preserves_no_measurement(self):
        booked=self.packet([{'id':'blank','code':-128,'state':'missing'},{'id':'later','code':None,'state':'review'}])
        self.assertEqual(outcome(booked),{'ready':0,'missing':1,'review':1})
        self.assertEqual([row['value'] for row in read(booked)['rows']],[None,None])

    def test_incompatible_header_does_not_return_values(self):
        for key in ([6,4],[8,2],[True,2], [6], '6,2'):
            with self.subTest(key=key), self.assertRaisesRegex(PacketError,'does not match'):
                read(self.packet([]),key)

    def test_truncated_packet_is_rejected(self):
        raw=base64.b64decode(encode(self.packet([])))
        for entry in (raw[:1],raw[:-1],b'',b'\xff'):
            with self.subTest(entry=entry),self.assertRaises(PacketError):
                decode(base64.b64encode(entry).decode())

    def test_invalid_state_and_code_combinations_rejected(self):
        invalid=[('ready',-128),('review',0),('missing',None),('ready',True),('unknown',5)]
        for status,code in invalid:
            with self.subTest(status=status,code=code),self.assertRaises(PacketError):
                encode(self.packet([{'id':'a','state':status,'code':code}]))

    def test_file_copy_verifies_before_replacing_predecessor(self):
        valid=encode(self.packet([{'id':'a','code':2,'state':'ready'}]))
        with tempfile.TemporaryDirectory() as folder:
            saved=Path(folder)/'issued.gwr'
            copy(valid,saved)
            self.assertEqual(info(valid)['sha256'],hashlib.sha256(saved.read_bytes()).hexdigest())
            self.assertEqual(info(valid)['bytes'],len(saved.read_bytes()))
            self.assertEqual(open_packet(saved,[6,2])['rows'][0]['value'],10)
            with self.assertRaises(PacketError):
                copy('!',saved)
            self.assertEqual(open_packet(saved),read(decode(valid)))
