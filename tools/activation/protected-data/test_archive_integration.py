"""Exercise the actual generic parser on an original, synthetic archive."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile
from integrate_archive_headers import integrate

here=Path(__file__).resolve().parent
def prepare(engine, target):
    for rel in ("dm/host/romfs_image.h","dm/host/romfs_identity.h","dm/gfx/nvn/msl_image.h"):
        output=target/rel
        output.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(engine/rel,output)
    integrate(target)

def test(engine):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        prepare(engine,root)
        subprocess.run(["python3",str(here/"make_archive_fixture.py"),str(root/"fixture")],check=True)
        subprocess.run(["cc","-std=gnu11","-O2","-pthread",
            "-I"+str(root/"dm/host"),"-I"+str(root/"dm/gfx/nvn"),
            str(here/"archive_integration_test.c"),str(here/"archive_integration_driver.c"),
            str(root/"dm/host/protected_archive_io.c"),"-o",str(root/"test")],check=True)
        subprocess.run([str(root/"test"),str(root/"fixture/original-archive.img"),
            str(root/"fixture/data/archive.img.nxdata")],check=True)
    print("PASS: actual generic archive index, logical size, identity, read and mapped range; denied after revocation")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("engine",type=Path)
    test(p.parse_args().engine)
