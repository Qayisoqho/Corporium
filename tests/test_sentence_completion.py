"""Whole-scope suggestions, manual drafts and atomic save/undo on fake data."""
import unittest
from unittest.mock import patch
from corporium import server
from corporium import sentence_completion
from corporium import sentence_dictionary
from corporium import long_tasks
import test_sentence_dictionary as base


class SentenceCompletionTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','args','entry','undo'):
        locals()[name]=getattr(base.SentenceDictionaryTests,name)

    def preview(self,scope,**values):return self.api('sentence-completion-preview',dict(scope=scope,**values))
    def apply(self,p,**values):return self.api('sentence-completion-apply',dict(scope=p['scope'],scope_token=p['scope_token'],**values))
    def scope(self,src):return dict(kind='sentence',owner_kind=src['kind'],id=src['id'])
    def text(self,n,form='a'):
        return self.api('import',dict(title='Synthetic batch',content='\n'.join(f'#pass([sentence{i}], (([{form}],[]),), [translation])' for i in range(n))))['id']

    def test_all_pages_match_once_and_save_as_one_undo_step(self):
        self.entry('a','A');tid=self.text(15);p=self.preview(dict(kind='text',id=tid),page_size=2)
        self.assertEqual(p['total'],15);self.assertEqual(len(p['items']),2)
        normal=self.api('sentence-gloss-preview',self.args(dict(kind='corpus',id=p['items'][0]['id'])))
        self.assertEqual(p['items'][0]['plan']['token'],normal['token'])
        with patch.object(sentence_dictionary,'completion_catalog',wraps=sentence_dictionary.completion_catalog) as catalog:
            scan=self.api('sentence-completion-scan',dict(scope=p['scope'],scope_token=p['scope_token']))
            self.assertEqual(catalog.call_count,1)
        self.assertEqual(scan['matches'],15);self.assertFalse(scan['review'])
        generation=self.api('undo-state')['generation']
        result=self.apply(p,automatic=True)
        self.assertEqual(result['sentences'],15);self.assertEqual(self.api('undo-state')['generation'],generation+1)
        self.assertTrue(all(e['words'][0]['gloss']=='A' for e in self.api('entries?text='+tid)['items']))
        self.undo();self.assertTrue(all(not e['words'][0]['gloss'] for e in self.api('entries?text='+tid)['items']))
        self.undo(True);self.assertTrue(all(e['words'][0]['gloss']=='A' for e in self.api('entries?text='+tid)['items']))

    def test_library_scope_is_distinct_from_corpus_and_manual_keep_wins(self):
        self.entry('a','A');sources=[self.source('independent',[('a','')]) for _ in range(3)]
        corpus=self.source('corpus',[('a','')]);p=self.preview(dict(kind='library'),page_size=1)
        kept=p['items'][0];override=dict(kind=kept['kind'],id=kept['id'],token=kept['plan']['token'],choices=[])
        result=self.apply(p,automatic=True,overrides=[override]);self.assertEqual(result['sentences'],2)
        self.assertEqual(self.detail(corpus)['body']['words'][0]['gloss'],'')
        self.assertEqual(self.detail(dict(kind=kept['kind'],id=kept['id']))['body']['words'][0]['gloss'],'')
        self.assertEqual(sum(self.detail(s)['body']['words'][0]['gloss']=='A' for s in sources),2)

    def test_ambiguous_and_missing_positions_are_highlighted_and_preserved(self):
        self.entry('a','A');x=self.entry('b','B');x['body']['usages'][0]['senses'].append(dict(short_gloss='OTHER'));self.api('lexeme-save',x)
        src=self.source('corpus',[('a',''),('b',''),('missing',''),('a-b','manual')]);p=self.preview(self.scope(src))
        issues=p['items'][0]['issues'];self.assertEqual(issues[1],'ambiguous');self.assertEqual(issues[2],'unmatched');self.assertEqual(issues[3],'alignment')
        result=self.apply(p,automatic=True);self.assertEqual(result['count'],1)
        self.assertEqual([w['gloss'] for w in self.detail(src)['body']['words']],['A','','','manual'])

    def test_manual_retention_uses_the_same_reviewed_sentence_preview(self):
        self.entry('a','A');self.entry('b','B');src=self.source('independent',[('a-b','manual')]);p=self.preview(self.scope(src));item=p['items'][0]
        row=item['plan']['rows'][1]
        override=dict(kind=src['kind'],id=src['id'],token=item['plan']['token'],choices=[dict(word=0,key=row['key'],candidate_id=row['candidates'][0]['id'])],retained=[dict(word=0,part=0,key='0:host')])
        result=self.apply(p,automatic=False,overrides=[override]);self.assertEqual(result['count'],1)
        self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'manual-B')

    def test_segmentation_is_a_preview_draft_until_atomic_application(self):
        self.entry('a','A');self.entry('b','B')
        for kind in ('corpus','independent'):
            src=self.source(kind,[('ab','')]);before=self.detail(src);p=self.preview(self.scope(src))
            edits=[dict(word=0,form='a-b')];draft=self.api('sentence-gloss-preview',dict(**self.args(src),word_edits=edits))
            self.assertEqual(self.detail(src),before)
            choices=[dict(word=r['word'],key=r['key'],candidate_id=r['candidates'][0]['id']) for r in draft['rows'] if r['automatic']]
            self.apply(p,automatic=False,overrides=[dict(**src,token=draft['token'],word_edits=edits,choices=choices)])
            after=self.detail(src);self.assertEqual(after['body']['words'][0]['form'],'a-b');self.assertEqual(after['body']['words'][0]['gloss'],'A-B')
            self.assertEqual(after['words'][0]['id'],before['words'][0]['id'])
            self.undo();self.assertEqual(self.detail(src)['body']['words'][0]['form'],'ab')

    def test_scope_and_dictionary_changes_reject_the_entire_pending_batch(self):
        x=self.entry('a','A');tid=self.text(2);p=self.preview(dict(kind='text',id=tid))
        x['body']['notes']='changed';self.api('lexeme-save',x)
        status,_=self.call('/api/sentence-completion-apply',dict(scope=p['scope'],scope_token=p['scope_token'],automatic=True));self.assertEqual(status,400)
        self.assertTrue(all(not e['words'][0]['gloss'] for e in self.api('entries?text='+tid)['items']))
        status,_=self.call('/api/sentence-completion-preview',dict(scope=dict(kind='library'),_language='all'));self.assertEqual(status,400)

    def test_unchanged_segmentation_preserves_morpheme_and_link_identities(self):
        self.entry('a','A');self.entry('b','B');src=self.source('corpus',[('a-b','')])
        p=self.preview(self.scope(src));self.apply(p,automatic=True)
        def identities():
            with server.connect(audit=False) as db:
                return ([tuple(r) for r in db.execute('SELECT id,parent_id FROM corpus_units WHERE entry_id=? AND active=1 ORDER BY id',(src['id'],))],
                    [tuple(r) for r in db.execute('SELECT unit_id,lexeme_id,usage_id,sense_id FROM lexical_links ORDER BY unit_id')])
        before=identities();p=self.preview(self.scope(src));edits=[dict(word=0,form='a-b')]
        draft=self.api('sentence-gloss-preview',dict(**self.args(src),word_edits=edits))
        self.apply(p,automatic=False,overrides=[dict(**src,token=draft['token'],word_edits=edits,choices=[])])
        self.assertEqual(identities(),before)

    def test_segmentation_editor_rejects_phoneme_changes_without_writing(self):
        src=self.source('independent',[('a-b','old')]);before=self.detail(src)
        status,_=self.call('/api/sentence-gloss-preview',dict(**self.args(src),word_edits=[dict(word=0,form='x-b')]))
        self.assertEqual(status,400);self.assertEqual(self.detail(src),before)

    def test_cancellation_after_one_sentence_rolls_back_the_entire_scope(self):
        self.entry('a','A');tid=self.text(2);p=self.preview(dict(kind='text',id=tid));generation=self.api('undo-state')['generation']
        def cancel(progress=None,message=None):
            if message=='正在应用例句标注…' and progress>0:raise long_tasks.Cancelled('synthetic cancellation')
        with patch.object(long_tasks,'checkpoint',side_effect=cancel):
            with self.assertRaises(long_tasks.Cancelled):self.apply(p,automatic=True)
        self.assertEqual(self.api('undo-state')['generation'],generation)
        self.assertTrue(all(not e['words'][0]['gloss'] for e in self.api('entries?text='+tid)['items']))

    def test_cancel_or_late_failure_rolls_back_prior_sentence_updates(self):
        self.entry('a','A');tid=self.text(2);p=self.preview(dict(kind='text',id=tid));generation=self.api('undo-state')['generation']
        apply=sentence_dictionary.completion_apply;calls=[]
        def fail(db,b,lid,**kw):
            calls.append(b['id'])
            if len(calls)==2:raise RuntimeError('injected failure')
            return apply(db,b,lid,**kw)
        with patch.object(sentence_dictionary,'completion_apply',side_effect=fail):
            with self.assertRaisesRegex(RuntimeError,'injected failure'):
                self.call('/api/sentence-completion-apply',dict(scope=p['scope'],scope_token=p['scope_token'],automatic=True))
        self.assertEqual(self.api('undo-state')['generation'],generation)
        self.assertTrue(all(not e['words'][0]['gloss'] for e in self.api('entries?text='+tid)['items']))


if __name__=='__main__':unittest.main()
