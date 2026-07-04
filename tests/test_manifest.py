import tempfile
import unittest
from pathlib import Path

from manifest_tool.core import (
    Entry,
    ManifestError,
    ManifestStore,
    build_manifest,
    read_manifest,
    scan_directory,
    verify_manifest,
    write_manifest,
)


class ManifestTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / 'src'
        self.root.mkdir()
        (self.root / 'orders.csv').write_text('id,total\n1,10\n', encoding='utf-8')
        (self.root / 'customers.csv').write_text('id,name\n1,ana\n', encoding='utf-8')
        (self.root / '.hidden.csv').write_text('skip\n', encoding='utf-8')
        (self.root / 'export.tmp').write_text('skip\n', encoding='utf-8')

    def tearDown(self):
        self.temp.cleanup()

    def test_scan_skips_hidden_and_temporary_files(self):
        entries = scan_directory(self.root)
        self.assertEqual([item.path for item in entries], ['customers.csv', 'orders.csv'])

    def test_build_and_verify_round_trip(self):
        manifest = Path(self.temp.name) / 'manifest.txt'
        entries = build_manifest(self.root, manifest)
        self.assertEqual(len(entries), 2)
        result = verify_manifest(self.root, manifest)
        self.assertTrue(result.ok)
        self.assertEqual(result.missing, ())
        self.assertEqual(result.changed, ())

    def test_verify_reports_changed_and_missing(self):
        manifest = Path(self.temp.name) / 'manifest.txt'
        build_manifest(self.root, manifest)
        (self.root / 'orders.csv').write_text('id,total\n1,11\n', encoding='utf-8')
        (self.root / 'customers.csv').unlink()
        result = verify_manifest(self.root, manifest)
        self.assertFalse(result.ok)
        self.assertEqual(result.changed, ('orders.csv',))
        self.assertEqual(result.missing, ('customers.csv',))

    def test_verify_reports_extra_files(self):
        manifest = Path(self.temp.name) / 'manifest.txt'
        build_manifest(self.root, manifest)
        (self.root / 'returns.csv').write_text('id\n1\n', encoding='utf-8')
        result = verify_manifest(self.root, manifest)
        self.assertEqual(result.extra, ('returns.csv',))

    def test_sqlite_store_round_trip(self):
        db_path = Path(self.temp.name) / 'manifest.sqlite'
        entries = scan_directory(self.root)
        with ManifestStore(db_path) as store:
            store.replace(entries)
        with ManifestStore(db_path) as store:
            self.assertEqual(store.entries(), entries)

    def test_manifest_parser_rejects_bad_digest(self):
        manifest = Path(self.temp.name) / 'bad.txt'
        manifest.write_text('not-a-digest  file.csv\n', encoding='utf-8')
        with self.assertRaises(ManifestError):
            read_manifest(manifest)

    def test_write_manifest_sorts_paths(self):
        out = Path(self.temp.name) / 'sorted.txt'
        write_manifest([Entry('b.csv', 'a' * 64, 2), Entry('a.csv', 'b' * 64, 1)], out)
        lines = out.read_text(encoding='utf-8').splitlines()
        self.assertTrue(lines[0].endswith('a.csv'))
        self.assertTrue(lines[1].endswith('b.csv'))
