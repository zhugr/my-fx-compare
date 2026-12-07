import tempfile
import unittest
from pathlib import Path
from scripts.build_pages import PUBLIC, build, verify

class PagesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'repo'
        self.out = Path(self.tmp.name) / 'site'
        for name in PUBLIC:
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('public sample', encoding='utf-8')
    def test_exact_allowlist(self):
        build(self.root, self.out)
        verify(self.out)
        self.assertEqual({p.relative_to(self.out).as_posix() for p in self.out.rglob('*') if p.is_file()}, set(PUBLIC)|{'.nojekyll'})
    def test_private_files_excluded(self):
        for name in ('.env','.secrets/key.p12','local_dashboard/server.py','sandbox-result.json','tests/test.py','.git/config'):
            p=self.root/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_text('dummy secret')
        build(self.root,self.out); verify(self.out)
        self.assertFalse((self.out/'.env').exists())
    def test_missing_file_fails(self):
        (self.root/'app.js').unlink()
        with self.assertRaises(ValueError): build(self.root,self.out)
        self.assertFalse(self.out.exists())
    def test_forbidden_marker_fails(self):
        (self.root/'app.js').write_text('X-Dashboard-Token')
        with self.assertRaises(ValueError): build(self.root,self.out)
        self.assertFalse(self.out.exists())
    def test_existing_output_untouched(self):
        self.out.mkdir(); (self.out/'keep').write_text('keep')
        with self.assertRaises(ValueError): build(self.root,self.out)
        self.assertEqual((self.out/'keep').read_text(),'keep')
    def test_extra_file_rejected(self):
        build(self.root,self.out); (self.out/'extra.py').write_text('dummy')
        with self.assertRaises(ValueError): verify(self.out)
    def test_symlink_rejected(self):
        p=self.root/'app.js'; p.unlink()
        try: p.symlink_to(self.root/'index.html')
        except OSError: self.skipTest('Symlink creation unavailable on this machine')
        with self.assertRaises(ValueError): build(self.root,self.out)
    def test_mutation_detected(self):
        build(self.root,self.out); (self.out/'app.js').write_text('-----BEGIN PRIVATE KEY-----')
        with self.assertRaises(ValueError): verify(self.out)
