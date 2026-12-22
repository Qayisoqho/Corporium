"""Group context/notes never rewrite shared sentences or membership."""
import json
import sqlite3
from pathlib import Path
from unittest import mock
import unittest
import test_example_groups
from corporium import server
from corporium import example_groups
from corporium import languages
from corporium.restore_backup import restore


class GroupContextTests(unittest.TestCase):
    setUp = test_example_groups.ExampleGroupTests.setUp
    tearDown = test_example_groups.ExampleGroupTests.tearDown
    call = test_example_groups.ExampleGroupTests.call
    example = test_example_groups.ExampleGroupTests.example
    create = test_example_groups.ExampleGroupTests.create
    group = test_example_groups.ExampleGroupTests.group
    undo = test_example_groups.ExampleGroupTests.undo

    def edit(self, group, context='新的语境\n第二行', notes='组笔记 <>&\n  保留空格'):
        return self.call('/api/example-group-context', dict(id=group['id'], revision=group['revision'], context=context, notes=notes))

    def test_metadata_only_atomic_undo_redo_and_noop(self):
        g = self.group(self.create()['id'])
        with mock.patch.object(example_groups, 'detail', side_effect=AssertionError('must not load sentence bodies')):
            code, result = self.edit(g)
        self.assertEqual(code, 200, result)
        after = self.group(g['id'])
        self.assertEqual(after['members'], g['members'])
        self.assertEqual(after['body']['context'], '新的语境\n第二行')
        self.assertEqual(after['notes'], '组笔记 <>&\n  保留空格')
        self.assertNotIn('notes', after['body'])
        generation = self.call('/api/undo-state')[1]['generation']
        self.assertEqual(self.edit(after)[0], 200)
        self.assertEqual(self.call('/api/undo-state')[1]['generation'], generation)
        self.undo()
        restored = self.group(g['id'])
        self.assertEqual(restored['body'], g['body'])
        self.assertEqual(restored['notes'], '')
        self.assertEqual(restored['members'], g['members'])
        self.undo(True)
        self.assertEqual(self.group(g['id'])['notes'], after['notes'])

    def test_stale_invalid_and_foreign_requests_keep_both_fields(self):
        g = self.create()
        self.assertEqual(self.edit(g)[0], 200)
        saved = self.group(g['id'])
        self.assertEqual(self.edit(g, 'lost', 'lost')[0], 400)
        for context, notes in [(None, 'x'), ('x', None), ('x'*20001, 'x'), ('x','x'*20001)]:
            self.assertEqual(self.edit(saved, context, notes)[0], 400)
        with server.connect() as db:
            db.execute("INSERT INTO languages VALUES('foreign','foreign','{}',1)")
            with self.assertRaises(ValueError):
                example_groups.mutate(db, 'foreign', 'context', dict(id=g['id'],revision=saved['revision'],context='',notes=''))
        self.assertEqual(self.group(g['id']), saved)
        self.assertEqual(self.edit(saved, '', '')[0], 200)
        self.assertEqual(self.group(g['id'])['notes'], '')

    def test_history_failure_rolls_back_both_fields(self):
        g = self.group(self.create()['id'])
        generation = self.call('/api/undo-state')[1]['generation']
        with mock.patch.object(server.journal, 'record', side_effect=ValueError('injected history failure')):
            self.assertEqual(self.edit(g)[0], 400)
        self.assertEqual(self.group(g['id']), g)
        self.assertEqual(self.call('/api/undo-state')[1]['generation'], generation)

    def test_notes_search_exchange_and_old_bundle(self):
        g = self.create();self.edit(g, 'context', 'unique-group-note')
        found = self.call('/api/example-groups-library?q=unique-group-note')[1]
        self.assertEqual(found['group_total'], 1)
        self.assertEqual(len(found['items'][0]['group']['members']), 2)
        with server.connect() as db:
            from corporium import language_exchange
            bundle = language_exchange.export_bundle(db, 'ordos')
            for lid in ('copy','old'):
                db.execute('INSERT INTO languages VALUES(?,?,?,1)', (lid,lid,'{}'))
            languages.import_bundle(db, bundle, 'copy')
            self.assertEqual(db.execute("SELECT notes FROM example_groups WHERE language_id='copy'").fetchone()[0], 'unique-group-note')
            # The legacy exchange format predates the optional notes column.
            for row in bundle['example_groups']:row.pop('notes')
            languages.import_bundle(db, bundle, 'old')
            self.assertEqual(db.execute("SELECT notes FROM example_groups WHERE language_id='old'").fetchone()[0], '')

    def test_backup_restore_notes_and_history(self):
        g = self.create();self.edit(g)
        path = Path(self.temp.name)/'notes.json'
        path.write_text(json.dumps(self.call('/api/backup')[1]), encoding='utf-8')
        target = Path(self.temp.name)/'restored.sqlite3';restore(path,target);server.DB=target
        self.assertEqual(self.group(g['id'])['notes'], '组笔记 <>&\n  保留空格')
        self.undo();self.assertEqual(self.group(g['id'])['notes'], '')
        self.undo(True);self.assertEqual(self.group(g['id'])['body']['context'], '新的语境\n第二行')

    def test_old_schema_upgrade_backs_up_and_keeps_legacy_history(self):
        g = self.group(self.create()['id'])
        with server.connect(audit=False) as db:
            for name, in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='example_groups'").fetchall():
                db.execute('DROP TRIGGER "'+name.replace('"','""')+'"')
            db.execute('ALTER TABLE example_groups DROP COLUMN notes')
            self.assertTrue(example_groups.notes_needed(db))
            for step in db.execute('SELECT id,changes FROM undo_steps').fetchall():
                changes=json.loads(step['changes'])
                for change in changes:
                    if change['table']=='example_groups':
                        for side in ('before','after'):
                            if change[side]:change[side].pop('notes',None)
                db.execute('UPDATE undo_steps SET changes=? WHERE id=?',(json.dumps(changes),step['id']))
        with mock.patch.object(server.backup_policy,'sqlite_snapshot',wraps=server.backup_policy.sqlite_snapshot) as backup:
            server.init()
            self.assertTrue(backup.called)
        restored = self.group(g['id'])
        self.assertEqual(restored['body'], g['body'])
        self.assertEqual(restored['members'], g['members'])
        self.assertEqual(restored['notes'], '')
        # Group creation itself predates any note edit and must still undo/redo.
        self.undo();self.assertEqual(self.call('/api/example-group?id='+g['id'])[0],400)
        self.undo(True);self.assertEqual(self.group(g['id'])['notes'], '')


if __name__ == '__main__':unittest.main()
