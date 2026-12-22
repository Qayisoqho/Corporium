"""Set-based owner inputs preserve complete counts, snapshots and fallbacks."""
from contextlib import ExitStack
from unittest.mock import patch
import unittest

from corporium import analysis_workspace
from corporium import corpus_statistics
from corporium import server
import source_fixtures
from corporium import statistics_direct
from corporium import statistics_facts
from corporium import statistics_native
from corporium import statistics_sql
import test_vocabulary_statistics as fixture


class DirectStatisticsTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','args','entry','undo','m','bind','run_stats','page'):
        locals()[name]=getattr(fixture.VocabularyTests,name)

    def direct(self):
        stack=ExitStack()
        for module,name in ((statistics_direct,'MIN_OWNERS'),(statistics_direct,'MIN_FORMS'),(statistics_facts,'BULK_MIN')):
            stack.enter_context(patch.object(module,name,0))
        return stack

    def reference(self,case=True):
        with server.connect(audit=False) as db,patch.object(statistics_facts,'ready',return_value=False):
            value=corpus_statistics.calculate(db,'ordos',corpus_statistics.normalize({}),case=case)
            return dict(hits=value.pop('_hits'),vocabulary=value.pop('_vocabulary'),statistics=value)

    def complete(self,run):
        with server.connect(audit=False) as db:
            payload=db.execute('SELECT payload FROM analysis_runs WHERE id=?',(run['id'],)).fetchone()[0]
            return statistics_sql.result(db,payload)

    def test_direct_normalization_casefold_grains_and_empty_owners_match_full_reader(self):
        for kind in ('corpus','independent'):
            self.source(kind,[('Apple','N'),('apple','N'),('ß','N'),('ss','N'),('e\u0301','E'),('é','E'),('.', '')])
            self.source(kind,[])
        expected={case:self.reference(case) for case in (True,False)}
        with self.direct(),patch.object(statistics_native.Frames,'__iter__',side_effect=AssertionError('ordinary word frames')):
            for case in (True,False):self.assertEqual(self.complete(self.run_stats(case=case)),expected[case])
        with server.connect(audit=False) as db:
            self.assertTrue(db.execute("SELECT 1 FROM count_sql_wordsets WHERE substr(CAST(digest AS TEXT),1,6)='owner:' LIMIT 1").fetchone())
        server.init()
        with patch.object(statistics_direct,'prepare',side_effect=AssertionError('restart rebuilt counts')):
            self.assertEqual(self.complete(self.run_stats(case=False)),expected[False])

    def test_direct_fallbacks_keep_missing_positions_legacy_punctuation_and_morphemes(self):
        ordinary=self.source('corpus',[('na','ROOT'),('e\u0301','E')])
        gapped=self.source('corpus',[('a','A'),('b','B')])
        legacy=self.source('independent',[('kept','N')])
        root=self.m('na');self.bind(ordinary,root)
        with server.connect(audit=False) as db:
            db.execute("UPDATE sentence_word_rows SET position=position+10 WHERE kind='corpus' AND owner_id=?",(gapped['id'],))
            source_fixtures.patch_values(db,'dictionary_examples',legacy['id'],(
                (('words',0,'punctuation'),'legacy truth'),(('words',0,'punctuation_form'),'kept')))
        expected=self.reference()
        with self.direct():self.assertEqual(self.complete(self.run_stats()),expected)

    def test_owner_inputs_keep_saved_results_after_edit_restart_undo_and_reclamation(self):
        owner=self.source('corpus',[('old','ROOT'),('old','ROOT')]);self.source('independent',[('other','N')])
        with self.direct():first=self.run_stats()
        old=self.complete(first)
        saved=self.api('analysis-save',dict(kind='snapshot',name='old immutable owner input',run_id=first['id']))
        with server.connect(audit=False) as db:
            payload=db.execute('SELECT payload FROM analysis_saved WHERE id=?',(saved['id'],)).fetchone()[0]
            old_saved=statistics_sql.result(db,payload)
            source_fixtures.patch_values(db,'entries',owner['id'],((('words',0,'form'),'new'),))
        expected=self.reference()
        self.assertEqual(self.complete(self.run_stats()),expected)
        server.init()
        with server.connect(audit=False) as db:
            payload=db.execute('SELECT payload FROM analysis_saved WHERE id=?',(saved['id'],)).fetchone()[0]
            self.assertEqual(statistics_sql.result(db,payload),old_saved)
        # The ordinary editor and its undo may now switch a changed owner back
        # to the small shared-input path; the older allocated input stays valid.
        current=self.api('annotations?kind=corpus&id='+owner['id'])
        current.update(before=current['cells'],slot_ids=[word['id'] for word in current['words']])
        current['body']['translation']='edited translation'
        self.api('inline-save',current)
        self.undo()
        self.assertEqual(self.complete(self.run_stats()),expected)

    def test_repeated_inputs_group_exact_positions_before_original_store(self):
        for kind in ('corpus','independent'):
            for _ in range(4):self.source(kind,[('Apple','N'),('apple','N'),('e\u0301','E'),('é','E'),('a-b','A-B'),('R8NegativeId','N')])
            self.source(kind,[])
            self.source(kind,[('.', '')])
        with server.connect(audit=False) as db:
            db.execute("INSERT INTO count_sql_word_values(id,form,fold) VALUES(-7,'R8NegativeId','r8negativeid')")
        expected={case:self.reference(case) for case in (True,False)}
        with self.direct(),patch.object(statistics_direct,'MIN_FORMS',128),\
             patch.object(statistics_native.Frames,'__iter__',side_effect=AssertionError('ordinary repeated frames')):
            for case in (True,False):self.assertEqual(self.complete(self.run_stats(case=case)),expected[case])
        with server.connect(audit=False) as db:
            pairs=list(db.execute('SELECT count(*),count(DISTINCT wordset) FROM statistics_fact_wordsets'))
            owners=db.execute('SELECT (SELECT count(*) FROM entries)+(SELECT count(*) FROM dictionary_examples)').fetchone()[0]
            self.assertEqual(tuple(pairs[0]),(owners,2))
            self.assertIsNotNone(db.execute('SELECT 1 FROM count_sql_wordset_words WHERE value=-7 LIMIT 1').fetchone())
