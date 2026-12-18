"""Fail-closed supply chain checks, without network or third-party fixtures."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'packaging'))
from dependency_gate import MANIFEST, check_locks, read_manifest, sha256, verify_wheelhouse
from reproducible_build import compare_builds, source_paths


class SupplyChainTests(unittest.TestCase):
    def test_reviewed_manifest_and_declarations_match(self):
        doc=read_manifest(ROOT)
        self.assertEqual(len(doc['packages']),8)
        self.assertEqual(sum(len(p['wheels']) for p in doc['packages']),17)
        self.assertTrue(check_locks(ROOT,doc).startswith('0.1.0a'))

    def test_lock_and_package_metadata_drift_denied(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'packaging').mkdir()
            for f in (MANIFEST,'requirements-build.lock','requirements-release.lock',
                      'requirements-release.txt','requirements-download.txt','setup.py','pyproject.toml'):
                shutil.copyfile(ROOT/f,root/f)
            doc=read_manifest(root)
            for name,old,new in [('requirements-release.lock','--hash=sha256:','--hash=sha512:'),
                                 ('setup.py','cryptography==50.0.0','cryptography==49.0.0'),
                                 ('pyproject.toml','wheel==0.48.0','wheel==0.47.0')]:
                p=root/name;original=p.read_text()
                self.assertIn(old,original)
                p.write_text(original.replace(old,new,1))
                with self.subTest(name=name),self.assertRaises(ValueError):check_locks(root,doc)
                p.write_text(original)
            self.assertTrue(check_locks(root,doc))

    def test_manifest_duplicate_dependency_denied(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'packaging').mkdir()
            doc=read_manifest(ROOT);doc['packages'].append(doc['packages'][0])
            (root/MANIFEST).write_text(json.dumps(doc))
            with self.assertRaises(ValueError):read_manifest(root)

    def fixture(self,root,filename='demo-1.0-py3-none-any.whl',name='demo'):
        path=root/filename
        with ZipFile(path,'w') as z:
            z.writestr('demo-1.0.dist-info/METADATA',f'Name: {name}\nVersion: 1.0\n')
            # Vendored metadata must not be mistaken for root wheel metadata.
            z.writestr('demo/_vendor/other-1.0.dist-info/METADATA','Name: other\nVersion: 1.0\n')
        w=dict(filename=path.name,sha256=sha256(path),size=path.stat().st_size)
        return path,w

    def test_selected_wheel_success_and_same_size_tamper_denied(self):
        with tempfile.TemporaryDirectory() as d:
            path,w=self.fixture(Path(d))
            doc={'packages':[dict(name='demo',version='1.0',group='runtime',wheels=[w])]}
            self.assertEqual(verify_wheelhouse(doc,path.parent)[0]['sha256'],w['sha256'])
            raw=bytearray(path.read_bytes());raw[0]^=1;path.write_bytes(raw)
            self.assertEqual(path.stat().st_size,w['size'])
            with self.assertRaisesRegex(ValueError,'hash/size mismatch'):verify_wheelhouse(doc,path.parent)

    def test_unexpected_missing_duplicate_and_symlink_denied(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);path,w=self.fixture(root)
            doc={'packages':[dict(name='demo',version='1.0',group='runtime',wheels=[w])]}
            extra=root/'unreviewed.whl';extra.write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError,'unreviewed'):verify_wheelhouse(doc,root)
            extra.unlink()
            alias,v=self.fixture(root,'demo-1.0-py2.py3-none-any.whl')
            doc['packages'][0]['wheels'].append(v)
            with self.assertRaisesRegex(ValueError,'duplicate'):verify_wheelhouse(doc,root)
            alias.unlink()
            saved=path.read_bytes();path.unlink()
            with self.assertRaisesRegex(ValueError,'incomplete'):verify_wheelhouse(doc,root)
            with tempfile.TemporaryDirectory() as other:
                target=Path(other)/path.name;target.write_bytes(saved);path.symlink_to(target)
                with self.assertRaisesRegex(ValueError,'unreviewed'):verify_wheelhouse(doc,root)

    def test_metadata_mismatch_denied_even_with_reviewed_hash(self):
        with tempfile.TemporaryDirectory() as d:
            path,w=self.fixture(Path(d),name='imposter')
            doc={'packages':[dict(name='demo',version='1.0',group='runtime',wheels=[w])]}
            with self.assertRaisesRegex(ValueError,'metadata mismatch'):verify_wheelhouse(doc,path.parent)

    def test_differing_clean_builds_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'a').mkdir();(root/'b').mkdir()
            a=root/'a'/'wheel.whl';b=root/'b'/'wheel.whl'
            a.write_bytes(b'abc');b.write_bytes(b'abc')
            self.assertEqual(compare_builds(a,b),sha256(a))
            b.write_bytes(b'abd')
            with self.assertRaisesRegex(ValueError,'not byte-identical'):compare_builds(a,b)

    def test_unreviewed_build_input_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('setup.py','pyproject.toml','evaluation/download_fusion/gear.c','fusion_release/__init__.py'):
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'')
            self.assertEqual(len(source_paths(root)),4)
            (root/'fusion_release'/'unreviewed.so').write_bytes(b'')
            with self.assertRaisesRegex(ValueError,'unreviewed build input'):source_paths(root)


if __name__=='__main__':unittest.main()
