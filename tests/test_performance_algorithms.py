"""Exact semantics and bounded work for the first algorithm optimization round."""
import json
import copy
import sqlite3
import unittest
from unittest.mock import patch

from corporium import analysis_workspace
from corporium import dictionary_data
from corporium import morphology
from corporium import multipart_forms
from corporium import server
from corporium import search_keys
from corporium import sentence_search_index
import test_analysis_workspace
from corporium import word_values


class ValueIdentityTests(unittest.TestCase):
    def test_analysis_cache_clones_derived_values_and_obeys_memory_limit(self):
        from corporium import corpus
        word=dict(form='a-b',gloss='A-B')
        expected=corpus.analyze(dict(ipa='',translation='',words=[copy.deepcopy(word)]))
        cache=corpus.WordAnalysisCache(limit=30000,items=2)
        with patch.object(corpus,'_analyze',wraps=corpus._analyze) as analyze:
            first=corpus.analyze(dict(ipa='',translation='',words=[dict(word,annotation_id='one')]),cache=cache)
            first['words'][0]['segments'][0]['form']='changed'
            second=corpus.analyze(dict(ipa='',translation='',words=[dict(word,annotation_id='two')]),cache=cache)
        self.assertEqual(analyze.call_count,1)
        self.assertEqual(second['words'][0]['segments'],expected['words'][0]['segments'])
        self.assertEqual(second['words'][0]['annotation_id'],'two')
        for n in range(8):corpus.analyze(dict(ipa='',translation='',words=[dict(form='w'+str(n),gloss='G')]),cache=cache)
        self.assertLessEqual(cache.bytes,cache.limit);self.assertLessEqual(len(cache.values),2)

    def test_long_literal_trigrams_keep_short_unicode_and_punctuation_semantics(self):
        db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
        try:
            search_keys.Values.initialize(db);values=search_keys.Values(db)
            literals=['abc-middle-end','abc-another-tail','ABC-middle-END','Straße','é中漢字',
                      'a"b-c"d','a b\nc d','a\0b-tail','abc-middle-end-middle-end','']
            for value in literals:values.intern(value)
            # The scalar projection uses the same literal normalization and FTS
            # grammar, with an independent table and query builder.
            db.execute('CREATE TABLE sentence_search_values AS SELECT * FROM projection_search_values')
            db.execute("CREATE VIRTUAL TABLE sentence_search_fts USING fts5(value,folded,content='sentence_search_values',content_rowid='id',tokenize='trigram case_sensitive 1',detail=none)")
            db.execute("INSERT INTO sentence_search_fts(sentence_search_fts) VALUES('rebuild')")
            for term in literals+['a','ab','中','中漢','STRASSE','e\u0301中漢','middle-end','"b-c"','b\nc']:
                for case in (True,False):
                    needle=analysis_workspace.corpus.normalize(term,case)
                    key='value' if case else 'folded'
                    expected=[r[0] for r in db.execute('SELECT id FROM projection_search_values WHERE instr('+key+',?)>0 ORDER BY id',(needle,))]
                    for query in (values.query(term,case,'contains'),sentence_search_index.value_query(db,term,case,'contains')):
                        self.assertEqual(sorted(r[0] for r in db.execute(*query)),expected,(term,case))
            self.assertLessEqual(search_keys.trigram_query('a'*10000+'xyz').count(' AND '),15)
            self.assertIn('"xyz"',search_keys.trigram_query('a'*10000+'xyz'))
        finally:db.close()

    def test_semantic_identity_shares_content_but_not_occurrence_or_null_presence(self):
        db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
        try:
            word_values.create(db);reader=word_values.Values(db)
            a=reader.store(dict(annotation_id='a',unit_id='ua',custom=['漢',False],segments=[{'form':'a'}]))
            b=reader.store(dict(annotation_id='b',unit_id='ub',custom=['漢',False],segments=[{'form':'a'}]))
            c=reader.store(dict(annotation_id='c',unit_id='uc',custom=['漢',False],segments=[{'form':'b'}]))
            d=reader.store(dict(annotation_id='d',unit_id='ud',custom=['漢',False],segments=[{'form':'a'}],form_kind=None))
            reader.prime([a,b,c,d],references=True)
            statements=[];db.set_trace_callback(statements.append)
            refs=[word_values.Reference(p,reader,semantic=True) for p in (a,b,c,d)]
            self.assertNotEqual(refs[0],refs[1])
            self.assertEqual(refs[0].semantic,refs[1].semantic)
            self.assertNotEqual(refs[0].semantic,refs[2].semantic)
            self.assertNotEqual(refs[0].semantic,refs[3].semantic)
            self.assertFalse(any('word_value_profiles' in q for q in statements))
            db.set_trace_callback(None)
            db.commit();db.execute('BEGIN')
            temporary=reader.store(dict(custom=['temporary']))
            old=word_values.Reference(temporary,reader,semantic=True).semantic
            db.rollback()
            replacement=reader.store(dict(custom=['replacement']))
            self.assertNotEqual(old,word_values.Reference(replacement,reader,semantic=True).semantic)
        finally:db.close()

    def test_catalog_checks_language_and_missing_writing_without_per_item_queries(self):
        class NoQueries:
            def execute(self,*a):raise AssertionError('per-writing query')
        entry=dict(language_id='a',body=dict(orthographies=[dict(type_id='w')]))
        dictionary_data.validate_writings(NoQueries(),entry,{'w':'a'})
        for catalog in ({},{'w':'b'}):
            with self.assertRaises(ValueError):dictionary_data.validate_writings(NoQueries(),entry,catalog)

    def test_deep_shared_parent_chains_are_linear_and_cycles_are_rejected(self):
        class Counted(dict):
            reads=0
            def __getitem__(self,key):self.reads+=1;return super().__getitem__(key)
        parents=Counted((i,i+1) for i in range(10000))
        morphology._validate_parent_links(parents)
        self.assertLessEqual(parents.reads,10000)
        parents[9999]=5000
        with self.assertRaisesRegex(ValueError,'循环'):morphology._validate_parent_links(parents)
        with self.assertRaisesRegex(ValueError,'循环'):morphology._validate_parent_links({'self':'self'})


class MultipartPositionTests(unittest.TestCase):
    @staticmethod
    def word(forms):
        return dict(segments=[dict(key=str(i)+':host',kind='simple',form=form,gloss='G',
            fragments=[{}],boundary='-' if i else '') for i,form in enumerate(forms)])

    def test_intermediate_overflow_is_preserved_even_when_later_parts_are_missing(self):
        catalog=multipart_forms.Catalog()
        parts=[dict(text=s,left='',right='') for s in ('a','b','missing')]
        catalog.add('l','G',parts,{'id':'candidate'},{})
        word=self.word(['a']+['b']*65)
        self.assertEqual(catalog.proposals(word,'l',str),([],True))
        self.assertEqual(catalog.proposals(word,'l',str,occupied=['1:host']),([],False))

    def test_shared_part_lookup_skips_unrelated_segments_and_keeps_candidate_order(self):
        catalog=multipart_forms.Catalog()
        parts=[dict(text=s,left='',right='') for s in ('a','z')]
        for i in range(200):catalog.add('l','G',parts,{'id':str(i)},{})
        word=self.word(['a']+['unrelated']*1000+['z'])
        with patch.object(multipart_forms,'key',wraps=multipart_forms.key) as normalized:
            rows,overflow=catalog.proposals(word,'l',str)
        self.assertFalse(overflow)
        self.assertEqual([r['candidate']['id'] for r in rows],[str(i) for i in range(200)])
        self.assertTrue(all(r['members']==['0:host','1001:host'] for r in rows))
        self.assertLess(normalized.call_count,5000)


class PositionalAnalysisTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','seed','entries','execute'):
        locals()[name]=getattr(test_analysis_workspace.AnalysisTests,name)

    def hits(self,conditions):
        run=self.execute(conditions=conditions)
        with server.connect(audit=False) as db:
            encoded=db.execute('SELECT payload FROM analysis_run_documents WHERE id=?',(run['id'],)).fetchone()[0]
        return [h['word'] for h in analysis_workspace.unpack(encoded)['hits']]

    def test_range_uses_countable_ordinals_and_preserves_exclusion_and_anchor(self):
        entry=self.seed('#pass([], (([a],[A]),([,],[P]),([b],[B]),([a],[A]),([c],[C])), [])')
        from corporium import record_sources
        with server.connect(audit=False) as db:
            body=record_sources.read(db,'entries',entry['id'])
            body['words'][1].update(punctuation=True,punctuation_form=',')
            record_sources.write(db,'entries',entry['id'],body,bump=False)
        anchor=dict(field='form',value='a',mode='exact')
        for relation,expected in (('right',[0]),('left',[3]),('sentence',[0,3])):
            condition=dict(field='form',value='b',mode='exact',relation=relation,min=1,max=1)
            self.assertEqual(self.hits([anchor,condition]),expected)
            self.assertEqual(self.hits([anchor,{**condition,'exclude':True}]),[i for i in (0,3) if i not in expected])

    def test_each_secondary_position_is_matched_once_in_overlapping_windows(self):
        content='#pass([], ('+','.join('([na],[N])' for _ in range(250))+'), [])'
        self.seed(content)
        with patch.object(analysis_workspace.corpus,'clean',wraps=analysis_workspace.corpus.clean) as clean:
            self.assertEqual(self.hits([dict(field='form',value='na'),
                dict(field='form',value='absent',relation='right',min=1,max=30)]),[])
        self.assertLess(clean.call_count,2000)

