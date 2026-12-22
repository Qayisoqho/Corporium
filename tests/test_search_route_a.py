"""Cold set publication must agree with complete incremental readers."""
from contextlib import contextmanager, ExitStack
from unittest.mock import patch
import unittest

from corporium import corpus
from corporium import gloss_search_bulk
from corporium import material_search_index
from corporium import scalar_search_bulk
from corporium import search_bulk
from corporium import search_morph_bulk
from corporium import sentence_scope_index
from corporium import sentence_search_index as index
from corporium import server
from corporium import save_validation
import source_fixtures
import test_search_bulk_build as bulk_fixture
import test_search_custom_fields as custom_fixture


@contextmanager
def thresholds(value):
    with ExitStack() as stack:
        for module,name in ((scalar_search_bulk,'MIN_OWNERS'),(gloss_search_bulk,'MIN_OWNERS'),
                            (search_morph_bulk,'MIN_OWNERS'),(sentence_scope_index,'MIN_OWNERS'),
                            (material_search_index,'BULK_CUSTOM_MIN')):
            stack.enter_context(patch.object(module,name,value))
        yield


class ColdPublicationTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','seed','entries','undo','api','word','example','detail','link','fixture','change','mode','compare'):
        locals()[name]=getattr(bulk_fixture.SearchBulkBuildTests,name)

    def image(self,db):
        result=bulk_fixture.SearchBulkBuildTests.image(db)
        result['postings']=[tuple(r) for r in db.execute('''SELECT p.kind,p.owner_id,p.field,p.word,v.value,p.unit_id
          FROM sentence_search_postings p JOIN sentence_search_values v ON v.id=p.value_id
          ORDER BY p.kind,p.owner_id,p.field,p.word,v.value''')]
        return result

    def test_all_ready_outputs_and_morphemes_match_incremental_compilation(self):
        _,_,x=self.fixture();self.change(x,'新义#sub[1]')
        self.seed('#pass([], (([a-b],[A-B]),([ir<e>],[go<IPFV>]),([a~a],[RED~A]),([#],[]),([ǰi],[X])), [])')
        self.example([('a-b','A-B'),('ǰi','X'),('a~a','RED~A')])
        with server.connect(audit=False) as db:
            index.drop(db);index.initialize(db)
            with thresholds(10**9):
                for field in ('all','form','morpheme'):index.refresh(db,field)
            expected=self.image(db)
            index.drop(db);index.initialize(db)
            with thresholds(1):
                for field in ('all','form','morpheme'):index.refresh(db,field)
            self.assertEqual(self.image(db),expected)
        for field,query in (('morpheme','a'),('all','新义'),('form','ǰi'),('original','#pass')):
            for mode in ('contains','exact','prefix','suffix'):
                self.compare(dict(field=field,q=query,mode=mode,include_independent='true'))

    def test_form_append_keeps_existing_scalar_bitmaps(self):
        self.fixture()
        with server.connect(audit=False) as db,thresholds(1):
            index.drop(db);index.initialize(db);index.refresh(db,'all')
            sql="SELECT * FROM sentence_hit_bits WHERE family='basic' AND field<>'form' ORDER BY field,value_id,block,word"
            expected=[tuple(r) for r in db.execute(sql)];statements=[]
            db.set_trace_callback(statements.append)
            index.refresh(db,'form');db.set_trace_callback(None)
            self.assertEqual([tuple(r) for r in db.execute(sql)],expected)
            self.assertFalse(any(s.startswith('DELETE FROM sentence_hit_bits') for s in statements))
            self.assertEqual(index.pending(db,'form'),0)

    def test_scalar_edit_during_first_form_build_is_not_lost(self):
        e,_,_=self.fixture()
        with server.connect(audit=False) as db,thresholds(1):
            index.refresh(db,'all')
            source_fixtures.patch_values(db,'entries',e['id'],((('translation',),'fresh scalar'),))
            index.refresh(db,'form')
            self.assertGreater(index.pending(db,'all'),0)
            index.refresh(db,'all')
        self.assertEqual(self.compare(dict(field='translation',q='fresh scalar'))['total'],1)

    def test_form_append_failure_restores_all_indexes_and_existing_bitmaps(self):
        self.fixture()
        with server.connect(audit=False) as db,thresholds(1):
            index.refresh(db,'all')
            def state():
                return {name:[tuple(r) for r in db.execute('SELECT * FROM '+name+' ORDER BY 1,2')]
                        for name in ('sentence_search_values','sentence_search_postings','sentence_search_dirty','sentence_hit_bits','sentence_hit_dirty')}
            before=state()
            schema=[tuple(r) for r in db.execute("SELECT name,sql FROM sqlite_master WHERE type='index' ORDER BY name")]
            with patch.object(save_validation,'initialize',side_effect=RuntimeError('append cancelled')),self.assertRaisesRegex(RuntimeError,'append cancelled'):
                index.refresh(db,'form')
            self.assertEqual(state(),before)
            self.assertEqual([tuple(r) for r in db.execute("SELECT name,sql FROM sqlite_master WHERE type='index' ORDER BY name")],schema)
            self.assertFalse(db.execute('SELECT 1 FROM sentence_hit_batch').fetchone())
            index.refresh(db,'form');self.assertEqual(index.pending(db,'form'),0)

    def test_stale_source_binding_does_not_apply_to_a_different_word(self):
        _,_,x=self.fixture();self.change(x,'changed meaning')
        with server.connect(audit=False) as db:
            db.execute("UPDATE gloss_bindings SET source_hash='different-source'")
            index.drop(db);index.initialize(db)
            with thresholds(10**9):index.refresh(db,'all')
            before=self.image(db)
            index.drop(db);index.initialize(db)
            with thresholds(1):index.refresh(db,'all')
            self.assertEqual(self.image(db),before)

    def test_scope_bulk_removes_deleted_sources_and_rolls_back(self):
        e,_,_=self.fixture()
        with server.connect(audit=False) as db,thresholds(1):
            index.refresh(db,'all');db.commit()
            before=[tuple(r) for r in db.execute('SELECT * FROM sentence_scope_records ORDER BY kind,id')]
            db.execute('BEGIN');db.execute('DELETE FROM entries WHERE id=?',(e['id'],))
            sentence_scope_index.refresh(db)
            self.assertFalse(db.execute("SELECT 1 FROM sentence_scope_records WHERE kind='corpus' AND id=?",(e['id'],)).fetchone())
            db.rollback()
            self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM sentence_scope_records ORDER BY kind,id')],before)

    def test_fts_rebuild_failure_restores_index_schema_values_and_retry(self):
        self.fixture()
        with server.connect(audit=False) as db:
            index.drop(db);index.initialize(db)
            schema=[tuple(r) for r in db.execute("SELECT name,sql FROM sqlite_master WHERE type='index' ORDER BY name")]
            with self.assertRaisesRegex(RuntimeError,'cancel rebuild'):
                with patch.object(search_bulk.long_tasks,'checkpoint',side_effect=RuntimeError('cancel rebuild')):
                    with search_bulk.bootstrap(db):
                        search_bulk.intern(db,'sentence_search',['ǰi','abc','A_B%'])
            self.assertEqual([tuple(r) for r in db.execute("SELECT name,sql FROM sqlite_master WHERE type='index' ORDER BY name")],schema)
            self.assertFalse(db.execute('SELECT 1 FROM sentence_search_values').fetchone())
            self.assertFalse(search_bulk.deferred(db,'sentence_search'))
            with search_bulk.bootstrap(db):search_bulk.intern(db,'sentence_search',['abc','ǰi'])
            ids=search_bulk.intern(db,'sentence_search',['abc','ǰi','def'])
            self.assertEqual(len(ids),3)
            self.assertEqual(db.execute("SELECT count(*) FROM sentence_search_fts WHERE sentence_search_fts MATCH 'abc'").fetchone()[0],1)

    def test_projection_bulk_keeps_nonblank_normalization_and_existing_references(self):
        from corporium.search_keys import Values
        with server.connect(audit=False) as db:
            values=Values(db);existing=values.intern('ǰi')
            ids=search_bulk.intern(db,'projection_search',['ǰi','  ','MiXeD','a_b%'])
            self.assertEqual(ids['ǰi'],existing)
            query,args=values.query('',mode='present')
            self.assertNotIn(ids['  '],{r[0] for r in db.execute(query,args)})
            for case in (False,True):
                for mode in ('contains','exact','prefix','suffix'):
                    sql,args=values.query('MiXeD',case,mode)
                    self.assertIn(ids['MiXeD'],{r[0] for r in db.execute(sql,args)})

    def test_gloss_bulk_honors_keys_false_and_fills_pending_later(self):
        from corporium import gloss_search_index
        self.fixture()
        with server.connect(audit=False) as db,thresholds(1):
            index.drop(db);index.initialize(db)
            gloss_search_index.refresh(db,keys=False)
            self.assertEqual(db.execute('SELECT count(*) FROM gloss_search_keys').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT count(*) FROM projection_search_values').fetchone()[0],0)
            self.assertGreater(db.execute('SELECT count(*) FROM gloss_search_key_pending').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT count(*) FROM gloss_search_recipes WHERE dirty=1').fetchone()[0],0)
            gloss_search_index.refresh(db,keys=True)
            self.assertEqual(db.execute('SELECT count(*) FROM gloss_search_key_pending').fetchone()[0],0)
            self.assertGreater(db.execute('SELECT count(*) FROM gloss_search_keys').fetchone()[0],0)
            actual=self.image(db)
            index.drop(db);index.initialize(db)
            with thresholds(10**9):gloss_search_index.refresh(db,keys=True)
            self.assertEqual(actual,self.image(db))

    def test_nested_bootstrap_and_cold_batch_keeps_single_save_validation_proof(self):
        self.fixture()
        with server.connect(audit=False) as db,thresholds(1):
            index.drop(db);index.initialize(db)
            save_validation.initialize(db)
            # Mark database trusted with a valid checked_epoch == epoch.
            db.execute('UPDATE save_validation_state SET checked_epoch=epoch WHERE id=1')
            self.assertIsNotNone(save_validation.snapshot(db))
            calls=[]
            orig=save_validation.initialize
            def spy(conn,prior=None,**kw):
                calls.append(prior is not None)
                return orig(conn,prior,**kw)
            real_pending=index.pending
            with patch.object(index,'pending',side_effect=lambda conn,f:201 if real_pending(conn,f) else 0), \
                 patch.object(save_validation,'initialize',side_effect=spy):
                index.refresh(db,'all')
            self.assertEqual(calls,[True])
            self.assertIsNotNone(save_validation.snapshot(db))

    def test_morpheme_append_uses_field_batch_and_recovers_on_failure(self):
        self.fixture()
        self.seed('#pass([], (([a-b],[A-B]),([ir<e>],[go<IPFV>])), [])')
        with server.connect(audit=False) as db,thresholds(1):
            index.drop(db);index.initialize(db)
            index.refresh(db,'all');index.refresh(db,'form')
            non_morph="SELECT * FROM sentence_hit_bits WHERE family='basic' AND field<>'morpheme' ORDER BY field,value_id,block,word"
            before_bits=[tuple(r) for r in db.execute(non_morph)]
            schema=[tuple(r) for r in db.execute("SELECT type,name,sql FROM sqlite_master WHERE type IN ('index','trigger') ORDER BY type,name")]
            with patch.object(save_validation,'initialize',side_effect=RuntimeError('morph cancelled')), \
                 self.assertRaisesRegex(RuntimeError,'morph cancelled'):
                index.refresh(db,'morpheme')
            self.assertEqual([tuple(r) for r in db.execute(non_morph)],before_bits)
            self.assertEqual([tuple(r) for r in db.execute("SELECT type,name,sql FROM sqlite_master WHERE type IN ('index','trigger') ORDER BY type,name")],schema)
            self.assertFalse(db.execute('SELECT 1 FROM sentence_hit_batch').fetchone())
            statements=[]
            db.set_trace_callback(statements.append)
            index.refresh(db,'morpheme')
            db.set_trace_callback(None)
            self.assertEqual([tuple(r) for r in db.execute(non_morph)],before_bits)
            self.assertEqual([tuple(r) for r in db.execute("SELECT type,name,sql FROM sqlite_master WHERE type IN ('index','trigger') ORDER BY type,name")],schema)
            self.assertFalse(any(s.startswith('DELETE FROM sentence_hit_bits') for s in statements))
            self.assertTrue(any('INSERT INTO sentence_hit_batch' in s for s in statements))
            self.assertEqual(index.pending(db,'morpheme'),0)
        self.compare(dict(field='morpheme',q='a',mode='exact',include_independent='true'))

    def test_trigger_deferral_catchup_and_rollback(self):
        from corporium import grammar_usage
        self.fixture()
        self.seed('#pass([], (([a],[A]),([b],[B])), [])')
        with server.connect(audit=False) as db,thresholds(1):
            index.drop(db);index.initialize(db)
            grammar_usage.initialize(db)
            save_validation.initialize(db)
            db.execute('DELETE FROM grammar_usage_dirty')
            db.execute('DELETE FROM grammar_usage_recipe_dirty')
            epoch_before=db.execute('SELECT epoch FROM grammar_usage_state WHERE id=1').fetchone()[0]
            triggers_before=[tuple(r) for r in db.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY name")]
            real_pending=index.pending
            with patch.object(index,'pending',side_effect=lambda conn,f:201 if real_pending(conn,f) else 0), \
                 patch.object(save_validation,'initialize',side_effect=RuntimeError('aborted')), \
                 self.assertRaisesRegex(RuntimeError,'aborted'):
                index.refresh(db,'all')
            self.assertEqual([tuple(r) for r in db.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY name")],triggers_before)
            self.assertEqual(db.execute('SELECT count(*) FROM grammar_usage_dirty').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT count(*) FROM grammar_usage_recipe_dirty').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT epoch FROM grammar_usage_state WHERE id=1').fetchone()[0],epoch_before)
            with patch.object(index,'pending',side_effect=lambda conn,f:201 if real_pending(conn,f) else 0):
                index.refresh(db,'all')
            self.assertEqual([tuple(r) for r in db.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY name")],triggers_before)
            expected_owners={tuple(r) for r in db.execute('SELECT DISTINCT kind,owner_id FROM gloss_search_words')}
            actual_owners={tuple(r) for r in db.execute('SELECT kind,id FROM grammar_usage_dirty')}
            self.assertEqual(actual_owners,expected_owners)
            expected_recipes={r[0] for r in db.execute('SELECT id FROM gloss_search_recipes')}
            actual_recipes={r[0] for r in db.execute('SELECT recipe FROM grammar_usage_recipe_dirty')}
            self.assertEqual(actual_recipes,expected_recipes)
            self.assertNotEqual(db.execute('SELECT epoch FROM grammar_usage_state WHERE id=1').fetchone()[0],epoch_before)

    def test_vocab_eviction_and_chunked_gloss_shrink_match_incremental(self):
        from corporium import gloss_search_index
        e,ex,_=self.fixture()
        self.seed('#pass([], (([x],[X]),([y],[Y]),([z],[Z])), [])')
        with server.connect(audit=False) as db:
            index.drop(db);index.initialize(db)
            vocab=search_bulk.Vocab(db,'sentence_search',limit=2,budget=512)
            resolved=vocab.resolve_many(['alpha','beta','gamma','delta','alpha','gamma'])
            vocab.flush()
            self.assertTrue(vocab.evicted)
            self.assertEqual(len(set(resolved.values())),4)
            self.assertEqual(db.execute("SELECT count(*) FROM sentence_search_fts WHERE sentence_search_fts MATCH 'gam'").fetchone()[0],1)
            index.drop(db);index.initialize(db)
            with thresholds(1),patch.object(gloss_search_bulk,'CHUNK_OWNERS',1):
                gloss_search_index.refresh(db)
                from corporium import record_sources
                body=record_sources.read(db,'entries',e['id'])
                body['words']=body['words'][:1]
                record_sources.write(db,'entries',e['id'],body,bump=False)
                gloss_search_index.refresh(db)
                actual=self.image(db)
            index.drop(db);index.initialize(db)
            with thresholds(10**9):gloss_search_index.refresh(db)
            self.assertEqual(actual,self.image(db))


class ColdCustomFieldsTests(custom_fixture.CustomSearchTests):
    def setUp(self):
        super().setUp()
        self.enterContext(thresholds(1))


if __name__=='__main__':unittest.main()
