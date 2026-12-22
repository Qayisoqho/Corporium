"""Language pruning and BINARY peer groups retain NULL and case boundaries."""
import sqlite3
import unittest
from corporium import auto_target_scope


class TargetScopeTests(unittest.TestCase):
    def test_small_dirty_peers_use_exact_keys_and_do_not_count_null_id_as_a_peer(self):
        with sqlite3.connect(':memory:') as db:
            db.executescript('''CREATE TABLE morphemes(id TEXT PRIMARY KEY,language_id TEXT,form TEXT,number INTEGER);
              CREATE UNIQUE INDEX morphemes_language_form ON morphemes(language_id,form,number);
              CREATE INDEX listing ON morphemes(language_id,form COLLATE NOCASE,number,id);
              CREATE TABLE auto_match_dirty(kind TEXT,id TEXT,PRIMARY KEY(kind,id));''')
            db.executemany('INSERT INTO morphemes VALUES(?,?,?,?)',[
                ('a','l','A',1),(None,'l','A',2),('lower','l','a',1),('other','x','A',1),
                ('null-language',None,'A',1),('null-form','l',None,1)])
            db.executemany("INSERT INTO auto_match_dirty VALUES('morpheme',?)",[(key,) for key in ('a','null-language','null-form')])
            auto_target_scope.morpheme_peers(db,{'l'})
            self.assertEqual(list(db.execute('SELECT * FROM temp.auto_morpheme_peers')),[])
            db.execute("INSERT INTO morphemes VALUES('b','l','A',3)")
            auto_target_scope.morpheme_peers(db,{'l'})
            self.assertEqual(list(db.execute('SELECT * FROM temp.auto_morpheme_peers')),[('l','A')])
            plan=' '.join(r[3] for r in db.execute('EXPLAIN QUERY PLAN '+auto_target_scope.SMALL_PEERS_SQL))
            self.assertIn('morphemes_language_form',plan);self.assertIn('form=?',plan)
            # Unrelated pending identities are retained for their later scope.
            db.execute("INSERT INTO auto_match_dirty VALUES('morpheme','other')")
            before=list(db.execute('SELECT * FROM auto_match_dirty ORDER BY id'))
            auto_target_scope.morpheme_peers(db,{'l'})
            self.assertEqual(list(db.execute('SELECT * FROM auto_match_dirty ORDER BY id')),before)

    def test_effective_sentence_and_code_languages_cover_both_source_kinds(self):
        with sqlite3.connect(':memory:') as db:
            db.executescript('''CREATE TABLE texts(id TEXT,language_id TEXT);CREATE TABLE entries(id TEXT,text_id TEXT);
              CREATE TABLE dictionary_examples(id TEXT,language_id TEXT);
              CREATE TABLE sentence_text_rows(kind TEXT,owner_id TEXT,language_id TEXT);
              CREATE TABLE code_spans(owner_kind TEXT,record_id TEXT,language_id TEXT,code_id TEXT);
              CREATE TABLE timeline_codes(id TEXT,metadata TEXT);
              INSERT INTO texts VALUES('t','base'),('other','unused');INSERT INTO entries VALUES('a','t'),('b','other');
              INSERT INTO dictionary_examples VALUES('i','base');
              INSERT INTO sentence_text_rows VALUES('corpus','a','override'),('corpus','b','unused'),('independent','i','independent-override');
              INSERT INTO timeline_codes VALUES('c','{"workspace_language_id":"code-language"}');
              INSERT INTO code_spans VALUES('corpus','a','base','c');''')
            self.assertEqual(auto_target_scope.languages(db,'base',''),{'base','override','independent-override','code-language'})
            self.assertEqual(auto_target_scope.languages(db,'base','t'),{'base','override','code-language'})
            self.assertEqual(auto_target_scope.languages(db,'base','@independent'),{'base','independent-override'})

    def test_large_dirty_and_small_dirty_groups_agree(self):
        with sqlite3.connect(':memory:') as db:
            db.executescript('''CREATE TABLE morphemes(id TEXT PRIMARY KEY,language_id TEXT,form TEXT,number INTEGER);
              CREATE UNIQUE INDEX morphemes_language_form ON morphemes(language_id,form,number);
              CREATE TABLE auto_match_dirty(kind TEXT,id TEXT,PRIMARY KEY(kind,id));''')
            db.executemany('INSERT INTO morphemes VALUES(?,?,?,?)',[(str(i),'l','f'+str(i//2),i) for i in range(120)])
            db.execute("INSERT INTO auto_match_dirty SELECT 'morpheme',id FROM morphemes")
            auto_target_scope.morpheme_peers(db,{'l'});full=set(db.execute('SELECT * FROM temp.auto_morpheme_peers'))
            db.execute('DELETE FROM auto_match_dirty');db.execute("INSERT INTO auto_match_dirty VALUES('morpheme','0')")
            auto_target_scope.morpheme_peers(db,{'l'})
            self.assertEqual(set(db.execute('SELECT * FROM temp.auto_morpheme_peers')),{('l','f0')});self.assertIn(('l','f0'),full)


from corporium import lexicon, server
import source_fixtures
import test_sentence_dictionary as fixture

class ScopedTargetAPITests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','entry','undo'):
        locals()[name]=getattr(fixture.SentenceDictionaryTests,name)

    def test_sentence_language_overrides_prepare_their_targets_but_keep_unrelated_dirty_rows(self):
        foreign=self.api('save-language',dict(name='Foreign scope'))['id']
        unused=self.api('save-language',dict(name='Unused scope'))['id']
        target=self.api('lexeme-save',dict(_language=foreign,headword='foreign',body=dict(usages=[dict(senses=[dict(short_gloss='ROOT')])])) )
        owners=[self.source(kind,[('foreign','ROOT')]) for kind in ('corpus','independent')]
        with server.connect(audit=False) as db:
            for owner in owners:
                source_fixtures.patch_values(db,'entries' if owner['kind']=='corpus' else 'dictionary_examples',owner['id'],((('language_id',),foreign),))
            expected=lexicon.auto_link_plan(db,'ordos',_persistent=False)
        actual=self.api('lexeme-auto-preview?language=ordos')
        self.assertEqual(actual,expected);self.assertEqual(len(actual['matches']),2)
        later=self.api('lexeme-save',dict(_language=unused,headword='unused',body=dict(usages=[dict(senses=[dict(short_gloss='OTHER')])])) )
        self.assertEqual(self.api('lexeme-auto-preview?language=ordos'),expected)
        with server.connect(audit=False) as db:
            self.assertFalse(db.execute('SELECT 1 FROM auto_match_scopes WHERE lid=?',(unused,)).fetchone())
            self.assertFalse(db.execute('SELECT 1 FROM auto_match_targets WHERE lid=?',(unused,)).fetchone())
            self.assertTrue(db.execute("SELECT 1 FROM auto_match_dirty WHERE kind='lexeme' AND id=?",(later['id'],)).fetchone())
