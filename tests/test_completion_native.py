"""Native annotation caches must preserve meaning and transaction boundaries."""
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from corporium import server
from corporium import completion_native as native
from corporium import completion_history
from corporium import sentence_dictionary as completion
from corporium import sentence_completion
from corporium import word_analysis_memory
from corporium import segmentation
from corporium import long_tasks
import test_sentence_dictionary as base


class NativeCompletionTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','args','entry','complete','undo'):
        locals()[name]=getattr(base.SentenceDictionaryTests,name)

    def task(self,name,body):
        job=long_tasks.submit(server.DB,'operation',dict(operation=name,language='ordos',body=body))
        long_tasks.JOBS[job]['future'].result(timeout=30)
        return long_tasks.view(server.DB,job)

    def test_background_preview_can_cancel_without_data_or_undo_changes(self):
        self.entry('a','A');src=self.source('corpus',[('a','')]);before=self.detail(src)
        generation=self.api('undo-state')['generation']
        with patch.object(completion_history.History,'collect',side_effect=long_tasks.Cancelled('test')):
            result=self.task('sentence-gloss-preview',self.args(src))
        self.assertEqual(result['state'],'cancelled')
        self.assertEqual(self.detail(src),before)
        self.assertEqual(self.api('undo-state')['generation'],generation)
        result=self.task('sentence-completion-preview',dict(scope=dict(kind='sentence',owner_kind=src['kind'],id=src['id'])))
        self.assertEqual(result['state'],'done',result)
        self.assertTrue(result['result']['items'][0]['plan']['rows'][0]['automatic'])

    def test_legacy_source_fallback_keeps_preview_apply_and_undo(self):
        saved=server.DB
        try:
            with tempfile.TemporaryDirectory() as folder:
                server.DB=Path(folder)/'legacy.sqlite3';server.init(source_mode='legacy')
                self.entry('a','A');src=self.source('corpus',[('a','')])
                self.complete(src);self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'A')
                self.undo();self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'')
        finally:server.DB=saved

    def test_native_catalog_matches_legacy_forms_and_never_reads_full_documents(self):
        x=self.entry('a','A',variants=[dict(form='a-a')])
        x['body']['usages'][0]['senses'].append(dict(short_gloss='OTHER'));self.api('lexeme-save',x)
        self.entry('-b','B')
        self.api('morpheme-save',dict(form='=c',body=dict(gloss='C')))
        with server.connect(audit=False) as db:
            lid=db.execute('SELECT language_id FROM lexemes LIMIT 1').fetchone()[0]
            old=completion.completion_catalog(db,lid)
            sql=[];db.set_trace_callback(sql.append)
            @native.operation
            def compare(db):
                tags,targets,exact,relaxed=completion.completion_catalog(db,lid)
                for form,expected in old[2].items():self.assertEqual(exact.get(form),expected)
                for form,expected in old[3].items():self.assertEqual(relaxed.get(form),expected)
                self.assertEqual(exact.get('unregistered'),[])
            compare(db)
            db.set_trace_callback(None)
        self.assertFalse(any('SELECT * FROM dictionary_targets' in q for q in sql))

    def test_scan_plan_is_reused_by_apply_and_undo_redo_still_work(self):
        self.entry('a','A')
        tid=self.api('import',dict(title='cache',content='\n'.join('#pass([x], (([a],[]),), [x])' for _ in range(3))))['id']
        p=self.api('sentence-completion-preview',dict(scope=dict(kind='text',id=tid)))
        args=dict(scope=p['scope'],scope_token=p['scope_token'])
        self.api('sentence-completion-scan',args)
        with patch.object(native.Catalog,'lookup',side_effect=AssertionError('recomputed candidates')):
            result=self.api('sentence-completion-apply',dict(**args,automatic=True))
        self.assertEqual(result['count'],3)
        self.undo();self.assertTrue(all(not r['words'][0]['gloss'] for r in self.api('entries?text='+tid)['items']))
        self.undo(True);self.assertTrue(all(r['words'][0]['gloss']=='A' for r in self.api('entries?text='+tid)['items']))

    def test_negative_form_cache_invalidates_and_uncommitted_catalog_is_not_published(self):
        x=self.entry('old','A')
        dst=self.source('corpus',[('new','')]);args=self.args(dst)
        self.assertFalse(self.api('sentence-gloss-preview',args)['rows'][0]['candidates'])
        x['headword']='new';x=self.api('lexeme-save',x)
        self.assertTrue(self.api('sentence-gloss-preview',args)['rows'][0]['candidates'])
        @native.operation
        def lookup(db,form):return tuple(completion.completion_catalog(db,x['language_id']))[2].get(form)
        with server.connect(audit=False) as db:
            db.execute('UPDATE lexemes SET headword=?,revision=revision+1 WHERE id=?',('rolled-back',x['id']))
            self.assertTrue(lookup(db,'rolled-back'))
            db.rollback()
            db.execute('UPDATE lexemes SET headword=?,revision=revision+1 WHERE id=?',('committed',x['id']))
            self.assertFalse(lookup(db,'rolled-back'))
            self.assertTrue(lookup(db,'committed'))
        with server.connect(audit=False) as db:
            self.assertFalse(lookup(db,'rolled-back'));self.assertTrue(lookup(db,'committed'))

    def test_native_history_matches_legacy_and_excludes_every_word_of_destination(self):
        self.entry('a','A');self.entry('b','B')
        first=self.source('corpus',[('a-b',''),('a-b','')]);self.complete(first)
        second=self.source('independent',[('a-b','')]);self.complete(second)
        dst=self.source('corpus',[('ab','')])
        with server.connect(audit=False) as db:
            d=segmentation.get(db,dst['kind'],dst['id'])
            @native.operation
            def query(db):return word_analysis_memory.candidates(db,d)
            actual=query(db)
            expected=word_analysis_memory.candidates(db,d)
            def normalize(value):
                return {key:[{k:v for k,v in c.items() if k!='sources'} for c in rows] for key,rows in value.items()}
            self.assertEqual(normalize(actual),normalize(expected))
            @native.operation
            def exclude(db):
                source=segmentation.get(db,first['kind'],first['id'])
                return completion_history.groups(db,source,{'ab':{'ab'}},word_analysis_memory.MARKERS)
            groups=exclude(db)
            self.assertEqual(sum(v['count'] for v in groups.values()),1)

    def test_validated_history_is_shared_between_destinations_and_invalidated_by_source_edits(self):
        from corporium import word_transfer
        self.entry('a','A');self.entry('b','B')
        src=self.source('corpus',[('a-b','')]);self.complete(src)
        left=self.source('corpus',[('ab','')]);right=self.source('independent',[('ab','')])
        with patch.object(word_transfer,'word_links',wraps=word_transfer.word_links) as links:
            first=self.api('sentence-gloss-preview',self.args(left));before=links.call_count
            second=self.api('sentence-gloss-preview',self.args(right))
            # One call checks the destination itself; no representative reread.
            self.assertEqual(links.call_count-before,1)
        self.assertEqual(first['analyses'][0]['candidates'][0]['id'],second['analyses'][0]['candidates'][0]['id'])
        self.assertEqual(first['analyses'][0]['candidates'][0]['count'],1)
        x=self.api('lexeme?id='+first['analyses'][0]['candidates'][0]['links'][0]['lexeme_id'])
        x['body']['usages'][0]['senses'][0]['short_gloss']='UPDATED';self.api('lexeme-save',x)
        third=self.api('sentence-gloss-preview',self.args(right))
        self.assertIn('UPDATED',third['analyses'][0]['candidates'][0]['gloss'])


if __name__=='__main__':unittest.main()
