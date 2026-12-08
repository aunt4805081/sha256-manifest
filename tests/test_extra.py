import tempfile
import unittest
from pathlib import Path

from manifest_tool.core import build_manifest, verify_manifest


class ExtraFileTest(unittest.TestCase):
    def test_extra_file_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'src'
            root.mkdir()
            (root / 'orders.csv').write_text('id\n1\n', encoding='utf-8')
            manifest = Path(temp) / 'manifest.txt'
            build_manifest(root, manifest)
            (root / 'returns.csv').write_text('id\n2\n', encoding='utf-8')
            result = verify_manifest(root, manifest)
            self.assertFalse(result.ok)
            self.assertEqual(result.extra, ('returns.csv',))
