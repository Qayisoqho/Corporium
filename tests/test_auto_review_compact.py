"""The committed ordinary lane is identical to the complete reference matcher."""
from importlib import import_module
from unittest.mock import patch
from contextlib import closing
import sqlite3
import unittest

from corporium import auto_match_index
from corporium import auto_persistent
from corporium import auto_preview_store
from corporium import lexicon
from corporium import server
import source_fixtures
import test_sentence_dictionary as fixture


class CompactReviewTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','entry','undo'):
        locals()[name]=getattr(fixture.SentenceDictionaryTests,name)

    def review(self):
        with server.connect(audit=False) as db:
            with patch.object(auto_preview_store,'THRESHOLD',0):
                committed=auto_persistent.prepare_committed(db,'ordos',('','-=.','edges'))
                self.assertTrue(committed)
                result=auto_persistent.plan(db,'ordos',('','-=.','edges'),prepare_index=True,committed=committed)
        with server.connect(audit=False) as db:expected=lexicon.auto_link_plan(db,'ordos',_persistent=False)
        for key in ('matches','ambiguous','suggestions','multipart_warnings','already_linked'):
            actual=list(result[key]) if key=='matches' else result.get(key,[])
            self.assertEqual(actual,expected.get(key,[]),key)
        return result

    def test_complete_labels_order_references_generations_and_actual_undo(self):
        for form,gloss in (('a','A'),('b','B'),('c','C'),('ǰi','J')):self.entry(form,gloss)
        owners=[]
        for kind in ('corpus','independent'):
            owners.append(self.source(kind,[('a','A'),('b-c','B-C'),('ǰi','J'),('a','A')]))
        first=self.review();old=list(first['matches'])
        with first['matches'].connection() as cache:
            self.assertGreater(cache.execute('SELECT count(*) FROM match_rows WHERE candidate_value IS NOT NULL').fetchone()[0],0)
        with server.connect(audit=False) as db:
            source_fixtures.patch_values(db,'dictionary_examples',owners[1]['id'],((('words',0,'form'),'b'),(('words',0,'gloss'),'B')))
        current=self.review();saved_current=list(current['matches']);self.assertEqual(list(first['matches']),old)
        result=self.api('lexeme-auto-link',dict(token=current['token'],reuse_preview=True))
        self.assertEqual(result['count'],len(current['matches']))
        self.assertEqual(len(self.review()['matches']),0)
        self.undo()
        identities=lambda rows:[(r['unit_id'],r['lexeme_id'],r['form'],r['gloss']) for r in rows]
        self.assertEqual(identities(self.review()['matches']),identities(saved_current))
        self.undo(True);self.assertEqual(len(self.review()['matches']),0)

    def test_negative_keys_ambiguity_multipart_and_no_commit_of_caller_edit(self):
        self.entry('a','A')
        src=self.source('corpus',[('a','A'),('new','N')]);self.source('independent',[('a','A'),('new','N')])
        self.review();self.entry('new','N');self.assertEqual(len(self.review()['matches']),4)
        self.entry('a…b','C',form_parts=['a-','-b']);self.review()
        with server.connect(audit=False) as db:
            db.execute('SAVEPOINT nested')
            source_fixtures.patch_values(db,'entries',src['id'],((('words',0,'gloss'),'X'),))
            self.assertFalse(auto_persistent.prepare_committed(db,'ordos',('','-=.','edges')))
            self.assertTrue(db.in_transaction)
            db.execute('ROLLBACK TO nested');db.execute('RELEASE nested')
        self.review()

    def test_failed_unpublished_bulk_generation_keeps_previous_rows_and_source(self):
        from corporium import derived_state
        self.entry('a','A');self.entry('b','B');src=self.source('corpus',[('a','A')]*4)
        first=self.review();old=list(first['matches'])
        with server.connect(audit=False) as db:
            source_fixtures.patch_values(db,'entries',src['id'],((('words',0,'form'),'b'),(('words',0,'gloss'),'B')))
        original=auto_persistent._write
        def fail(*args,**kwargs):original(*args,**kwargs);raise RuntimeError('cancel unpublished SQL review')
        with server.connect(audit=False) as db:
            committed=auto_persistent.prepare_committed(db,'ordos',('','-=.','edges'));before=derived_state.stamp(db)
            history=[tuple(r) for r in db.execute('SELECT * FROM undo_steps ORDER BY id')]
            with patch.object(auto_persistent,'_write',fail),self.assertRaisesRegex(RuntimeError,'unpublished SQL'):
                auto_persistent.plan(db,'ordos',('','-=.','edges'),prepare_index=True,committed=committed)
            self.assertEqual(derived_state.stamp(db),before)
            self.assertEqual(history,[tuple(r) for r in db.execute('SELECT * FROM undo_steps ORDER BY id')])
        self.assertEqual(list(first['matches']),old);self.review()

    def test_readonly_dirty_source_retains_the_complete_reference_path(self):
        self.entry('a','A');self.entry('b','B');src=self.source('corpus',[('a','A')])
        self.review()
        with server.connect(audit=False) as db:
            source_fixtures.patch_values(db,'entries',src['id'],((('words',0,'form'),'b'),(('words',0,'gloss'),'B')))
        with closing(sqlite3.connect(server.DB.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            db.row_factory=sqlite3.Row
            self.assertFalse(auto_persistent.prepare_committed(db,'ordos',('','-=.','edges')))
            expected=lexicon.auto_link_plan(db,'ordos',_persistent=False)
            actual=lexicon.auto_link_plan(db,'ordos',review=True,prepare_index=True,_cache_stage=True)
            self.assertEqual(actual['matches'],expected['matches'])

    def test_bulk_strict_keeps_other_categories_and_compatible_owner_columns(self):
        self.entry('a','A');self.entry('-b','B')
        self.api('lexeme-save',dict(headword='x',body=dict(usages=[dict(senses=[
            dict(short_gloss='X',definition='one'),dict(short_gloss='X',definition='two')])])) )
        for kind in ('corpus','independent'):self.source(kind,[('a','A'),('x','X'),('b','B')])
        result=self.review()
        self.assertEqual((len(result['matches']),len(result['ambiguous']),len(result['suggestions'])),(2,2,2))
        with result['matches'].connection() as cache:
            self.assertEqual(cache.execute('SELECT count(*) FROM matches WHERE entry_id IS NOT NULL').fetchone()[0],2)

    def test_actual_cold_worker_with_homonymous_morphemes_keeps_committed_bulk_lane(self):
        import threading
        from corporium import long_tasks
        self.entry('a','A')
        for gloss in ('M1','M2'):self.api('morpheme-save',dict(form='m',body=dict(gloss=gloss)))
        for kind in ('corpus','independent'):self.source(kind,[('a','A')]*3)
        peers=[];original=auto_persistent.prepare_committed
        def capture(db,*args,**kwargs):
            prepared=original(db,*args,**kwargs)
            peers.append(db.execute('SELECT count(*) FROM temp.auto_morpheme_peers').fetchone()[0])
            return prepared
        job=dict(id='compact-worker-regression',project=str(server.DB),kind='auto-match',
                 request=dict(language='ordos',reuse_preview='1'),cancel=threading.Event(),
                 ready=threading.Event(),state='queued')
        with patch.object(auto_preview_store,'THRESHOLD',0),patch.object(auto_persistent,'prepare_committed',capture),\
             patch.object(auto_persistent,'_index',wraps=auto_persistent._index) as prepare:
            long_tasks.run(job)
            self.assertEqual(job['state'],'done',job)
            self.assertEqual(prepare.call_count,1)
        self.assertGreater(peers[0],0)
        with server.connect(audit=False) as db:
            saved=auto_preview_store.lookup(db,'ordos',job['result']['token'])
            expected=lexicon.auto_link_plan(db,'ordos',_persistent=False)
        self.assertIsNotNone(saved)
        self.assertEqual(list(saved[0]['matches']),expected['matches'])
        with saved[0]['matches'].connection() as cache:
            self.assertEqual(cache.execute('SELECT count(*) FROM match_rows WHERE candidate_value IS NOT NULL').fetchone()[0],6)

    def test_prepared_stage_cannot_commit_or_publish_a_later_uncommitted_source_edit(self):
        self.entry('a','A');src=self.source('corpus',[('a','A')])
        with server.connect(audit=False) as db:
            prepared=auto_persistent.prepare_committed(db,'ordos',('','-=.','edges'))
            self.assertTrue(prepared)
            source_fixtures.patch_values(db,'entries',src['id'],((('words',0,'gloss'),'changed'),))
            self.assertIsNone(auto_persistent.plan(db,'ordos',('','-=.','edges'),prepare_index=True,committed=prepared))
            self.assertTrue(db.in_transaction)
            with server.connect(audit=False) as observer:
                self.assertEqual(import_module('corporium.record_sources').read(observer,'entries',src['id'])['words'][0]['gloss'],'A')
            db.rollback()

    def test_offset_cursor_and_empty_page_keep_current_and_retained_generation(self):
        self.entry('a','A');self.entry('b','B')
        owners=[self.source(kind,[('a','A')]*205) for kind in ('corpus','independent')]
        first=self.review();expected=list(first['matches'])
        for offset in (100,201,410,500):
            self.assertEqual(first['matches'].page(offset),expected[offset:offset+100])
        page,key=first['matches'].key_page(offset=101)
        self.assertEqual(page,expected[101:201])
        self.assertEqual(first['matches'].key_page(offset=201,after=key)[0],expected[201:301])
        with server.connect(audit=False) as db:
            source_fixtures.patch_values(db,'entries',owners[0]['id'],((('words',0,'form'),'b'),(('words',0,'gloss'),'B')))
        current=self.review();changed=list(current['matches'])
        self.assertEqual(first['matches'].page(101),expected[101:201])
        self.assertEqual(current['matches'].page(101),changed[101:201])
        self.assertEqual(current['matches'].page(len(changed)),[])


if __name__=='__main__':unittest.main()
