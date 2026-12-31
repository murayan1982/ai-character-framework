"""Synthetic fixed-input checks for v6.2.0, with no project or network imports."""
import io
import json
import subprocess
from types import SimpleNamespace
from unittest.mock import patch
import zipfile
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import build_v620_release_package as build
import check_v620_release_package as checker
from smoke_v620_version_metadata import VERSIONS, MANIFEST

def fixture():
    data={p:b"synthetic test material\n" for p in build.REQUIRED}
    data[".env.example"] = (Path(__file__).resolve().parents[1] / ".env.example").read_bytes()
    data["framework/version.py"]="".join(f"{k}={v!r}\n" for k,v in VERSIONS.items()).encode()
    data["pyproject.toml"]=b'[tool.setuptools.dynamic.version]\nattr="framework.version.FRAMEWORK_SOURCE_VERSION"\n'
    data[MANIFEST]=build.canonical({"root_public_exports":[f"name{i}" for i in range(127)]})
    data["requirements.txt"]=b"synthetic==1.0\n"
    return data

def instruments(data):
    manifest=build.canonical(dict(schema="FW620_INPUT_V1",commit="a"*40,tree="b"*40,
        environment=build.environment(),files={k:build.entry(v) for k,v in data.items()},
        reviewed=[".env.example"],dependency_sha256=build.sha(data["requirements.txt"])))
    approval=build.canonical(dict(schema="FW620_APPROVAL_V1",mode="candidate",name=build.CANDIDATE,
        commit="a"*40,tree="b"*40,manifest_sha256=build.sha(manifest),decision="APPROVED",version="6.2.0"))
    return manifest,approval,build.sha(manifest),build.sha(approval),"candidate"

class Synthetic(unittest.TestCase):
    def setUp(self):
        self.data=fixture()
        self.inputs=instruments(self.data)

    def test_c1_t1_version_and_approval_boundaries(self):
        self.assertEqual(build.CANDIDATE, "ai-character-framework_v6.2.0-candidate.zip")
        self.assertEqual(build.FORMAL, "ai-character-framework_v6.2.0.zip")
        self.assertEqual([VERSIONS[key] for key in ("FRAMEWORK_SOURCE_VERSION",
                         "LATEST_PUBLISHED_RELEASE", "TEXT_CHAT_API_VERSION")], ["6.2.0", "6.1.1", "4.2"])
        m, a, h, d, mode = self.inputs
        self.assertEqual(json.loads(m)["schema"], "FW620_INPUT_V1")
        self.assertEqual(json.loads(a)["schema"], "FW620_APPROVAL_V1")
        for field, value in (("schema", "FW611_APPROVAL_V1"), ("version", "6.1.1"),
                             ("mode", "formal"), ("name", build.FORMAL)):
            bad = build.canonical(dict(json.loads(a), **{field: value}))
            with self.assertRaisesRegex(ValueError, "approval binding"):
                build.validate(self.data, m, bad, h, build.sha(bad), mode)
        bad = build.canonical(dict(json.loads(m), schema="FW611_INPUT_V1"))
        with self.assertRaisesRegex(ValueError, "manifest policy"):
            build.validate(self.data, bad, a, build.sha(bad), d, mode)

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

    def test_c1_t3_required_modules(self):
        for path in ("framework/_structured_schema.py", "framework/_structured_text.py",
                     "framework/facade.py", "framework/text_generation_settings.py",
                     "framework/session_compatibility.py", "llm/factory.py", "llm/openai_engine.py",
                     "tests/test_structured_output.py", "docs/app_integration_contract.md"):
            with self.subTest(path=path):
                data = dict(self.data)
                del data[path]
                with self.assertRaisesRegex(ValueError, "required"):
                    build.validate(data, *instruments(data))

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
        with self.assertRaisesRegex(ValueError, "manifest digest"):
            build.validate(self.data,m,a,"0"*64,d,mode)
        with self.assertRaisesRegex(ValueError, "approval binding"):
            build.validate(self.data,m,a,h,d,"formal")
        with self.assertRaisesRegex(ValueError,"approval digest"):
            build.validate(self.data,m,a,h,"0"*64,mode)
        bad=build.canonical(dict(json.loads(a),tree="c"*40))
        with self.assertRaisesRegex(ValueError,"approval binding"):
            build.validate(self.data,m,bad,h,build.sha(bad),mode)

    def test_06_version(self):
        self.data["framework/version.py"]=self.data["framework/version.py"].replace(b"6.2.0",b"6.2.1")
        with self.assertRaisesRegex(ValueError,"version mismatch"):
            build.validate(self.data,*instruments(self.data))

    def test_07_exclusions(self):
        for name in (".env","logs/report.txt","../bad.py","vendor/file.py","private/a.txt",
                     "docs/v620_tasklist.md","docs/v620_roadmap.md","docs/v620_requirements.md",
                     "docs/v611_tasklist.md","docs/v611_roadmap.md",".git/config.txt","temp/file.txt",
                     "VoiceMystery/test.py","__pycache__/file.py","x.zip","credentials.json","CON.py",
                     "logs/test.py","test.log.txt","api_key.txt","C:/bad.py","foo\bar.py"):
            with self.subTest(path=name):
                data=dict(self.data)
                data[name]=b"excluded"
                with self.assertRaises(ValueError):
                    build.validate(data,*instruments(data))

    def test_r1_parent_path_collisions(self):
        pairs = (
            ("R1-T1", "Case.py", "case.py/child.txt"),
            ("R1-T2", "case.py/child.txt", "Case.py"),
            ("R1-T3", "Nested/Folder/Item.py", "nested/fOLDER/ITEM.PY/sub/child.txt"),
            ("R1-T4", "Case.py", "Case.py/child.txt"),
        )
        for case, first, second in pairs:
            with self.subTest(case=case):
                data = {**self.data, first: b"first", second: b"second"}
                with self.assertRaisesRegex(ValueError, "prefix collision"):
                    build.validate(data, *instruments(data))
        with self.subTest(case="R1-T5"):
            data = {**self.data, "Case.py": b"file", "case.py.extra/child.txt": b"child"}
            build.validate(data, *instruments(data))

    def test_c1_t5_membership_and_template(self):
        for extra in ({"readme.md": b"collision"}, {"README.md/nested.py": b"prefix"},
                      {".env.example": b"unapproved template"}):
            data = {**self.data, **extra}
            with self.assertRaises(ValueError):
                build.validate(data, *instruments(data))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "input.py"
            path.write_bytes(b"synthetic")
            (root / "link.py").hardlink_to(path)
            with self.assertRaisesRegex(ValueError, "linked"):
                build.collect(root)

    def test_c1_t6_archive_integrity(self):
        raw = build.pack(self.data)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            i = archive.infolist()[0]
            start = i.header_offset + 30 + len(i.filename.encode()) + len(i.extra)
        damaged = bytearray(raw)
        damaged[start] ^= 1
        for bad in (bytes(damaged), raw + b"extra"):
            with self.assertRaises((ValueError, zipfile.BadZipFile, build.zlib.error)):
                checker.verify(bad, build.sidecar(bad, build.CANDIDATE), build.CANDIDATE, self.data)
        # Alter only the central directory CRC, retaining a valid outer sidecar.
        crc_error = bytearray(raw)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            crc_error[archive.start_dir + 16] ^= 1
        bad_crc = bytes(crc_error)
        with self.assertRaisesRegex(zipfile.BadZipFile, "CRC"):
            checker.verify(bad_crc, build.sidecar(bad_crc, build.CANDIDATE),
                           build.CANDIDATE, self.data)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("duplicate.txt", b"one")
            with self.assertWarns(UserWarning):
                archive.writestr("duplicate.txt", b"two")
        duplicate = buffer.getvalue()
        with self.assertRaisesRegex(ValueError, "membership"):
            checker.verify(duplicate, build.sidecar(duplicate, build.CANDIDATE),
                           build.CANDIDATE, {"duplicate.txt": b"one"})

    def test_08_reproducibility(self):
        outputs=[]
        for case in ("one","two"):
            with TemporaryDirectory(prefix="fw620-"+case) as temp:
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

    def test_c1_t2_exclusive_output(self):
        with TemporaryDirectory() as tmp:
            archive = Path(tmp) / "synthetic.zip"
            side = archive.with_name(archive.name + ".sha256")
            args = SimpleNamespace(archive=archive)
            with patch.object(build, "arguments", return_value=args), \
                    patch.object(build, "load", return_value=(self.data, {})):
                build.main()
                raw = archive.read_bytes()
                self.assertEqual(side.read_bytes(), build.sidecar(raw, archive.name))
                with self.assertRaisesRegex(ValueError, "output exists"):
                    build.main()
                self.assertEqual(archive.read_bytes(), raw)
                self.assertEqual(side.read_bytes(), build.sidecar(raw, archive.name))

    def test_c1_t7_mode_independence(self):
        m, a, h, _, _ = self.inputs
        formal = build.canonical(dict(json.loads(a), mode="formal", name=build.FORMAL))
        build.validate(self.data, m, formal, h, build.sha(formal), "formal")
        raw = build.pack(self.data)
        side = build.sidecar(raw, build.FORMAL)
        self.assertEqual(checker.verify(raw, side, build.FORMAL, self.data)["sha256"], build.sha(raw))
        self.assertNotEqual(side, build.sidecar(raw, build.CANDIDATE))
        self.assertEqual(raw, build.pack(self.data))

    def test_c1_t8_offline_smoke(self):
        smoke = Path(__file__).resolve().parents[1] / "scripts/smoke_v620_version_metadata.py"
        with TemporaryDirectory() as cwd:
            result = subprocess.run([sys.executable, "-I", "-B", str(smoke)], cwd=cwd,
                                    capture_output=True, check=True, timeout=30)
        evidence = json.loads(result.stdout)
        self.assertEqual(evidence["versions"], VERSIONS)
        self.assertEqual(evidence["exports"], 127)
        self.assertEqual(evidence["raw"], "DISABLED")
        self.assertEqual(evidence["raw_engine_calls"], 0)
        self.assertEqual(evidence["structured"], "PASS")
        self.assertEqual(evidence["fake_calls"], 1)

if __name__=="__main__":
    unittest.main(verbosity=2,failfast=True)
