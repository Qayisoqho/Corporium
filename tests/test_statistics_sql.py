"""Typed generation parity, local updates, restart, rollback and exchange."""
from unittest.mock import patch
import unittest

from corporium import analysis_workspace
from corporium import corpus_statistics
from corporium import server
import source_fixtures
from corporium import statistics_sql
from corporium import statistics_gc
import test_vocabulary_statistics as fixture


class TypedStatisticsTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','args','entry','undo','m','bind','run_stats','page'):
        locals()[name]=getattr(fixture.VocabularyTests,name)

    def check_full(self,run,case=True):
        with server.connect(audit=False) as db:
            expected=corpus_statistics.calculate(db,'ordos',corpus_statistics.normalize({}),case=case)
            row=db.execute('SELECT payload FROM analysis_runs WHERE id=?',(run['id'],)).fetchone()
            self.assertTrue(statistics_sql.native(row['payload']))
            actual=analysis_workspace.unpack(row['payload'],db=db)
            self.assertEqual(actual,dict(hits=expected.pop('_hits'),vocabulary=expected.pop('_vocabulary'),statistics=expected))

    def test_shared_sequences_keep_positions_and_saved_owners_independent(self):
        a=self.source('corpus',[('e\u0301','A'),('na','N')])
        b=self.source('independent',[('é','B'),('na','ROOT')])
        c=self.source('independent',[('.', ''),('é','B'),('na','ROOT')])
        first=self.run_stats();self.check_full(first)
        saved=self.api('analysis-save',dict(kind='snapshot',name='shared sequence',run_id=first['id']))
        with server.connect(audit=False) as db:
            refs={r['id']:r['wordset'] for r in db.execute('SELECT id,wordset FROM statistics_fact_wordsets')}
            self.assertEqual(refs[a['id']],refs[b['id']])
            self.assertNotEqual(refs[b['id']],refs[c['id']])
            payload=db.execute('SELECT payload FROM analysis_saved WHERE id=?',(saved['id'],)).fetchone()[0]
            old=statistics_sql.result(db,payload)
            source_fixtures.patch_values(db,'entries',a['id'],((('words',1,'form'),'changed'),))
        self.check_full(self.run_stats())
        with server.connect(audit=False) as db:
            self.assertEqual(statistics_sql.result(db,payload),old)
            refs={r['id']:r['wordset'] for r in db.execute('SELECT id,wordset FROM statistics_fact_wordsets')}
            self.assertNotEqual(refs[a['id']],refs[b['id']])

    def test_sequence_digest_collision_requires_exact_ordered_content(self):
        from corporium import statistics_wordsets
        class Collision:
            def digest(self):return b'x'*32
        with server.connect(audit=False) as db:
            one=db.execute("INSERT INTO count_sql_word_values(form,fold) VALUES('one','one')").lastrowid
            two=db.execute("INSERT INTO count_sql_word_values(form,fold) VALUES('two','two')").lastrowid
            store=statistics_wordsets.Store(db)
            with patch.object(statistics_wordsets,'sha256',return_value=Collision()):
                store.intern([(0,one)],1,0)
                with self.assertRaisesRegex(ValueError,'身份校验'):
                    store.intern([(0,two)],1,0)

    def test_legacy_scalar_fallback_keeps_batch_forms(self):
        from corporium import statistics_facts, statistics_wordsets
        ordinary=self.source('corpus',[('repeated','N')]*12)
        legacy=self.source('independent',[('legacy-punctuation','N')])
        punctuation=self.source('independent',[('excluded','N')])
        with server.connect(audit=False) as db:
            source_fixtures.patch_values(db,'entries',ordinary['id'],tuple(
                (('words',i,'annotation_id'),'profile-occurrence-'+str(i)) for i in range(12)))
            source_fixtures.patch_values(db,'dictionary_examples',legacy['id'],(
                (('words',0,'punctuation'),'legacy truthy'),(('words',0,'punctuation_form'),'legacy-punctuation')))
            source_fixtures.patch_values(db,'dictionary_examples',punctuation['id'],(
                (('words',0,'punctuation'),True),(('words',0,'punctuation_form'),'excluded')))
            db.execute("INSERT INTO statistics_form_facts VALUES('unrelated-cache','unrelated-cache',1,1,0)")
            with patch.object(statistics_facts,'ready',return_value=False):
                expected=corpus_statistics.calculate(db,'ordos',corpus_statistics.normalize({}))
            original=statistics_wordsets.fast;observed=[]
            def checked(db,kind,frames):
                self.assertNotIn('unrelated-cache',frames.forms.forms.rows)
                observed.append(kind)
                return original(db,kind,frames)
            with patch.object(statistics_facts,'BULK_MIN',0),patch.object(statistics_wordsets,'fast',side_effect=checked):
                self.assertEqual(corpus_statistics.calculate(db,'ordos',corpus_statistics.normalize({})),expected)
            self.assertIn('corpus',observed)
            self.assertIsNotNone(db.execute('SELECT 1 FROM statistics_fact_wordsets WHERE id=?',(ordinary['id'],)).fetchone())
            self.assertIsNone(db.execute('SELECT 1 FROM statistics_fact_wordsets WHERE id=?',(legacy['id'],)).fetchone())
            self.assertEqual(db.execute('''SELECT w.n FROM statistics_fact_wordsets f
              JOIN count_sql_wordsets w ON w.id=f.wordset WHERE f.id=?''',(punctuation['id'],)).fetchone()[0],0)

    def test_shared_initial_forms_keep_repeated_and_casefold_sentence_grains(self):
        for kind in ('corpus','independent'):
            self.source(kind,[('A','N'),('a','N'),('ß','N'),('ss','N'),('é','N'),('e\u0301','N')])
        for case in (True,False):self.check_full(self.run_stats(case=case),case)

    def test_frequency_rebuild_uses_selected_words_without_persistent_form_copies(self):
        self.source('corpus',[('A','N'),('a','N'),('A','N')])
        self.check_full(self.run_stats())
        with server.connect(audit=False) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM count_sql_wordset_forms').fetchone()[0],0)
            word=db.execute('SELECT wordset,value FROM count_sql_wordset_words LIMIT 1').fetchone()
            # An old derived copy must not become an authority for new runs.
            db.execute('INSERT INTO count_sql_wordset_forms VALUES(?,?,999)',tuple(word))
        self.check_full(self.run_stats(case=False),False)

    def test_native_gapped_and_negative_positions_follow_complete_reader_indices(self):
        from corporium import statistics_facts
        owners=[]
        for kind in ('corpus','independent'):
            for mode in ('gapped','negative'):
                owners.append((self.source(kind,[('a','N'),('b','N'),('c','N')]),mode))
        with server.connect(audit=False) as db:
            for owner,mode in owners:
                db.execute('UPDATE sentence_word_rows SET position=position+100 WHERE kind=? AND owner_id=?',(owner['kind'],owner['id']))
                expression='(position-100)*2' if mode=='gapped' else 'position-110'
                db.execute('UPDATE sentence_word_rows SET position='+expression+' WHERE kind=? AND owner_id=?',(owner['kind'],owner['id']))
            with patch.object(statistics_facts,'ready',return_value=False):
                expected=corpus_statistics.calculate(db,'ordos',corpus_statistics.normalize({}))
            with patch.object(statistics_facts,'BULK_MIN',0):
                self.assertEqual(corpus_statistics.calculate(db,'ordos',corpus_statistics.normalize({})),expected)
            for owner,_ in owners:
                self.assertIsNone(db.execute('SELECT 1 FROM statistics_fact_wordsets WHERE kind=? AND id=?',(owner['kind'],owner['id'])).fetchone())
                self.assertEqual([r[0] for r in db.execute('SELECT position FROM statistics_fact_words WHERE kind=? AND id=? ORDER BY position',(owner['kind'],owner['id']))],[0,1,2])

    def test_bulk_sequence_eviction_checks_pending_and_persisted_content(self):
        from corporium import statistics_wordsets
        class Collision:
            def __init__(self,value):self.value=value
            def digest(self):return self.value
        with server.connect(audit=False) as db:
            values=[db.execute('INSERT INTO count_sql_word_values(form,fold) VALUES(?,?)',(str(i),str(i))).lastrowid for i in range(3)]
            store=statistics_wordsets.Store(db,bulk=True,cache_items=0,header_items=0,batch_nodes=100)
            first=store.intern([(0,values[0])],1,0)
            store.intern([(0,values[1])],1,0)
            self.assertEqual(store.intern([(0,values[0])],1,0),first)
            store.flush()
            self.assertEqual(store.intern([(0,values[0])],1,0),first)
            for batch,digest in ((1,b'z'*32),(100,b'q'*32)):
                collision=statistics_wordsets.Store(db,bulk=True,cache_bytes=0,header_items=0,batch_nodes=batch)
                with patch.object(statistics_wordsets,'sha256',return_value=Collision(digest)):
                    collision.intern([(0,values[0])],1,0)
                    with self.assertRaisesRegex(ValueError,'身份校验'):
                        collision.intern([(0,values[2])],1,0)

    def test_native_form_interning_checks_pending_eviction_complete_limit_and_rollback(self):
        from corporium import statistics_native, statistics_wordsets
        with server.connect(audit=False) as db:
            for raw in ('catalog-one','catalog-two','catalog-three'):
                forms=statistics_native.Forms(db,bulk=False);forms.get(raw);forms.flush()
            bounded=statistics_native.Forms(db,bulk=True,cache_items=1,cache_bytes=4096,batch_nodes=100)
            self.assertFalse(bounded.forms.complete);self.assertFalse(bounded.values.complete)
            existing=bounded.get('catalog-three')[-1];bounded.flush()
            self.assertEqual(db.execute("SELECT count(*) FROM count_sql_word_values WHERE form='catalog-three'").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT id FROM count_sql_word_values WHERE form='catalog-three'").fetchone()[0],existing)
            pending=statistics_native.Forms(db,bulk=True,cache_items=0,cache_bytes=0,batch_nodes=100)
            decomposed=pending.get('e\u0301')[-1]
            self.assertEqual(pending.get('é')[-1],decomposed)
            self.assertEqual(pending.get('e\u0301')[-1],decomposed)
            store=statistics_wordsets.Store(db,bulk=True,batch_nodes=1,before_flush=pending.flush)
            wordset=store.intern([(0,decomposed)],1,0)
            self.assertIsNotNone(db.execute('SELECT 1 FROM count_sql_wordset_words WHERE wordset=?',(wordset,)).fetchone())
            self.assertEqual(pending.get('é')[-1],decomposed)
            db.execute('SAVEPOINT form_intern_rollback')
            rolled=statistics_native.Forms(db,bulk=True);rolled.get('rolled-form');rolled.flush()
            db.execute('ROLLBACK TO form_intern_rollback');db.execute('RELEASE form_intern_rollback')
            self.assertIsNone(db.execute("SELECT 1 FROM count_sql_word_values WHERE form='rolled-form'").fetchone())
            fresh=statistics_native.Forms(db,bulk=True);fresh.get('rolled-form');fresh.flush()
            self.assertEqual(db.execute("SELECT count(*) FROM count_sql_word_values WHERE form='rolled-form'").fetchone()[0],1)

    def test_v3_typed_facts_upgrade_keeps_local_words_and_dirty_owners(self):
        from corporium import statistics_facts, statistics_fast
        self.source('corpus',[('kept','N'),('é','E')])
        with server.connect(audit=False) as db:
            with patch.object(statistics_fast,'prepare',return_value=set()):statistics_facts.ready(db)
            before=[tuple(r) for r in db.execute('SELECT * FROM statistics_fact_words')]
            self.assertTrue(before)
            db.execute('UPDATE statistics_fact_state SET version=3')
            db.execute("INSERT OR IGNORE INTO statistics_fact_dirty VALUES('corpus','retired-owner')")
            dirty=[tuple(r) for r in db.execute('SELECT * FROM statistics_fact_dirty')]
            statistics_facts.initialize(db)
            self.assertEqual(db.execute('SELECT version FROM statistics_fact_state').fetchone()[0],4)
            self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM statistics_fact_words')],before)
            self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM statistics_fact_dirty')],dirty)

    def test_empty_wordset_reverse_index_restores_on_failure_without_promoting_unknown_proof(self):
        from corporium import statistics_wordsets, save_validation, lexicon
        source=self.source('corpus',[('original','N')])
        with server.connect(audit=False) as db:
            token=save_validation.begin(db)
            try:
                with save_validation.final_check(db):lexicon.validate_links(db)
                save_validation.complete(db)
            finally:save_validation.CURRENT.reset(token)
            prior=save_validation.snapshot(db);self.assertIsNotNone(prior)
            with self.assertRaisesRegex(RuntimeError,'cancelled'):
                with statistics_wordsets.bootstrap_store(db):
                    self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='count_sql_wordset_value'").fetchone())
                    raise RuntimeError('cancelled')
            self.assertIsNotNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='count_sql_wordset_value'").fetchone())
            self.assertIsNotNone(save_validation.snapshot(db))
            source_fixtures.patch_values(db,'entries',source['id'],((('words',0,'form'),'edited'),))
            self.assertIsNone(save_validation.snapshot(db))
            with statistics_wordsets.bootstrap_store(db):pass
            self.assertIsNone(save_validation.snapshot(db))

    def test_readonly_preinit_export_reads_legacy_and_viewless_shared_results(self):
        import sqlite3
        from corporium import record_sources
        from pathlib import Path
        from contextlib import closing
        self.source('corpus',[('before-init','N'),('é','E')]);run=self.run_stats()
        with server.connect(audit=False) as db:
            payload=db.execute('SELECT payload FROM analysis_runs WHERE id=?',(run['id'],)).fetchone()[0]
            self.assertTrue(payload.startswith(statistics_sql.PREFIX))
            expected=statistics_sql.result(db,payload)
            for mode in ('legacy','viewless'):
                path=Path(self.temp.name)/(mode+'.sqlite3')
                with closing(sqlite3.connect(path)) as target:
                    db.backup(target)
                    target.execute('DROP VIEW IF EXISTS count_sql_all_words')
                    target.execute('DROP VIEW IF EXISTS analysis_run_documents')
                    if mode=='legacy':
                        legacy_payload=statistics_sql.LEGACY_PREFIX+payload[len(statistics_sql.PREFIX):]
                        target.execute('UPDATE analysis_runs SET payload=? WHERE id=?',(legacy_payload,run['id']))
                        target.execute('''INSERT INTO count_sql_words SELECT s.version,w.ordinal,w.position,v.form,v.fold
                          FROM count_sql_version_wordsets s JOIN count_sql_wordset_words w ON w.wordset=s.wordset
                          JOIN count_sql_word_values v ON v.id=w.value''')
                        target.execute('''INSERT INTO statistics_fact_words SELECT f.kind,f.id,w.position,v.form
                          FROM statistics_fact_wordsets f JOIN count_sql_wordset_words w ON w.wordset=f.wordset
                          JOIN count_sql_word_values v ON v.id=w.value''')
                        target.execute('DROP VIEW IF EXISTS statistics_words')
                        for name in ('statistics_fact_wordsets','count_sql_version_wordsets','count_sql_wordset_words','count_sql_wordset_forms',
                                     'count_sql_wordsets','count_sql_word_values','count_sql_garbage_wordsets'):
                            target.execute('DROP TABLE '+name)
                        target.execute('UPDATE statistics_fact_state SET version=3')
                    target.commit()
                with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as readonly:
                    readonly.row_factory=sqlite3.Row;record_sources.configure(readonly)
                    schema=readonly.execute('PRAGMA schema_version').fetchone()[0]
                    stored_payload=legacy_payload if mode=='legacy' else payload
                    self.assertTrue(statistics_sql.native(stored_payload))
                    self.assertEqual(statistics_sql.parts(stored_payload),statistics_sql.parts(payload))
                    self.assertEqual(statistics_sql.result(readonly,stored_payload),expected)
                    if mode=='legacy':
                        from corporium import analysis_counts
                        self.assertEqual(analysis_counts.indexed_row(readonly,'run',run['id'],'ordos')['payload'],stored_payload)
                    exported=record_sources.backup_rows(readonly,'analysis_runs')
                    self.assertTrue(exported)
                    self.assertEqual(analysis_workspace.unpack(exported[0]['payload']),expected)
                    self.assertEqual(readonly.total_changes,0)
                    self.assertEqual(readonly.execute('PRAGMA schema_version').fetchone()[0],schema)

    def test_direct_target_language_edit_invalidates_ordinary_native_references(self):
        from corporium import statistics_facts
        self.source('corpus',[('house','HOME')])
        # Use the ordinary lexeme relation; no resolved morpheme dependency is
        # materialized for this owner, but its dictionary scope must still move.
        target=self.entry('house','HOME')
        with server.connect(audit=False) as db:
            import source_fixtures
            owner=db.execute('SELECT id FROM entries LIMIT 1').fetchone()[0]
            unit=db.execute("SELECT id FROM corpus_units WHERE entry_id=? AND kind='word'",(owner,)).fetchone()[0]
            db.execute("INSERT INTO lexical_links(id,unit_id,lexeme_id,language_id) VALUES('ordinary-target-ref',?,?,'ordos')",(unit,target['id']))
        run=self.run_stats('dictionary')
        other=self.api('save-language',dict(name='Other reference language',metadata={}))['id']
        with server.connect(audit=False) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM statistics_fact_dependencies WHERE target=?',(target['id'],)).fetchone()[0],0)
            db.execute('UPDATE lexemes SET language_id=? WHERE id=?',(other,target['id']))
        changed=self.run_stats('dictionary')
        with server.connect(audit=False) as db:
            with patch.object(statistics_facts,'ready',return_value=False):expected=corpus_statistics.calculate(db,'ordos',corpus_statistics.normalize(dict(mode='dictionary')))
            actual=analysis_workspace.unpack(db.execute('SELECT payload FROM analysis_runs WHERE id=?',(changed['id'],)).fetchone()[0],db=db)
            self.assertEqual(actual,dict(hits=expected.pop('_hits'),vocabulary=expected.pop('_vocabulary'),statistics=expected))

    def test_native_results_match_full_reader_and_do_not_pack_internal_documents(self):
        root=self.m('na');a=self.source('corpus',[('na-na','ROOT-ROOT'),('Na','N'),('é','E')])
        b=self.source('independent',[('e\u0301','E'),('na','ROOT')])
        self.bind(b,root,word=1)
        for case in (True,False):
            with patch.object(analysis_workspace,'pack',side_effect=AssertionError('internal JSON result written')):
                run=self.run_stats(case=case)
            self.check_full(run,case)
        with server.connect(audit=False) as db:
            before=db.execute('SELECT count(*) FROM count_sql_versions').fetchone()[0]
            source_fixtures.patch_values(db,'entries',a['id'],((('words',1,'form'),'changed'),))
        run=self.run_stats();self.check_full(run)
        with server.connect(audit=False) as db:self.assertEqual(db.execute('SELECT count(*) FROM count_sql_versions').fetchone()[0],before+1)

    def test_old_generations_and_frozen_records_survive_source_edits_and_restart(self):
        a=self.source('independent',[('old','X')]);first=self.run_stats()
        saved=self.api('analysis-save',dict(kind='snapshot',name='typed',run_id=first['id']))
        with server.connect(audit=False) as db:
            original=db.execute('SELECT payload FROM analysis_runs WHERE id=?',(first['id'],)).fetchone()[0]
            expected=statistics_sql.result(db,original)
            source_fixtures.patch_values(db,'dictionary_examples',a['id'],((('words',0,'form'),'new'),))
        self.check_full(self.run_stats())
        server.init()
        self.assertTrue(self.run_stats()['cached'])
        with server.connect(audit=False) as db:self.assertEqual(statistics_sql.result(db,original),expected)
        frozen=self.api('analysis-export?id='+saved['id']+'&snapshot=true&language=ordos')
        self.assertEqual(frozen['records']['independent:'+a['id']]['body']['words'][0]['form'],'old')
        package=self.api('backup')
        run=next(r for r in package['analysis_runs'] if r['id']==first['id'])
        self.assertEqual(analysis_workspace.unpack(run['payload']),expected)

    def test_rolled_back_preparation_does_not_change_published_generation(self):
        a=self.source('corpus',[('old','X')]);first=self.run_stats()
        with server.connect(audit=False) as db:
            before=[tuple(r) for r in db.execute('SELECT * FROM count_sql_profiles')]
            db.execute('SAVEPOINT cancelled')
            source_fixtures.patch_values(db,'entries',a['id'],((('words',0,'form'),'failed'),))
            result=analysis_workspace.run(db,'ordos',dict(query=dict(kind='counts',scope=dict(mode='language'))))
            self.assertFalse(result['cached'])
            db.execute('ROLLBACK TO cancelled');db.execute('RELEASE cancelled')
            self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM count_sql_profiles')],before)
        self.assertTrue(self.run_stats()['cached'])

    def test_native_word_child_edit_without_parent_revision_updates_counts(self):
        src=self.source('corpus',[('old','X')]);self.run_stats()
        with server.connect(audit=False) as db:db.execute("UPDATE sentence_word_rows SET form='new' WHERE kind='corpus' AND owner_id=?",(src['id'],))
        self.check_full(self.run_stats())

    def test_external_text_row_order_rebuilds_occurrence_order_without_changing_old_result(self):
        src=self.source('corpus',[('first','X')]);self.source('corpus',[('second','X')])
        first=self.run_stats()
        with server.connect(audit=False) as db:
            original=db.execute('SELECT payload FROM analysis_runs WHERE id=?',(first['id'],)).fetchone()[0]
            expected=statistics_sql.result(db,original)
            db.execute('UPDATE texts SET rowid=rowid+1000 WHERE id=(SELECT text_id FROM entries WHERE id=?)',(src['id'],))
        self.check_full(self.run_stats())
        with server.connect(audit=False) as db:self.assertEqual(statistics_sql.result(db,original),expected)

    def test_reclamation_keeps_snapshot_and_evidence_after_many_generations(self):
        src=self.source('independent',[('start','X')]);first=self.run_stats()
        snapshot=self.api('analysis-save',dict(kind='snapshot',name='frozen',run_id=first['id']))
        group=self.api('analysis-group',dict(name='evidence'))
        self.api('analysis-evidence',dict(group_id=group['id'],run_id=first['id'],index=0))
        with server.connect(audit=False) as db:
            payload=db.execute('SELECT payload FROM analysis_saved WHERE id=?',(snapshot['id'],)).fetchone()[0]
            expected=statistics_sql.result(db,payload)
        for i in range(7):
            with server.connect(audit=False) as db:source_fixtures.patch_values(db,'dictionary_examples',src['id'],((('words',0,'form'),'value'+str(i)),))
            self.run_stats()
        with server.connect(audit=False) as db:
            db.execute('DELETE FROM analysis_runs')
            for _ in range(100):
                if not statistics_gc.reclaim(db,budget_ms=100)['pending']:break
            else:self.fail('typed reclamation did not finish')
            self.assertEqual(statistics_sql.result(db,payload),expected)
            evidence=db.execute('SELECT payload FROM analysis_evidence').fetchone()[0]
            self.assertEqual(statistics_sql.value_read(db,evidence)['record']['body']['words'][0]['form'],'start')
            self.assertLessEqual(db.execute('SELECT count(*) FROM count_sql_versions').fetchone()[0],2)
        self.check_full(self.run_stats())

    def test_restored_sqlite_backup_keeps_old_snapshot_and_builds_new_incarnation(self):
        from pathlib import Path
        from corporium import project_backup, language_exchange
        src=self.source('independent',[('before','X')]);run=self.run_stats()
        saved=self.api('analysis-save',dict(kind='snapshot',name='saved',run_id=run['id']))
        with server.connect(audit=False) as db:
            payload=db.execute('SELECT payload FROM analysis_saved WHERE id=?',(saved['id'],)).fetchone()[0]
            expected=statistics_sql.result(db,payload)
            package=project_backup.prepare(db,server.DB)
        restored=Path(self.temp.name)/'restored.sqlite3'
        project_backup.restore(language_exchange.staged(server.DB,package['token'],'project-backup'),restored)
        server.DB=restored;server.init()
        with server.connect(audit=False) as db:source_fixtures.patch_values(db,'dictionary_examples',src['id'],((('words',0,'form'),'after'),))
        self.check_full(self.run_stats())
        with server.connect(audit=False) as db:self.assertEqual(statistics_sql.result(db,payload),expected)

    def test_unprepared_native_fallback_uses_typed_values_and_can_page_freeze_export(self):
        self.source('corpus',[('原文','N')])
        with patch.object(statistics_sql,'prepare',return_value=None),patch.object(analysis_workspace,'pack',side_effect=AssertionError('fallback JSON written')):
            run=self.run_stats()
            self.assertEqual(self.page(run)['statistics']['words'],1)
            saved=self.api('analysis-save',dict(kind='snapshot',name='fallback',run_id=run['id']))
        self.assertEqual(self.api('analysis-result?id='+saved['id']+'&snapshot=true&language=ordos')['statistics']['words'],1)
        self.assertEqual(self.api('analysis-export?id='+saved['id']+'&snapshot=true&language=ordos')['records'].popitem()[1]['body']['words'][0]['form'],'原文')
