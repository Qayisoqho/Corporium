"""Native authorities, old deletion histories, and migration rollback."""
import json
import sqlite3
from pathlib import Path
import unittest

from corporium import association_rows
from corporium import independent_annotations
from corporium import morphology
from corporium import server
from corporium import source_schema
from corporium import save_validation
from corporium import lexicon
import test_morphology
from corporium import word_values
from corporium import undo_codec


class AssociationRowsTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','seed','entries','undo','tag','word','link'):
        locals()[name]=getattr(test_morphology.MorphologyTests,name)

    def test_indexed_homonym_column_is_the_only_number_authority(self):
        tag=self.tag()
        target=self.word(tag)
        with server.connect(audit=False) as db:
            marker=db.execute("SELECT value_type,value FROM dictionary_value_rows WHERE target_id=? AND parent=0 AND slot='homonym_number'",(target['id'],)).fetchone()
            self.assertEqual(tuple(marker),('column',None))
            db.execute('UPDATE lexemes SET homonym_number=7 WHERE id=?',(target['id'],))
        code,value=self.call('/api/lexeme?id='+target['id'])
        self.assertEqual(code,200,value)
        self.assertEqual(value['body']['homonym_number'],7)

    def test_old_unlink_history_restores_parent_before_its_analysis(self):
        server.DB=Path(self.temp.name)/'old-analysis.sqlite3'
        server.init(source_mode='legacy')
        tag=self.tag()
        target=self.word(tag)
        sentence=self.seed()
        link,payload=self.link(sentence,target,[tag])
        current=self.call('/api/unit-dictionary?id='+payload['unit_id'])[1]['link']
        code,result=self.call('/api/lexeme-unlink',dict(id=link['id'],revision=current['revision']))
        self.assertEqual(code,200,result)
        with server.connect(audit=False) as db:
            history=[tuple(row) for row in db.execute('SELECT id,changes FROM undo_steps ORDER BY id')]
        server.init()
        with server.connect(audit=False) as db:
            self.assertEqual(history,[tuple(row) for row in db.execute('SELECT id,changes FROM undo_steps ORDER BY id')])
            self.assertEqual(db.execute("SELECT type FROM sqlite_master WHERE name='morphology_analyses'").fetchone()[0],'view')
        self.assertEqual(self.undo()[0],200)
        with server.connect(audit=False) as db:
            self.assertEqual(morphology.analysis(db,link['id'])['features'],[tag])
            self.assertEqual(db.execute('SELECT form_id FROM lexical_links WHERE id=?',(link['id'],)).fetchone()[0],target['body']['variants'][0]['id'])
            self.assertFalse(list(db.execute('PRAGMA foreign_key_check')))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE morphology_analyses SET features='{}' WHERE id=?",(link['id'],))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO morphology_analyses(id,form_id,features) VALUES('missing-parent',NULL,'[]')")
            self.assertEqual(morphology.analysis(db,link['id'])['features'],[tag])
        self.assertEqual(self.undo('redo')[0],200)

    def test_old_link_edit_keeps_later_analysis_columns_and_features(self):
        self.link_edit_roundtrip('legacy')

    def test_current_link_edit_keeps_unmodified_feature_rows(self):
        self.link_edit_roundtrip('drop')

    def link_edit_roundtrip(self,mode):
        server.DB=Path(self.temp.name)/('link-edit-'+mode+'.sqlite3')
        server.init(source_mode=mode)
        tag=self.tag();target=self.word(tag);sentence=self.seed()
        link,_=self.link(sentence,target,[tag])
        with server.connect(audit=False) as db:
            before=dict(db.execute('SELECT rowid,* FROM lexical_links WHERE id=?',(link['id'],)).fetchone())
            after={**before,'revision':before['revision']+1}
            db.execute('UPDATE lexical_links SET revision=? WHERE id=?',(after['revision'],link['id']))
            db.execute('INSERT INTO undo_steps(label,created,changes,applied,language_id) VALUES(?,?,?,?,?)',
                ('Legacy link metadata edit','2026-11-20T00:00:00+00:00',undo_codec.encode([
                    dict(table='lexical_links',before=before,after=after)]),1,before['language_id']))
        server.init()
        with server.connect(audit=False) as db:
            features=[tuple(r) for r in db.execute('SELECT * FROM lexical_link_features WHERE link_id=? ORDER BY position',(link['id'],))]
        for action in ('undo','redo'):
            self.assertEqual(self.undo(action)[0],200)
            with server.connect(audit=False) as db:
                self.assertEqual(morphology.analysis(db,link['id'])['features'],[tag])
                current=db.execute('SELECT rowid,form_id,analysis_present FROM lexical_links WHERE id=?',(link['id'],)).fetchone()
                self.assertEqual(tuple(current),(before['rowid'],target['body']['variants'][0]['id'],1))
                self.assertEqual(features,[tuple(r) for r in db.execute('SELECT * FROM lexical_link_features WHERE link_id=? ORDER BY position',(link['id'],))])
                self.assertFalse(list(db.execute('PRAGMA foreign_key_check')))

    def test_conflicting_old_number_rolls_back_every_association_change(self):
        server.DB=Path(self.temp.name)/'conflicting-number.sqlite3'
        server.init(source_mode='legacy')
        target=self.word(self.tag())
        with server.connect(audit=False) as db:
            source_schema.migrate(db,'drop')
            independent_annotations.migrate(db)
            word_values.migrate(db)
            db.execute("UPDATE dictionary_value_rows SET value_type='integer',value=999 WHERE target_id=? AND parent=0 AND slot='homonym_number'",(target['id'],))
            before=[tuple(row) for row in db.execute('SELECT * FROM undo_steps ORDER BY id')]
            columns=list(db.execute('PRAGMA table_info(lexical_links)'))
            with self.assertRaisesRegex(ValueError,'同形号'):
                association_rows.migrate(db)
            self.assertFalse(association_rows.enabled(db))
            self.assertEqual([tuple(row) for row in db.execute('PRAGMA table_info(lexical_links)')],[tuple(row) for row in columns])
            self.assertEqual(before,[tuple(row) for row in db.execute('SELECT * FROM undo_steps ORDER BY id')])
            self.assertEqual(db.execute("SELECT type FROM sqlite_master WHERE name='morphology_analyses'").fetchone()[0],'table')

    def test_verified_native_migration_keeps_proof_and_external_edits_invalidate_it(self):
        server.DB=Path(self.temp.name)/'checked-native.sqlite3'
        server.init(source_mode='legacy')
        target=self.word(self.tag())
        with server.connect(audit=False) as db:
            source_schema.migrate(db,'drop')
            independent_annotations.migrate(db)
            token=save_validation.begin(db)
            try:
                with save_validation.final_check(db):lexicon.validate_links(db)
                save_validation.complete(db)
            finally:save_validation.CURRENT.reset(token)
            self.assertIsNotNone(save_validation.snapshot(db))
            word_values.migrate(db)
            self.assertIsNotNone(save_validation.snapshot(db))
            association_rows.migrate(db)
            self.assertIsNotNone(save_validation.snapshot(db))
            db.execute('UPDATE lexemes SET homonym_number=7 WHERE id=?',(target['id'],))
            self.assertIsNone(save_validation.snapshot(db))


if __name__=='__main__':
    unittest.main()
