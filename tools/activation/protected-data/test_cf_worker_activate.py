import contextlib
import io
import json
import unittest
from cf_worker_activate import execute, PREVIOUS, STAGED, CheckError
from test_cf_worker_stage import SETTINGS

class Fake:
    def __init__(self):
        self.active=PREVIOUS
        self.latest=STAGED
        self.writes=[]
    def call(self,path,body=None,content_type=None):
        if path=="/deployments":
            if body is not None:
                self.writes.append(body)
                d=json.loads(body);self.active=d["versions"][0]["version_id"]
                return d
            return {"deployments":[{"versions":[{"version_id":self.active,"percentage":100}]}]}
        if path=="/versions":return {"items":[{"id":self.latest}]}
        if path=="/settings":return SETTINGS
        if path=="/versions/"+STAGED:return {"id":STAGED}
        raise AssertionError("Unexpected request")
class Tests(unittest.TestCase):
    def run_mode(self,c,mode):
        with contextlib.redirect_stdout(io.StringIO()):execute(c,mode)
    def test_check(self):
        c=Fake();self.run_mode(c,"check");self.assertEqual(c.writes,[])
    def test_activate_and_rollback(self):
        c=Fake();self.run_mode(c,"activate"); self.assertEqual(c.active,STAGED)
        self.run_mode(c,"activate");self.assertEqual(len(c.writes),1)
        self.run_mode(c,"rollback");self.assertEqual(c.active,PREVIOUS)
        self.assertEqual(len(c.writes),2)
    def test_unexpected_version(self):
        c=Fake();c.latest=PREVIOUS
        with self.assertRaises(CheckError):self.run_mode(c,"activate")
        self.assertFalse(c.writes)
if __name__=="__main__":unittest.main()
