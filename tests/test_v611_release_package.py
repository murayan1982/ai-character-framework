"""Synthetic fixed-input checks for v6.1.1, with no project or network imports."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import build_v611_release_package as build
import check_v611_release_package as checker
from smoke_v611_version_metadata import VERSIONS, MANIFEST

def fixture():
    data={p:b"synthetic test material\n" for p in build.REQUIRED}
    data["framework/version.py"]="".join(f"{k}={v!r}\n" for k,v in VERSIONS.items()).encode()
    data["pyproject.toml"]=b'[tool.setuptools.dynamic.version]\nattr="framework.version.FRAMEWORK_SOURCE_VERSION"\n'
    data[MANIFEST]=build.canonical({"root_public_exports":[f"name{i}" for i in range(127)]})
    data["requirements.txt"]=b"synthetic==1.0\n"
    return data

def instruments(data):
    manifest=build.canonical(dict(schema="FW611_INPUT_V1",commit="a"*40,tree="b"*40,
        environment=build.environment(),files={k:build.entry(v) for k,v in data.items()},
        reviewed=[".env.example"],dependency_sha256=build.sha(data["requirements.txt"])))
    approval=build.canonical(dict(schema="FW611_APPROVAL_V1",mode="candidate",name=build.CANDIDATE,
        commit="a"*40,tree="b"*40,manifest_sha256=build.sha(manifest),decision="APPROVED",version="6.1.1"))
    return manifest,approval,build.sha(manifest),build.sha(approval),"candidate"

class Synthetic(unittest.TestCase):
    def setUp(self):
        self.data=fixture()
        self.inputs=instruments(self.data)

    def test_01_normal(self):
        build.validate(self.data,*self.inputs)
        raw=build.pack(self.data)
        side=build.sidecar(raw,build.CANDIDATE)
        self.assertEqual(checker.verify(raw,side,build.CANDIDATE,self.data)["entries"],len(self.data))
        with self.assertRaisesRegex(ValueError,"sidecar"):
            checker.verify(raw,side+b"x",build.CANDIDATE,self.data)
        with self.assertRaisesRegex(ValueError,"membership"):
            checker.verify(raw,side,build.CANDIDATE,dict(self.data,extra=b"bad"))

    def test_02_missing(self):
        del self.data["README.md"]
        with self.assertRaisesRegex(ValueError,"membership"):
            build.validate(self.data,*self.inputs)
        with self.assertRaisesRegex(ValueError,"required"):
            build.validate(self.data,*instruments(self.data))

    def test_03_unapproved(self):
        self.data["extra.py"]=b"extra"
        with self.assertRaisesRegex(ValueError,"membership"):
            build.validate(self.data,*self.inputs)

    def test_04_hash(self):
        self.data["README.md"]=b"changed"
        with self.assertRaisesRegex(ValueError,"file digest"):
            build.validate(self.data,*self.inputs)

    def test_05_approval(self):
        m,a,h,d,mode=self.inputs
        with self.assertRaisesRegex(ValueError,"approval digest"):
            build.validate(self.data,m,a,h,"0"*64,mode)
        bad=build.canonical(dict(json.loads(a),tree="c"*40))
        with self.assertRaisesRegex(ValueError,"approval binding"):
            build.validate(self.data,m,bad,h,build.sha(bad),mode)

    def test_06_version(self):
        self.data["framework/version.py"]=self.data["framework/version.py"].replace(b"6.1.1",b"6.1.2")
        with self.assertRaisesRegex(ValueError,"version mismatch"):
            build.validate(self.data,*instruments(self.data))

    def test_07_exclusions(self):
        for name in (".env","logs/report.txt","../bad.py","vendor/file.py","private/a.txt",
                     "docs/v611_tasklist.md","x.zip","credentials.json","CON.py"):
            with self.subTest(path=name):
                data=dict(self.data)
                data[name]=b"excluded"
                with self.assertRaises(ValueError):
                    build.validate(data,*instruments(data))

    def test_08_reproducibility(self):
        outputs=[]
        for case in ("one","two"):
            with TemporaryDirectory(prefix="fw611-"+case) as temp:
                root=Path(temp)
                for name,raw in fixture().items():
                    path=root/name
                    path.parent.mkdir(parents=True,exist_ok=True)
                    path.write_bytes(raw)
                data=build.collect(root)
                build.validate(data,*self.inputs)
                archive=build.pack(data)
                side=build.sidecar(archive,build.CANDIDATE)
                result=checker.verify(archive,side,build.CANDIDATE,data)
                print(case,json.dumps(result,sort_keys=True),flush=True)
                outputs.append((archive,side))
        self.assertEqual(outputs[0],outputs[1])

if __name__=="__main__":
    unittest.main(verbosity=2,failfast=True)
