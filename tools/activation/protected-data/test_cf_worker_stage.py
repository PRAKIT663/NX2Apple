import contextlib
import copy
import io
import unittest
from cf_worker_stage import execute, CheckError, EXPECTED_DB

ACTIVE="10000000-0000-0000-0000-000000000001"
NEW="10000000-0000-0000-0000-000000000002"
SETTINGS={"bindings":[{"name":"DB","type":"d1","id":EXPECTED_DB},
                      {"name":"ADMIN_TOKEN","type":"secret_text"},
                      {"name":"PROTECTED_DATA_ROOTS","type":"secret_text"}],
          "compatibility_date":"2026-11-28"}
class Fake:
    def __init__(self):
        self.settings=copy.deepcopy(SETTINGS); self.latest=ACTIVE;self.uploads=[]
    def call(self,path,body=None,content_type=None):
        if path=="/deployments":
            return {"deployments":[{"versions":[{"version_id":ACTIVE,"percentage":100}]}]}
        if path=="/versions":return {"items":[{"id":self.latest}]}
        if path=="/settings":return self.settings
        if path=="/versions/"+ACTIVE:
            return {"id":ACTIVE,"resources":{"script_runtime":{"compatibility_date":"2026-11-28","compatibility_flags":[]}}}
        if path=="/versions?bindings_inherit=strict":
            self.uploads.append((body,content_type));self.latest=NEW;return {"id":NEW}
        raise AssertionError("Unexpected API path")

class StageTests(unittest.TestCase):
    def check(self,client,mode):
        with contextlib.redirect_stdout(io.StringIO()):
            return execute(client,mode,b"export default {}","a"*40)
    def test_readonly(self):
        c=Fake();self.assertIsNone(self.check(c,"check"));self.assertFalse(c.uploads)
    def test_stage(self):
        c=Fake();self.assertEqual(self.check(c,"stage"),NEW)
        b,content_type=c.uploads[0];self.assertIn(b'"type":"inherit"',b)
        self.assertIn(b'"name":"ADMIN_TOKEN"',b)
        self.assertIn(b'"name":"PROTECTED_DATA_ROOTS"',b)
        self.assertIn(b'"name":"DB"',b)
        self.assertNotIn(b'"text":',b)
        self.assertIn("multipart/form-data",content_type)
    def test_wrong_database(self):
        c=Fake();c.settings["bindings"][0]["id"]="wrong"
        with self.assertRaises(CheckError):self.check(c,"stage")
        self.assertFalse(c.uploads)
    def test_missing_secret(self):
        c=Fake();c.settings["bindings"].pop()
        with self.assertRaises(CheckError):self.check(c,"stage")
        self.assertFalse(c.uploads)
    def test_inactive_latest(self):
        c=Fake();c.latest=NEW
        with self.assertRaises(CheckError):self.check(c,"stage")
        self.assertFalse(c.uploads)
if __name__=="__main__":unittest.main()
