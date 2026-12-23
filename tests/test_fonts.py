import tempfile
import shutil
import unittest
from pathlib import Path
from corporium import font_catalog
from urllib.parse import urlparse,parse_qs

class FontTests(unittest.TestCase):
    def test_nested_discovery_invalid_file_and_safe_access(self):
        old=font_catalog.ROOT
        with tempfile.TemporaryDirectory() as temp:
            try:
                root=Path(temp);(root/'nested').mkdir()
                shutil.copyfile(old/'Junicode'/'Junicode.ttf',root/'nested'/'renamed.ttf')
                (root/'bad.otf').write_bytes(b'bad font')
                font_catalog.ROOT=root
                data=font_catalog.scan(True)
                self.assertEqual(data['file_count'],1)
                self.assertEqual(data['families'][0]['name'],'Junicode')
                self.assertEqual(len(data['errors']),1)
                fid=parse_qs(urlparse(data['families'][0]['faces'][0]['url']).query)['id'][0]
                self.assertTrue(font_catalog.font_file(fid)[0])
                options=font_catalog.feature_options(data['families'][0]['id'],'regular')
                self.assertIn('ss01',{o['tag'] for o in options})
                with self.assertRaises(ValueError):font_catalog.font_file('../server.py')
                self.assertTrue(font_catalog.valid_font(data['families'][0]['id']))
                self.assertFalse(font_catalog.valid_font('evil";color:red'))
                (root/'nested'/'renamed.ttf').unlink()
                self.assertEqual(font_catalog.scan(True)['file_count'],0)
                with self.assertRaises(ValueError):font_catalog.font_file(fid)
            finally:
                font_catalog.ROOT=old;font_catalog.scan(True)

    def test_font_family_styles(self):
        data=font_catalog.scan(True)
        junicode=next(f for f in data['families'] if f['name']=='Junicode')
        self.assertEqual({f['style'] for f in junicode['faces']},{'normal','italic'})
