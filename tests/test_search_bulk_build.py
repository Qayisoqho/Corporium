"""Set compilation must keep the canonical recipes and field readiness."""
from unittest.mock import patch
import unittest

from corporium import gloss_search_bulk
from corporium import gloss_search_index
from corporium import sentence_search_index as index
from corporium import search_word_store
from corporium import search_recipe_bulk
from corporium import save_validation
from corporium import server
import source_fixtures
import test_shared_search_index as shared_fixture


class SearchBulkBuildTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','seed','entries','undo','api','word','example','detail','link','fixture','change','mode','compare'):
        locals()[name]=getattr(shared_fixture.SharedSearchTests,name)

    @staticmethod
    def image(db):
        queries=dict(
          recipes='SELECT identity,content,source_form,source_gloss,output_form,output_gloss,output_mode,revision FROM gloss_search_recipes ORDER BY identity',
          inputs='''SELECT r.identity,i.present,i.form_kind,i.gloss_kind,i.punctuation,i.punctuation_form,i.source_root,i.analysis_root
            FROM gloss_search_inputs i JOIN gloss_search_recipes r ON r.id=i.recipe ORDER BY r.identity''',
          words='''SELECT w.kind,w.owner_id,w.word,r.identity,w.unit_id FROM gloss_search_words w JOIN gloss_search_recipes r
            ON r.id=w.recipe_id ORDER BY w.kind,w.owner_id,w.word''',
          bindings='''SELECT r.identity,b.ordinal,b.unit_key,b.meaning_id,b.mode,b.override_text,b.pattern,b.revision,
            b.source_binding_revision,b.source_meaning_revision,b.source_hash FROM gloss_search_bindings b
            JOIN gloss_search_recipes r ON r.id=b.recipe ORDER BY r.identity,b.ordinal''',
          keys='''SELECT r.identity,k.field,v.value FROM gloss_search_keys k JOIN gloss_search_recipes r ON r.id=k.recipe_id
            JOIN projection_search_values v ON v.id=k.value_id ORDER BY r.identity,k.field,v.value''')
        return {name:[tuple(r) for r in db.execute(sql)] for name,sql in queries.items()}

    def test_all_fields_does_not_prepare_raw_forms_but_both_orders_keep_results(self):
        self.fixture()
        for first,second in (('all','form'),('form','all')):
            with server.connect(audit=False) as db:index.drop(db);index.initialize(db)
            self.compare(dict(field=first,q='home',include_independent='true'))
            with server.connect(audit=False) as db:
                if first=='all':
                    self.assertEqual(db.execute("SELECT count(*) FROM sentence_search_postings WHERE field='form'").fetchone()[0],0)
                    self.assertEqual(index.pending(db,'all'),0)
                    self.assertGreater(index.pending(db,'form'),0)
                else:self.assertGreater(index.pending(db,'all'),0)
            self.compare(dict(field=second,q='home',include_independent='true'))
            with server.connect(audit=False) as db:
                self.assertEqual(index.pending(db,'all'),0);self.assertEqual(index.pending(db,'form'),0)

    def test_complete_bulk_inputs_bindings_unicode_and_source_slots_match(self):
        e,ex,x=self.fixture();self.change(x,'新义')
        self.seed('#pass([], (([a-b],[A-B]),([ǰi],[HOME]),([ir<e>],[go<IPFV>]),([#],[])), [])')
        self.example([('a-b','A-B'),('ǰi','HOME'),('a~a','A~A')])
        with server.connect(audit=False) as db:
            index.drop(db);index.initialize(db)
            with patch.object(gloss_search_bulk,'MIN_OWNERS',10**9):gloss_search_index.refresh(db)
            expected=self.image(db)
            index.drop(db);index.initialize(db)
            with patch.object(gloss_search_bulk,'MIN_OWNERS',0),patch.object(gloss_search_bulk,'_prepare',wraps=gloss_search_bulk._prepare) as compiled:
                gloss_search_index.refresh(db)
            self.assertEqual(compiled.call_count,1)
            self.assertEqual(self.image(db),expected)
            self.assertFalse(db.execute('SELECT 1 FROM gloss_search_dirty').fetchone())

    def test_bulk_changed_slots_then_meaning_only_update_preserve_canonical_map(self):
        e,ex,x=self.fixture()
        with server.connect(audit=False) as db:
            with patch.object(gloss_search_bulk,'MIN_OWNERS',0):gloss_search_index.refresh(db)
            source_fixtures.patch_values(db,'entries',e['id'],((('words',0,'form'),'changed'),))
            with patch.object(gloss_search_bulk,'MIN_OWNERS',0):gloss_search_index.refresh(db)
            actual=self.image(db)
            index.drop(db);index.initialize(db)
            with patch.object(gloss_search_bulk,'MIN_OWNERS',10**9):gloss_search_index.refresh(db)
            self.assertEqual(self.image(db),actual)
        self.compare(dict(field='all',q='changed',include_independent='true'))

    def test_bulk_failure_rolls_back_indexes_queues_and_keeps_research(self):
        self.fixture()
        with server.connect(audit=False) as db:
            index.drop(db);index.initialize(db)
            source=[tuple(r) for r in db.execute('SELECT id,body FROM entries_documents ORDER BY id')]
            queue=[tuple(r) for r in db.execute('SELECT * FROM gloss_search_dirty ORDER BY kind,owner_id')]
        native=search_recipe_bulk.Compiler.register
        def fail(*args,**kwargs):native(*args,**kwargs);raise RuntimeError('cancel bulk compilation')
        with self.assertRaisesRegex(RuntimeError,'cancel bulk'):
            with server.connect(audit=False) as db,patch.object(gloss_search_bulk,'MIN_OWNERS',0),patch.object(search_recipe_bulk.Compiler,'register',new=fail):
                index.refresh(db,'all')
        with server.connect(audit=False) as db:
            self.assertEqual(source,[tuple(r) for r in db.execute('SELECT id,body FROM entries_documents ORDER BY id')])
            self.assertEqual(queue,[tuple(r) for r in db.execute('SELECT * FROM gloss_search_dirty ORDER BY kind,owner_id')])
            self.assertFalse(db.execute('SELECT 1 FROM sentence_hit_batch').fetchone())

    def test_late_bitmap_failure_restores_indexes_queues_and_proof_in_same_transaction(self):
        self.fixture()
        with server.connect(audit=False) as db:
            index.drop(db);index.initialize(db)
            def state():
                names=('sentence_search_dirty','gloss_search_dirty','material_search_dirty','sentence_hit_bits','sentence_hit_dirty')
                return {t:sorted(tuple(r) for r in db.execute('SELECT * FROM '+t)) for t in names}
            expected=state();proof=save_validation.state(db)
            sql="SELECT name,sql FROM sqlite_master WHERE name IN ('sentence_hit_by_block','sentence_hit_by_value') ORDER BY name"
            indexes=[tuple(r) for r in db.execute(sql)]
            initialize=save_validation.initialize
            def fail(*args,**kwargs):
                initialize(*args,**kwargs)
                raise RuntimeError('late bootstrap cancellation')
            with patch.object(save_validation,'initialize',side_effect=fail),self.assertRaisesRegex(RuntimeError,'late bootstrap'):
                index.refresh(db,'all')
            self.assertEqual(state(),expected)
            self.assertEqual(save_validation.state(db),proof)
            self.assertEqual([tuple(r) for r in db.execute(sql)],indexes)
            self.assertFalse(db.execute('SELECT 1 FROM sentence_hit_batch').fetchone())
            index.refresh(db,'all');self.assertEqual(index.pending(db,'all'),0)

    def test_v3_prepared_search_cache_migrates_without_rebuilding_recipes(self):
        self.fixture()
        with server.connect(audit=False) as db:
            index.refresh(db,'form');index.refresh(db,'all')
            expected=self.image(db)
            db.execute("UPDATE sentence_search_version SET value='sentence-fields-v3'")
            db.execute('DROP INDEX sentence_search_scalar_dirty');db.execute('DROP INDEX sentence_search_form_dirty')
            index.initialize(db)
            self.assertEqual(self.image(db),expected)
            self.assertEqual(index.pending(db,'all'),0);self.assertEqual(index.pending(db,'form'),0)
            self.assertEqual(db.execute('SELECT value FROM sentence_search_version').fetchone()[0],index.VERSION)
        self.compare(dict(field='all',q='home',include_independent='true'))

    def test_preparation_cache_restores_connection_preferences_on_failure(self):
        with server.connect(audit=False) as db:
            db.execute('PRAGMA cache_size=-262144');db.execute('PRAGMA temp.cache_size=64')
            before=tuple(db.execute('PRAGMA '+p+'.cache_size').fetchone()[0] for p in ('main','temp'))
            with patch.object(index,'pending',return_value=201),self.assertRaisesRegex(RuntimeError,'cancel workspace'):
                with index.preparation_cache(db,'all'):
                    self.assertEqual(db.execute('PRAGMA cache_size').fetchone()[0],before[0])
                    raise RuntimeError('cancel workspace')
            self.assertEqual(tuple(db.execute('PRAGMA '+p+'.cache_size').fetchone()[0] for p in ('main','temp')),before)


if __name__=='__main__':unittest.main()
