"""Annotation writes preserve raw research values and bounded identity updates."""
import copy
import unittest
from unittest.mock import patch

from corporium import lexicon
from corporium import completion_write
from corporium import reduplication
from corporium import independent_links
from corporium import sentence_rows
from corporium import server
import test_sentence_dictionary as base


class CompletionWriteTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','args','entry','complete','undo'):
        locals()[name] = getattr(base.SentenceDictionaryTests, name)

    def raw(self, src):
        with server.connect(audit=False) as db:
            return sentence_rows.one(db, src['kind'], src['id'])

    def test_projection_removes_only_pruned_relation_warning(self):
        source=dict(words=[dict(form='a',gloss='',redup_id='old')],reduplications=[dict(id='lost')],
                    warnings=['research note',reduplication.REVIEW_WARNING])
        analyzed=dict(words=[dict(form='a',gloss='A')],reduplications=[],warnings=['derived warning'])
        result=completion_write.project(source,analyzed,{0},kind='corpus')
        self.assertEqual(result['warnings'],['research note'])
        self.assertNotIn('redup_id',result['words'][0])
        self.assertEqual(source['words'][0]['redup_id'],'old')

    def test_only_selected_source_fields_change_and_undo_redo_preserve_extensions(self):
        self.entry('a','A')
        for kind in ('corpus','independent'):
            with self.subTest(kind=kind):
                src=self.source(kind,[('a',''),('untouched','KEEP')])
                with server.connect(audit=False) as db:
                    body=sentence_rows.one(db,kind,src['id'])
                    body['research_extension']={'unknown':['preserve',3]}
                    body['words'][0]['research_note']={'marks':['x']}
                    body['words'][1]['research_note']='untouched'
                    sentence_rows.write(db,kind,src['id'],body)
                before=self.raw(src);ids=[w['id'] for w in self.detail(src)['words']]
                self.complete(src);after=self.raw(src)
                expected=copy.deepcopy(before);expected['words'][0]['gloss']='A'
                if kind=='corpus':expected['edited']=True
                self.assertEqual(after,expected)
                self.assertEqual(ids,[w['id'] for w in self.detail(src)['words']])
                self.undo();self.assertEqual(self.raw(src),before)
                self.undo(True);self.assertEqual(self.raw(src),after)

    def test_ordinary_corpus_completion_synchronizes_each_sentence_once(self):
        self.entry('a','A');src=self.source('corpus',[('a',''),('untouched','KEEP')])
        with patch.object(lexicon,'sync_entry',wraps=lexicon.sync_entry) as sync:
            self.complete(src)
        self.assertEqual(sync.call_count,1)

    def test_independent_overlays_keep_extensions_context_and_exact_undo(self):
        self.entry('a','A');self.entry('b','B')
        src=self.source('independent',[('ab',''),('untouched','KEEP')])
        with server.connect(audit=False) as db:
            raw=sentence_rows.one(db,'independent',src['id'])
            for i,form in enumerate(('a-b','kept-overlay')):
                value=dict(raw['words'][i],form=form,research_note={'overlay':i})
                independent_links.freeze_word(db,src['id'],i,raw['words'][i],value)
        before=self.raw(src);effective=copy.deepcopy(self.detail(src)['body']['words'])
        self.complete(src);after=self.detail(src)['body']['words']
        self.assertEqual(after[0]['gloss'],'A-B')
        self.assertEqual(after[0]['research_note'],effective[0]['research_note'])
        self.assertEqual(after[1]['research_note'],effective[1]['research_note'])
        self.assertEqual(after[1]['form'],'kept-overlay')
        self.assertEqual(after[1]['gloss'],effective[1]['gloss'])
        self.assertEqual(after[1]['annotation_id'],effective[1]['annotation_id'])
        # Existing inheritance reconciliation may fold an overlay into source;
        # its research values and stable identity must survive that fallback.
        self.undo();self.assertEqual(self.raw(src),before)
        self.assertEqual(self.detail(src)['body']['words'],effective)

    def test_completing_another_component_keeps_live_inheritance(self):
        a=self.entry('a','A')
        for kind in ('corpus','independent'):
            with self.subTest(kind=kind):
                form='b'+kind
                src=self.source(kind,[('a-'+form,'')]);self.complete(src)
                x=self.api('lexeme?id='+a['id'])
                x['body']['usages'][0]['senses'][0]['short_gloss']='NEXT';self.api('lexeme-save',x)
                self.entry(form,'B');self.complete(src)
                self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'NEXT-B')
                x=self.api('lexeme?id='+a['id'])
                x['body']['usages'][0]['senses'][0]['short_gloss']='LAST';self.api('lexeme-save',x)
                self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'LAST-B')


if __name__=='__main__':unittest.main()
