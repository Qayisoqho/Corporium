import base64
import io
import unittest
import zipfile
from unittest.mock import patch

from corporium import server
from corporium import publishing_export as x
from corporium import language_exchange
import test_server
import test_gloss_inheritance


class PublishingTests(unittest.TestCase):
    setUp = test_server.APITests.setUp
    tearDown = test_server.APITests.tearDown
    call = test_server.APITests.call

    def seed(self):
        code, result = self.call('/api/import', {'title': '虚构材料', 'content': '#gloss([ə́], (([a],[PST]),([b],[])), [译文])'})
        self.assertEqual(code, 200, result)
        return result['id']

    def test_snapshot_preserves_typed_data_and_journal(self):
        tid = self.seed()
        state = self.call('/api/undo-state')[1]
        with server.connect(audit=False) as db:
            changes = db.total_changes
            result = x.snapshot(db, {'id': tid}, 'ordos')
            self.assertEqual(db.total_changes, changes)
        self.assertEqual(result['title'], '虚构材料')
        body = result['records'][0]['body']
        self.assertEqual(body['ipa'], 'ə́')
        self.assertEqual([w['gloss'] for w in body['words']], ['PST', ''])
        self.assertEqual(self.call('/api/undo-state')[1], state)
        code, result = self.call('/api/publishing-data', {'id': tid, '_language': 'ordos'})
        self.assertEqual(code, 200, result)
        self.assertEqual(len(result['records']), 1)

    def test_empty_text_and_wrong_language_are_rejected(self):
        tid = self.seed()
        with server.connect(audit=False) as db:
            with self.assertRaises(ValueError):
                x.snapshot(db, {'id': tid}, 'other')
        self.assertEqual(self.call('/api/publishing-data', {'id': 'missing'})[0], 400)

    def test_files_are_bound_to_project_and_type_and_zip_is_offline(self):
        result = x.stage(server.DB, {'name': '虚构', 'files': [{'name': '虚构.typ', 'text': '#import "corporium-gloss-v1.typ": *'}, {'name': 'corporium-gloss-v1.typ', 'text': '// helper v1'}]})
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(result['data']))) as archive:
            self.assertEqual(set(archive.namelist()), {'虚构.typ', 'corporium-gloss-v1.typ'})
        path = language_exchange.staged(server.DB, result['token'], 'publishing-export')
        self.assertTrue(path.is_file())
        for db, kind in [(server.DB.parent/'other.sqlite3', 'publishing-export'), (server.DB, 'text-export')]:
            with self.assertRaises(ValueError):
                language_exchange.staged(db, result['token'], kind)

    def test_unsafe_names_types_duplicates_and_sizes_fail_without_staging(self):
        for name in ['../bad.tex', 'C:\\bad.tex', 'CON.tex', 'bad.exe', 'bad.tex.', 'bad\x00.tex']:
            with self.subTest(name=name), self.assertRaises(ValueError):
                x.stage(server.DB, {'files': [{'name': name, 'text': 'x'}]})
        with self.assertRaises(ValueError):
            x.stage(server.DB, {'files': [{'name': 'a.tex', 'text': 'x'}, {'name': 'A.tex', 'text': 'y'}]})
        with patch.object(x, 'MAX_BYTES', 20), self.assertRaises(ValueError):
            x.stage(server.DB, {'files': [{'name': 'a.tex', 'text': 'x'*21}]})
        with self.assertRaises(ValueError):
            x.stage(server.DB, {'files': [{'name': 'a.png', 'data': base64.b64encode(b'not PNG').decode()}]})

    def test_staging_is_read_only_and_cannot_be_used_cross_origin(self):
        self.seed()
        state = self.call('/api/undo-state')[1]
        payload = {'files': [{'name': '虚构.tex', 'text': '\\documentclass{article}'}]}
        code, result = self.call('/api/publishing-stage', payload)
        self.assertEqual(code, 200, result)
        self.assertEqual(result['kind'], 'publishing-export')
        self.assertEqual(self.call('/api/undo-state')[1], state)
        self.assertEqual(self.call('/api/publishing-stage', payload, 'https://example.com')[0], 403)


class PublishingInheritanceTests(unittest.TestCase):
    for name in ('setUp', 'tearDown', 'call', 'seed', 'entries', 'undo', 'api', 'word', 'example', 'detail', 'link', 'fixture', 'change'):
        locals()[name] = getattr(test_gloss_inheritance.GlossInheritanceTests, name)

    def test_snapshot_reads_current_inherited_gloss_after_edit_and_undo(self):
        entry, independent, target = self.fixture('手写')
        def value():
            code, result = self.call('/api/publishing-data', {'id': entry['text_id']})
            self.assertEqual(code, 200, result)
            return result['records'][0]['body']['words'][0]['gloss']
        self.assertEqual(value(), '家')
        self.change(target, '住所')
        self.assertEqual(value(), '住所')
        self.undo()
        self.assertEqual(value(), '家')


if __name__ == '__main__':
    unittest.main()
