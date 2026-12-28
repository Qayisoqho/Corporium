"""Exercise sparse annotations through the public APIs on an isolated project."""
import unittest
from corporium import corpus, server
import test_sentence_dictionary as base
import test_inline_slots
import test_mpw
import test_analysis_workspace
import test_auto_boundary_candidates


class BoundaryWorkflowTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','entry','undo'):
        locals()[name]=getattr(base.SentenceDictionaryTests,name)
    draft=test_inline_slots.SlotTests.draft
    execute=test_analysis_workspace.AnalysisTests.execute
    count=test_mpw.MPWTests.count
    for name in ('scope','plan','rows','apply'):
        locals()[name]=getattr(test_auto_boundary_candidates.AutoBoundaryTests,name)

    def test_sparse_slots_completion_links_search_statistics_and_history(self):
        self.entry('b','Beta')
        self.entry('c','Gamma')
        sources=[]
        for kind in ('corpus','independent'):
            src=self.source(kind,[('a-b-c','Alpha-Beta-Gamma')])
            sources.append(src)
            d=self.draft(kind,src)
            d['body']['words'][0]['gloss']='Alpha--Gamma'
            self.api('inline-save',d)
            self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'Alpha--Gamma')
            if kind=='corpus':
                raw=self.api('export?id='+self.scope(src))
                entries,errors=corpus.parse(raw)
                self.assertFalse(errors)
                self.assertEqual(entries[0]['words'][0]['gloss'],'Alpha--Gamma')
            initial=self.plan(src)
            self.assertIn('c',[r['form'] for r in self.rows(initial,src,'matches')])
            self.assertNotIn('b',[r['form'] for r in self.rows(initial,src,'matches')])
        def hits(v,source='all'):return self.execute('morpheme',v,scope=dict(source=source))['summary']['hits']
        self.assertEqual(hits('b','corpus'),1)
        self.assertEqual(hits('b','independent'),1)
        self.assertEqual(hits('b'),2)
        self.assertEqual(hits('c'),2)
        self.assertEqual(self.count()[1]['mpw']['morphemes'],6)
        def linked(src):
            if src['kind']=='independent':
                return sorted(t['segmentation_ref']['unit_form'] for t in self.detail(src)['body']['targets'])
            with server.connect(audit=False) as db:
                return [r[0] for r in db.execute('SELECT u.form FROM lexical_links l JOIN corpus_units u ON l.unit_id=u.id WHERE u.entry_id=? AND u.active=1 ORDER BY u.position',(src['id'],))]
        for src in sources:
            scope=dict(kind='sentence',owner_kind=src['kind'],id=src['id'])
            p=self.api('sentence-completion-preview',dict(scope=scope))
            self.api('sentence-completion-apply',dict(scope=scope,scope_token=p['scope_token'],automatic=True))
            self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'Alpha-Beta-Gamma')
            plan=self.plan(src)
            # Completion already binds b. A second preview must only offer c.
            self.assertEqual(linked(src),['b'])
            self.assertEqual([r['form'] for r in self.rows(plan,src,'matches')],['c'])
            self.apply(plan)
            self.assertEqual(linked(src),['b','c'])
            self.assertEqual(self.rows(self.plan(src),src,'matches'),[])
            self.undo()
            self.assertEqual(linked(src),['b'])
            self.assertEqual(len(self.rows(self.plan(src),src,'matches')),1)
            self.undo()
            self.assertEqual(linked(src),[])
            self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'Alpha--Gamma')
            self.undo(True)
            self.assertEqual(linked(src),['b'])
            self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'Alpha-Beta-Gamma')
        self.assertEqual(hits('b'),2)
        self.assertEqual(self.count()[1]['mpw']['morphemes'],6)

    def test_full_editor_and_repeated_segment_keep_the_correct_occurrence(self):
        for kind in ('corpus','independent'):
            src=self.source(kind,[('x-y-x','X-Y-X')])
            target=self.entry('x'+kind,'X')
            d=self.detail(src)
            self.api('segmentation-link',dict(**src,revision=d['revision'],word=0,key='2:host',
                     lexeme_id=target['id'],lexeme_revision=target['revision']))
            d=self.draft(kind,src)
            d['body']['words'][0]['gloss']='-Y-X'
            self.api('inline-save',d)
            d=self.draft(kind,src)
            d['body']['words'][0].update(form='xy-x',gloss='XY-X')
            if kind=='corpus':
                self.api('save',dict(id=src['id'],revision=d['revision'],**{k:d['body'].get(k,'') for k in ('words','ipa','translation','notes')}))
                rows=self.api('lexeme-examples?id='+target['id'])['items']
                self.assertEqual(len(rows),1)
                self.assertEqual(rows[0]['form'],'x')
            else:
                self.api('example-save',dict(id=src['id'],revision=d['revision'],body=d['body']))
                refs=self.detail(src)['body']['targets']
                self.assertEqual([r['segmentation_ref']['key'] for r in refs],['1:host'])
