import sqlite3
import unittest
from unittest.mock import patch

import word_values


class WordValueTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        word_values.create(self.db)

    def tearDown(self):
        self.db.close()

    def test_native_roundtrip_preserves_types_presence_order_and_independent_arrays(self):
        segment = [{'form': 'a…b', 'fragments': [{'start': 0, 'end': 1, 'text': 'a'}]}]
        extra = dict(segments=segment, form_kind='content', annotation_id=None, punctuation=False,
                     custom={'missing_is_different': None, 'false': False, 'zero': 0,
                             'big': 2**80, 'empty': [], 'text': 'e\u0301 漢字'}, morphemes=segment)
        values = word_values.Values(self.db)
        profile = values.store(extra)
        with patch('word_values.json.loads', side_effect=AssertionError('native fields must stay typed')):
            restored = values.read(profile)
        self.assertEqual(extra, restored)
        self.assertEqual(list(extra), list(restored))
        self.assertIs(type(restored['punctuation']), bool)
        self.assertIs(type(restored['custom']['zero']), int)
        self.assertNotIn('unit_id', restored)
        restored['segments'][0]['form'] = 'changed'
        self.assertEqual(restored['morphemes'][0]['form'], 'a…b')
        self.assertEqual(values.read(profile), extra)
        roots = self.db.execute('SELECT analysis_id FROM word_value_profiles WHERE id=?', (profile,)).fetchone()
        children = dict(self.db.execute('SELECT slot,value_id FROM word_value_edges WHERE parent_id=?', roots))
        self.assertEqual(children['segments'], children['morphemes'])
        self.assertFalse(list(self.db.execute('PRAGMA foreign_key_check')))

    def test_reference_cache_keys_survive_rollback_and_profile_id_reuse(self):
        self.db.commit()
        values = word_values.Values(self.db)
        self.db.execute('SAVEPOINT editing')
        first = values.store({'form_kind': 'content', 'note': 'before rollback'})
        reference = word_values.Reference(first, values)
        self.assertEqual(values.read(reference)['note'], 'before rollback')
        self.db.execute('ROLLBACK TO editing')
        self.db.execute('RELEASE editing')
        second = values.store({'form_kind': 'string', 'note': 'after rollback'})
        self.assertEqual(first, second)
        current = word_values.Reference(second, values)
        self.assertNotEqual(reference.fingerprint, current.fingerprint)
        self.assertEqual(word_values.read(None, current)['note'], 'after rollback')
        self.assertEqual(values.read(second)['form_kind'], 'string')

    def test_shared_values_are_immutable_and_repeated_profiles_skip_children(self):
        values=word_values.Values(self.db)
        extra={'segments':[dict(form=str(i),gloss='释义') for i in range(100)]}
        profile=values.store(extra)
        with patch.object(values,'_node',side_effect=AssertionError('repeated profile was expanded')):
            self.assertEqual(values.store(extra),profile)
        root=self.db.execute('SELECT analysis_id FROM word_value_profiles WHERE id=?',(profile,)).fetchone()[0]
        with self.assertRaisesRegex(sqlite3.IntegrityError,'immutable'):
            self.db.execute("UPDATE word_value_nodes SET value='changed' WHERE id=?",(root,))
        with self.assertRaisesRegex(sqlite3.IntegrityError,'immutable'):
            self.db.execute('DELETE FROM word_value_edges WHERE parent_id=?',(root,))
        self.assertEqual(values.read(profile),extra)

    def test_migration_failure_restores_old_columns_and_values(self):
        self.db.close()
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
          CREATE TABLE record_source_schema(id INTEGER PRIMARY KEY,mode TEXT);
          INSERT INTO record_source_schema VALUES(1,'drop');
          CREATE TABLE sentence_word_rows(kind TEXT,owner_id TEXT,position INTEGER,
            form TEXT,gloss TEXT,extra TEXT,PRIMARY KEY(kind,owner_id,position)) WITHOUT ROWID;
          INSERT INTO sentence_word_rows VALUES('corpus','owner',0,'a','A','{"note":"kept"}');
          INSERT INTO sentence_word_rows VALUES('corpus','owner',1,'b','B','broken-json');
        ''')
        before = [tuple(row) for row in self.db.execute('SELECT * FROM sentence_word_rows')]
        with self.assertRaises(ValueError):
            word_values.migrate(self.db)
        self.assertFalse(word_values.enabled(self.db))
        self.assertEqual([tuple(row) for row in self.db.execute('SELECT * FROM sentence_word_rows')], before)
        self.assertEqual(self.db.execute("SELECT type FROM pragma_table_info('sentence_word_rows') WHERE name='extra'").fetchone()[0], 'TEXT')

    def test_audit_inputs_keep_presence_and_do_not_pollute_shared_source(self):
        values=word_values.Values(self.db)
        source=dict(morph_groups=[],infix_confirmation={'x':False},gloss_frozen=[dict(key='@word',text='kept')],segments=[{'form':'derived'}],custom='unused')
        first=values.store(dict(source,annotation_id='first',punctuation=True,punctuation_form='，'))
        second=values.store(dict(source,annotation_id=None,form_kind=None))
        values.prime([first,second])
        a=values.audit_current(first);a['infix_confirmation']['x']=True
        b=values.audit_current(second)
        self.assertEqual(b,dict(morph_groups=[],infix_confirmation={'x':False},gloss_frozen=[dict(key='@word',text='kept')],annotation_id=None,form_kind=None))
        self.assertNotIn('segments',a);self.assertNotIn('custom',a)
        self.assertEqual(values.audit_current(first)['infix_confirmation'],{'x':False})
        legacy=values.store(dict(punctuation=1,punctuation_form='，',annotation_id=23))
        values.prime([legacy])
        self.assertEqual(values.audit_current(legacy),dict(punctuation=1,punctuation_form='，',annotation_id=23))

    def test_matching_reuses_only_its_inputs_across_different_occurrence_metadata(self):
        import auto_match_sources,corpus,dictionary_search
        self.assertTrue(set(auto_match_sources.WORD_INPUTS).isdisjoint(dictionary_search.HIDDEN_KEYS))
        values=word_values.Values(self.db)
        first=values.store(dict(annotation_id='first',morph_groups=[],note='one',segments=[{'form':'old'}]))
        second=values.store(dict(annotation_id='second',morph_groups=[],note='two',segments=[{'form':'other'}]))
        inputs=[self.db.execute('SELECT '+auto_match_sources.word_inputs('id',self.db)+' FROM word_value_profiles WHERE id=?',(profile,)).fetchone()[0] for profile in (first,second)]
        cache=auto_match_sources.word_cache(self.db)
        with patch.object(corpus,'analyze',wraps=corpus.analyze) as analyze:
            a=cache('a-b','A-B',inputs[0])
            b=cache('a-b','A-B',inputs[1])
            self.assertEqual(a,b)
            self.assertEqual(analyze.call_count,1)


if __name__ == '__main__':
    unittest.main()
