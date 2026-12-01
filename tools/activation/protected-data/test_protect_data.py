import os
import tempfile
import unittest
from pathlib import Path
from cryptography.exceptions import InvalidTag
from protect_data import pack, unpack, Package, HEADER

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.source=self.root/'source'
        self.output=self.root/'data.nxdata'
        self.key=os.urandom(32)
        self.data=bytes(range(256))*50
        self.source.write_bytes(self.data)
        pack(self.source,self.output,self.key,4096)
    def tearDown(self):
        self.tmp.cleanup()
    def test_roundtrip_and_range(self):
        with Package(self.output,self.key) as p:
            self.assertEqual(p.read_range(4050,5000),self.data[4050:9050])
            self.assertEqual(p.read_range(len(self.data),0),b'')
        restored=self.root/'restored'
        unpack(self.output,restored,self.key)
        self.assertEqual(restored.read_bytes(),self.data)
    def test_wrong_key(self):
        with self.assertRaises(InvalidTag):
            Package(self.output,os.urandom(32))
    def test_tamper_header(self):
        b=bytearray(self.output.read_bytes()); b[24]^=1; self.output.write_bytes(b)
        with self.assertRaises(InvalidTag):
            Package(self.output,self.key)
    def test_tamper_later_chunk(self):
        b=bytearray(self.output.read_bytes()); b[HEADER.size+4096+16+17]^=1; self.output.write_bytes(b)
        with Package(self.output,self.key) as p:
            with self.assertRaises(InvalidTag): p.read_chunk(1)
        restored=self.root/'restored'
        with self.assertRaises(InvalidTag): unpack(self.output,restored,self.key)
        self.assertFalse(restored.exists())
    def test_truncation(self):
        self.output.write_bytes(self.output.read_bytes()[:-1])
        with self.assertRaises(ValueError): Package(self.output,self.key)
    def test_empty(self):
        self.source.write_bytes(b''); out=self.root/'empty'
        pack(self.source,out,self.key,4096)
        with Package(out,self.key) as p: self.assertEqual(p.read_chunk(0),b'')
    def test_range_and_output_safety(self):
        with Package(self.output,self.key) as p:
            with self.assertRaises(ValueError): p.read_range(len(self.data),1)
            with self.assertRaises(ValueError): p.read_chunk(-1)
        with self.assertRaises(FileExistsError): pack(self.source,self.output,self.key,4096)
if __name__=='__main__': unittest.main()
