import source_fixtures
import copy
import json
import sqlite3
import unittest
from contextlib import closing,nullcontext
from unittest.mock import patch

from corporium import grammar
from corporium import grammar_audit_cache as cache
from corporium import server
import test_grammar


class AuditSpeedTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','seed','entries','tag','word','link','undo','example'):
        locals()[name]=getattr(test_grammar.GrammarTests,name)

    def audit(self,**q):
        from urllib.parse import urlencode
        code,r=self.call('/api/grammar-audit?'+urlencode(dict(language='ordos',reuse='1',**q)));self.assertEqual(code,200,r);return r

    def fresh(self,**q):
        from urllib.parse import urlencode
        code,r=self.call('/api/grammar-audit?'+urlencode(dict(language='ordos',reuse='0',**q)));self.assertEqual(code,200,r);return r

    def test_tag_only_edits_reuse_facts_and_rename_rescans_changed_sources(self):
        self.seed('#pass([], (([home-x],[house-PL]),([p],[1SG.nom]),([l],[NOM.GEN]),([z],[all])), [])')
        self.audit()
        for mode in ('delete','wal'):
            with self.subTest(mode=mode):
                with server.connect(audit=False) as db:db.execute('PRAGMA journal_mode='+mode)
                self.audit()
                with (patch.object(grammar,'audit_word_facts',side_effect=AssertionError('tag edit rescanned source')) if mode=='delete' else nullcontext()):
                    tag=self.tag('pl',aliases=['PLURAL'])
                    current=self.audit()
                self.assertEqual(current,self.fresh())
                for values in [dict(description='description',category='number'),dict(symbol='plural',aliases=['PL']),dict(symbol='plural',aliases=['PL','NOM'])]:
                    with server.connect(audit=False) as db:before=[tuple(r) for r in db.execute('SELECT id,body FROM entries_documents ORDER BY id')]
                    code,_=self.call('/api/grammar-save',{**tag,**values});self.assertEqual(code,200)
                    with server.connect(audit=False) as db:changed=before!=[tuple(r) for r in db.execute('SELECT id,body FROM entries_documents ORDER BY id')]
                    # Registered-label renaming now rewrites recognized old tags.
                    # Reusing pre-rename source facts would return stale content.
                    guard=patch.object(grammar,'audit_word_facts',wraps=grammar.audit_word_facts) if changed else patch.object(grammar,'audit_word_facts',side_effect=AssertionError('tag-only edit rescanned source')) if mode=='delete' else nullcontext()
                    with guard as analyzed:current=self.audit(lower='true')
                    if changed:self.assertTrue(analyzed.called)
                    self.assertEqual(current,self.fresh(lower='true'))
                    tag=next(t for t in self.call('/api/grammar-tags?language=ordos')[1] if t['id']==tag['id'])
                code,_=self.call('/api/grammar-delete',{**tag,'confirmed':True});self.assertEqual(code,200)
                with (patch.object(grammar,'audit_word_facts',side_effect=AssertionError('delete rescanned source')) if mode=='delete' else nullcontext()):current=self.audit()
                self.assertEqual(current,self.fresh())
                code,_=self.call('/api/grammar-ignore',dict(items=[dict(symbol='PL')]));self.assertEqual(code,200)
                with (patch.object(grammar,'audit_word_facts',side_effect=AssertionError('ignore rescanned source')) if mode=='delete' else nullcontext()):current=self.audit()
                self.assertEqual(current,self.fresh())
                code,_=self.call('/api/grammar-unignore',dict(items=[dict(symbol='PL')]));self.assertEqual(code,200)

    def test_tag_only_promotion_rejects_external_commit_after_our_save(self):
        self.seed('#pass([], (([x],[PL])), [])')
        for mode in ('delete','wal'):
            with server.connect(audit=False) as db:db.execute('PRAGMA journal_mode='+mode)
            self.audit();real=cache.promote
            changed_gloss='NOM' if mode=='delete' else 'PST'
            def raced(db,proof,changes):
                with closing(sqlite3.connect(server.DB)) as writer:
                    source_fixtures.patch_values(writer,'entries',None,((('words', 0, 'gloss'), changed_gloss),));writer.commit()
                real(db,proof,changes)
            with patch.object(cache,'promote',raced):tag=self.tag('PL')
            with patch.object(grammar,'audit_word_facts',wraps=grammar.audit_word_facts) as analyze:current=self.audit()
            self.assertTrue(analyze.called);self.assertEqual(current,self.fresh())
            self.assertIn(changed_gloss,[u['symbol'] for u in current['unknown']])
            self.call('/api/grammar-delete',{**tag,'confirmed':True})

    def test_batch_registration_and_ignore_reuse_source_facts(self):
        self.seed('#pass([], (([a-b],[NOM-PL]),([c],[PST])), [])');self.audit()
        code,r=self.call('/api/grammar-register-batch',dict(items=[dict(symbol='NOM'),dict(symbol='PL')]))
        self.assertEqual(code,200,r)
        with patch.object(grammar,'audit_word_facts',side_effect=AssertionError('batch registration rescanned sources')):current=self.audit()
        self.assertEqual(current,self.fresh())
        self.assertEqual(self.call('/api/grammar-ignore',dict(items=[dict(symbol='PST')]))[0],200)
        with patch.object(grammar,'audit_word_facts',side_effect=AssertionError('ignore rescanned sources')):current=self.audit()
        self.assertEqual(current,self.fresh())

    def test_source_edit_undo_and_dictionary_meaning_changes_invalidate_facts(self):
        e=self.seed();x=self.word();self.link(e['words'][0]['unit_id'],x);self.audit()
        e=self.entries()[0];e['notes']='changed';code,_=self.call('/api/save',e);self.assertEqual(code,200)
        with patch.object(grammar,'audit_word_facts',wraps=grammar.audit_word_facts) as analyze:current=self.audit()
        self.assertTrue(analyze.called);self.assertEqual(current,self.fresh())
        self.undo();self.assertEqual(self.audit(),self.fresh())
        x=self.call('/api/lexeme?id='+x['id'])[1];x['body']['usages'][0]['senses'][0]['short_gloss']='PL'
        self.assertEqual(self.call('/api/lexeme-save',x)[0],200)
        self.assertEqual(self.audit(),self.fresh())

    def test_usage_cards_are_independent_of_private_analysis_and_fact_cache(self):
        self.seed('\n'.join('#pass([], (([a],[NOM]),([a],[NOM])), [])' for _ in range(25)))
        tag=self.tag('NOM');self.audit()
        current=self.audit(issue='usage',tag=tag['id']);expected=self.fresh(issue='usage',tag=tag['id'])
        self.assertEqual(current,expected)
        current['items'][0]['body']['words'][0]['morphemes'].clear()
        self.assertEqual(self.audit(issue='usage',tag=tag['id']),expected)
        self.assertEqual(self.audit(issue='usage',tag=tag['id'],page='2'),self.fresh(issue='usage',tag=tag['id'],page='2'))

    def test_mixed_write_and_failed_save_never_promote(self):
        self.seed();tag=self.tag('PL');self.audit()
        from corporium import journal
        token=journal.action.set(journal.LABELS['/api/grammar-save'])
        try:
            with server.connect() as db:
                db.execute("UPDATE grammar_tags SET description='mixed',revision=revision+1 WHERE id=?",(tag['id'],))
                source_fixtures.patch_values(db,'entries',None,((('words', 0, 'gloss'), 'NOM'),))
        finally:journal.action.reset(token)
        self.assertEqual(self.audit(),self.fresh())
        before=self.audit()
        self.assertEqual(self.call('/api/grammar-save',{**tag,'revision':-1})[0],400)
        self.assertEqual(self.audit(),before)

    def test_private_word_cache_matches_full_analysis_and_bounds_memory(self):
        words=[dict(form='so<l>ma',gloss='home<neg#sub[POT]>'),dict(form='x',gloss=''),dict(form='#',gloss=''),dict(form='，',gloss='',punctuation=True,punctuation_form='，'),dict(form='a-b',gloss='PL')]
        cache_=grammar.AuditAnalysisCache(limit=25000,items=2)
        for n,w in enumerate(words*3):
            a=grammar.corpus.analyze(dict(ipa='',translation='',words=[copy.deepcopy(w)]))['words'][0]
            b=copy.deepcopy(w);cache_.apply(b,n)
            self.assertEqual(b,a);self.assertLessEqual(cache_.bytes,25000);self.assertLessEqual(len(cache_.values),2)
            self.assertEqual(cache_.fact(w),cache_.summarize(a))
            self.assertLessEqual(cache_.fact_bytes,25000);self.assertLessEqual(len(cache_.facts),2)

    def test_orphan_lexeme_and_morpheme_links_are_absent_from_fresh_and_cached_audits(self):
        e=self.seed('#pass([], (([a],[A]),([b],[B])), [])');x=self.word()
        code,m=self.call('/api/morpheme-save',dict(form='b',body=dict(gloss='B',entry_type='root')));self.assertEqual(code,200,m)
        m=self.call('/api/lexeme?id='+m['id'])[1]
        self.link(e['words'][1]['unit_id'],m);self.link(e['words'][0]['unit_id'],x)
        with server.connect(audit=False) as db:db.execute('DELETE FROM entries WHERE id=?',(e['id'],))
        with server.connect(audit=False) as db:before=[dict(r) for r in db.execute('SELECT * FROM lexical_links')]
        self.assertEqual(len(before),2)
        for source in ('all','corpus','independent'):
            for issue in ('all','link'):
                expected=self.fresh(source=source,issue=issue)
                self.assertEqual(expected['items'],[]);self.assertEqual(expected['total'],0);self.assertEqual(expected['counts'],{})
                self.assertEqual(expected['page'],1);self.assertEqual(expected['pages'],1)
                self.assertEqual(self.audit(source=source,issue=issue),expected)
        with server.connect(audit=False) as db:self.assertEqual([dict(r) for r in db.execute('SELECT * FROM lexical_links')],before)


if __name__=='__main__':unittest.main()
