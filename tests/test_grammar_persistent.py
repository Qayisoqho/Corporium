"""Every audit rule survives owner deltas, modes, restarts and rollback."""
from unittest.mock import patch
import unittest
import sqlite3
import threading
from contextlib import closing

from corporium import grammar
from corporium import grammar_persistent
from corporium import grammar_native
from corporium import long_tasks
from corporium import grammar_wordsets
from corporium import record_sources
from corporium import server
import source_fixtures
import test_grammar_audit_speed as fixture
import test_gloss_inheritance


class PersistentGrammarTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','seed','entries','tag','word','link','undo','example','audit','fresh'):
        locals()[name]=getattr(fixture.AuditSpeedTests,name)

    def test_direct_cold_pins_readonly_authority_and_creates_no_shared_wordsets(self):
        from corporium import derived_state
        entry=self.seed('#pass([], (([a-b],[NOM-PL]),([x],[GEN])), [])')
        expected=self.fresh();self.assertEqual(self.audit(),expected)
        with server.connect(audit=False) as db:
            namespace='grammar-'+str(grammar_persistent.VERSION)+'-ordos-all'
            with derived_state.store(db,namespace) as (cache,token):
                tables={r[0] for r in cache.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertFalse(tables&{'audit_wordsets','audit_set_words','audit_owner_wordsets','audit_input_recipes'})
                self.assertEqual(cache.execute('SELECT count(*) FROM audit_word_rows').fetchone()[0],2)
                reader=grammar_native.Cold(db,dict(language='ordos'),cache=cache,token=token)
                try:
                    with self.assertRaises(sqlite3.OperationalError):
                        cache.execute('UPDATE audit_source.entries SET revision=revision+1 WHERE id=?',(entry['id'],))
                finally:reader.close()
        with server.connect(audit=False) as db:
            with derived_state.store(db,'grammar-mismatched-source') as (cache,token):
                with self.assertRaisesRegex(ValueError,'来源已变化'):
                    grammar_native.Cold(db,dict(language='ordos'),cache=cache,token=(token[0],token[1]+1,*token[2:]))

    def test_one_sentence_delta_and_restart_never_rescan_untouched_sources(self):
        self.seed('\n'.join('#pass([], (([a-b],[NOM-PL]),([x],[PST])), [])' for _ in range(25)))
        first=self.audit();self.assertEqual(first,self.fresh())
        entries=self.entries();owner=entries[10]['id']
        with server.connect(audit=False) as db:source_fixtures.patch_values(db,'entries',owner,((('words',1,'gloss'),'GEN'),))
        with patch.object(grammar,'audit_word_facts',wraps=grammar.audit_word_facts) as analyzed:current=self.audit()
        self.assertEqual(analyzed.call_count,1);self.assertEqual(current,self.fresh())
        server.init()
        with patch.object(grammar,'collect_audit_facts',side_effect=AssertionError('restart reread source')):
            self.assertEqual(self.audit(),current)
        for page in ('1','2','4'):
            for issue in ('all','unknown','boundary'):
                self.assertEqual(self.audit(page=page,issue=issue),self.fresh(page=page,issue=issue))

    def test_normal_positions_number_only_when_a_new_policy_needs_them(self):
        from corporium import derived_state
        tag=self.tag('NOM');self.seed('#pass([], (([a],[NOM]),([b],[NOM]),([c],[NOM])), [])')
        self.assertEqual(self.audit(),self.fresh())
        with server.connect(audit=False) as db,derived_state.store(db,'grammar-'+str(grammar_persistent.VERSION)+'-ordos-all') as pair:
            cache,_=pair
            self.assertEqual(cache.execute('SELECT count(*) FROM audit_word_rows WHERE event IS NULL').fetchone()[0],3)
        with server.connect(audit=False) as db:db.execute('DELETE FROM grammar_tags WHERE id=?',(tag['id'],))
        with patch.object(grammar,'collect_audit_facts',side_effect=AssertionError('policy reread word sources')):
            changed=self.audit()
        self.assertEqual(changed,self.fresh())
        self.assertEqual([row['word_number'] for row in changed['items']],[1,2,3])

    def test_unrequested_expanded_mode_is_updated_and_new_labels_are_discovered(self):
        self.seed('#pass([], (([a],[NOM]),([b],[plain])), [])')
        self.audit();self.audit(lower='true')
        owner=self.entries()[0]['id']
        with server.connect(audit=False) as db:source_fixtures.patch_values(db,'entries',owner,((('words',0,'gloss'),'PST'),))
        self.audit()
        self.assertEqual(self.audit(lower='true'),self.fresh(lower='true'))
        with patch.object(grammar,'collect_audit_facts',side_effect=AssertionError('new tag reread source')):
            self.tag('PST');current=self.audit()
        self.assertEqual(current,self.fresh())

    def test_pattern_totals_without_duplicate_postings_keep_counts_pages_delta_and_restart(self):
        self.seed('\n'.join('#pass([], (([a],[NOM]),([b],[NOM]),([c],[NOM])), [])' for _ in range(25)))
        tag=self.tag('NOM');self.tag('PL')
        current=self.audit();self.assertEqual(current,self.fresh())
        self.assertEqual(next(row['uses'] for row in current['tags'] if row['id']==tag['id']),75)
        for page in ('1','2'):
            self.assertEqual(self.audit(issue='usage',tag=tag['id'],page=page),
                             self.fresh(issue='usage',tag=tag['id'],page=page))
        owner=self.entries()[10]['id']
        with server.connect(audit=False) as db:
            source_fixtures.patch_values(db,'entries',owner,((('words',1,'gloss'),'PL'),))
        current=self.audit();self.assertEqual(current,self.fresh())
        self.assertEqual(next(row['uses'] for row in current['tags'] if row['id']==tag['id']),74)
        self.assertEqual(self.audit(lower='true'),self.fresh(lower='true'))
        server.init()
        with patch.object(grammar,'collect_audit_facts',side_effect=AssertionError('restart rebuilt word facts')):
            self.assertEqual(self.audit(),current)
        from corporium import derived_state
        with server.connect(audit=False) as db,derived_state.store(db,'grammar-'+str(grammar_persistent.VERSION)+'-ordos-all') as pair:
            cache,_=pair
            self.assertIsNone(cache.execute("SELECT 1 FROM sqlite_master WHERE name IN ('audit_set_patterns','audit_owner_patterns','audit_owner_pattern_rows')").fetchone())
            grammar_persistent._updated(cache,[('corpus',owner)])
            self.assertEqual(sum(row['n'] for row in cache.execute(grammar_persistent.OWNER_PATTERNS)),3)
            plan=[row[-1] for row in cache.execute('EXPLAIN QUERY PLAN '+grammar_persistent.OWNER_PATTERNS)]
            self.assertTrue(any('owner_key=?' in row for row in plan),plan)
            self.assertFalse(any('SCAN w' in row for row in plan),plan)
            plan=[row[-1] for row in cache.execute('EXPLAIN QUERY PLAN '+grammar_persistent.USAGE_OWNERS,(0,tag['id']))]
            for index in ('audit_content_pattern','audit_word_content'):
                self.assertTrue(any(index in row for row in plan),(index,plan))
            self.assertEqual(len(list(cache.execute(grammar_persistent.USAGE_OWNERS,(0,tag['id'])))),25)

    def test_uncommitted_source_and_rollback_cannot_poison_restart_cache(self):
        self.seed('#pass([], (([x],[NOM])), [])');expected=self.audit()
        owner=self.entries()[0]['id']
        with server.connect(audit=False) as db:
            db.execute('SAVEPOINT failed')
            source_fixtures.patch_values(db,'entries',owner,((('words',0,'gloss'),'PST'),))
            changed=grammar.audit(db,dict(language='ordos',reuse='1'))
            self.assertIn('PST',[r['symbol'] for r in changed['unknown']])
            db.execute('ROLLBACK TO failed');db.execute('RELEASE failed')
        server.init()
        self.assertEqual(self.audit(),expected)
        with server.connect(audit=False) as db:source_fixtures.patch_values(db,'entries',owner,((('words',0,'gloss'),'GEN'),))
        self.assertEqual(self.audit(),self.fresh())

    def test_typed_cold_keeps_word_numbers_and_structural_event_order(self):
        self.seed('\n'.join('#pass([], (([a-b],[NOM-PL]),([x],[PST]),([q],[NOM-GEN]),([z],[all])), [])' for _ in range(30)))
        owner=self.entries()[0]['id']
        with server.connect(audit=False) as db:
            source_fixtures.patch_values(db,'entries',owner,((('orphaned_morphology',),True),))
        for options in ({},{'lower':'true'},{'page':'2'},{'issue':'boundary'},{'issue':'pending'}):
            self.assertEqual(self.audit(**options),self.fresh(**options))
        with server.connect(audit=False) as db:
            db.execute('PRAGMA reverse_unordered_selects=ON')
            q=dict(language='ordos',source='corpus',page='2')
            self.assertEqual(grammar.audit(db,dict(q,reuse='1')),grammar.audit(db,dict(q,reuse='0')))

    def test_noncontiguous_source_positions_keep_canonical_numbering(self):
        self.seed('#pass([], (([a],[NOM]),([b-c],[GEN])), [])')
        with server.connect(audit=False) as db:
            db.execute("DELETE FROM sentence_word_rows WHERE kind='corpus' AND position=0")
        self.assertEqual(self.audit(),self.fresh())
        authored=dict(words=[dict(form='b-c',gloss='GEN')],_audit_bulk_owner='authored extension')
        self.assertEqual(list(grammar.audit_word_facts(authored,grammar.AuditAnalysisCache())),
                         list(grammar.audit_word_facts(dict(words=authored['words']),grammar.AuditAnalysisCache())))

    def test_typed_header_projection_matches_json_truth_without_loading_bindings(self):
        entry=self.seed('#pass([], (([home],[家])), [])')
        values=[None,False,True,0,1,-2,0.0,0.5,'','\x00','false',[],[None],{},dict(empty=None),float('nan'),float('inf')]
        with server.connect(audit=False) as db:
            for value in values:
                source_fixtures.patch_values(db,'entries',entry['id'],((('orphaned_morphology',),value),))
                reader=grammar_native.Cold(db,dict(language='ordos'))
                try:
                    body=reader.read('corpus',[entry['id']])[entry['id']]
                    self.assertEqual(bool(body.get('orphaned_morphology')),bool(value),repr(value))
                    if isinstance(value,float) and (value!=value or abs(value)==float('inf')):
                        self.assertIsNot(body.get('_audit_bulk_owner'),grammar_native.TOKEN)
                finally:reader.close()

    def test_cold_sql_cancel_rolls_back_cache_without_source_or_history_changes(self):
        self.seed('#pass([], (([a-b],[NOM-GEN])), [])')
        cancel=threading.Event();calls=0
        def interrupted(db,cache,*args,**kwargs):
            def tick():
                nonlocal calls
                calls+=1
                if calls==100:cancel.set()
                return 1
            cache.create_function('cancel_cold_probe',0,tick)
            cache.execute('WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n WHERE x<1000000) SELECT sum(cancel_cold_probe()) FROM n').fetchone()
        with server.connect(audit=False) as db:
            before=[tuple(r) for r in db.execute('SELECT id,body FROM entries_documents')]
            history=[tuple(r) for r in db.execute('SELECT * FROM undo_steps ORDER BY id')]
            token=long_tasks.CURRENT.set(dict(cancel=cancel))
            try:
                with patch.object(grammar_persistent,'_write_facts',interrupted):
                    with self.assertRaises(sqlite3.OperationalError):grammar.audit(db,dict(language='ordos',reuse='1'))
            finally:long_tasks.CURRENT.reset(token)
            self.assertLess(calls,1000000)
            self.assertEqual(before,[tuple(r) for r in db.execute('SELECT id,body FROM entries_documents')])
            self.assertEqual(history,[tuple(r) for r in db.execute('SELECT * FROM undo_steps ORDER BY id')])
        server.init()
        self.assertEqual(self.audit(),self.fresh())

    def test_readonly_source_without_covering_indexes_keeps_complete_checks(self):
        self.seed('#pass([], (([a-b],[NOM-GEN])), [])')
        from corporium import analysis_source_indexes
        with server.connect(audit=False) as db:
            for name,_ in analysis_source_indexes.INDEXES:db.execute('DROP INDEX IF EXISTS '+name)
        with closing(sqlite3.connect(server.DB.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            db.row_factory=sqlite3.Row
            self.assertEqual(grammar.audit(db,dict(language='ordos',reuse='1')),
                             grammar.audit(db,dict(language='ordos',reuse='0')))

    def test_cold_page_cache_restores_and_keeps_a_larger_caller_setting(self):
        self.seed('#pass([], (([a-b],[NOM-GEN])), [])')
        with server.connect(audit=False) as db:
            page_size=db.execute('PRAGMA page_size').fetchone()[0]
            large_pages=(524288*1024+page_size-1)//page_size
            for setting in (-8192,-524288,large_pages):
                db.execute('PRAGMA cache_size='+str(setting))
                reader=grammar_native.Cold(db,dict(language='ordos'))
                try:
                    actual=db.execute('PRAGMA cache_size').fetchone()[0]
                    self.assertEqual(actual,-393216 if setting==-8192 else setting)
                finally:reader.close()
                self.assertEqual(db.execute('PRAGMA cache_size').fetchone()[0],setting)
            db.execute('PRAGMA cache_size=-8192')
            with patch.object(grammar_native.Cold,'_scope',side_effect=ValueError('failed native scope')):
                with self.assertRaises(ValueError):grammar_native.Cold(db,dict(language='ordos'))
            self.assertEqual(db.execute('PRAGMA cache_size').fetchone()[0],-8192)

    def test_native_link_changes_and_missing_target_creation_need_no_dependency_copy(self):
        entry=self.seed();first=self.word()
        self.link(entry['words'][0]['unit_id'],first)
        second=self.word();self.audit()
        with server.connect(audit=False) as db:
            saved=dict(db.execute('SELECT * FROM lexemes WHERE id=?',(second['id'],)).fetchone())
            body=record_sources.read(db,'lexemes',second['id'])
            db.execute('DELETE FROM lexemes WHERE id=?',(second['id'],))
            db.execute('UPDATE lexical_links SET lexeme_id=?',(second['id'],))
        self.assertEqual(self.audit(),self.fresh())
        with server.connect(audit=False) as db:
            saved.pop('id')
            allowed=record_sources.ATTRIBUTES['lexemes']|{'revision'}
            record_sources.write(db,'lexemes',second['id'],body,
                                 columns={k:v for k,v in saved.items() if k in allowed},insert=True)
            for key,value in saved.items():
                if key not in allowed and key!='body':db.execute('UPDATE lexemes SET '+key+'=? WHERE id=?',(value,second['id']))
        with patch.object(grammar,'audit_word_facts',wraps=grammar.audit_word_facts) as called:
            current=self.audit()
        self.assertEqual(called.call_count,1)
        self.assertEqual(current,self.fresh())
        with server.connect(audit=False) as db:db.execute('DELETE FROM lexical_links')
        with patch.object(grammar,'audit_word_facts',wraps=grammar.audit_word_facts) as called:
            current=self.audit()
        self.assertEqual(called.call_count,1)
        self.assertEqual(current,self.fresh())

    def test_large_uncertain_scope_preserves_inactive_links_and_first_row_order(self):
        self.seed('\n'.join('#pass([], (([home-n],[家-GEN]),([go],[去])), [])' for _ in range(3)))
        entries=self.entries();target=self.word()
        for entry in entries:self.link(entry['words'][0]['unit_id'],target)
        self.link(entries[0]['words'][0]['morphemes'][0]['unit_id'],target)
        owners={entry['id'] for entry in entries[:2]}|{'absent-'+str(i) for i in range(2000)}
        with server.connect(audit=False) as db:
            db.execute('UPDATE corpus_units SET active=0 WHERE id=?',(entries[0]['words'][0]['unit_id'],))
            expected=list(db.execute('''SELECT u.entry_id,min(l.rowid) n FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id
              WHERE l.lexeme_id=? AND u.entry_id IN (?,?) GROUP BY u.entry_id ORDER BY n''',
                                    (target['id'],entries[0]['id'],entries[1]['id'])))
            self.assertEqual(len(expected),2)
            reader=grammar_native.Cold(db,dict(language='ordos'))
            try:
                actual=reader.uncertain({target['id']},owners)
                self.assertEqual([tuple(r) for r in actual],[tuple(r) for r in expected])
                self.assertEqual(reader.uncertain({'missing-target'},owners),[])
            finally:reader.close()

    def test_typed_relationship_findings_keep_prefix_word_and_annotation_order(self):
        import test_component_links
        entry,target=test_component_links.ComponentLinkTests.fixture(self)
        self.assertEqual(test_component_links.ComponentLinkTests.link(self,entry,target)[0],200)
        target=self.call('/api/lexeme?id='+target['id'])[1]
        code,result=self.call('/api/morpheme-assign',dict(lexeme_id=target['id'],lexeme_revision=target['revision'],
            components=[dict(analysis_id='a',component_id='c',revision=0)],create=dict(form='home',body=dict(gloss='家'))))
        self.assertEqual(code,200,result)
        with server.connect(audit=False) as db:
            source_fixtures.patch_values(db,'entries',entry['id'],((('orphaned_morphology',),True),))
            db.execute("INSERT INTO annotation_layers(id,language_id,name,font) VALUES('audit-layer','ordos','Manual','Junicode')")
            db.executemany('INSERT INTO annotation_cells(id,owner_kind,record_id,unit_id,layer_id,value) VALUES(?,\'corpus\',?,?,\'audit-layer\',?)',
                           (('audit-cell-'+str(i),entry['id'],'missing-'+str(i),'manual-'+str(i)) for i in range(2)))
        actual=self.audit();self.assertEqual(actual,self.fresh())
        self.assertIn('关联词条的原语素组分已删除',[item['message'] for item in actual['items']])
        self.assertEqual(actual['counts']['annotation'],2)
        with server.connect(audit=False) as db:
            source_fixtures.patch_values(db,'entries',entry['id'],((('reduplications',),[]),))
        # A fresh scope with the conservative complete-word fallback has the
        # same event offsets, including findings after the direct relation.
        self.assertEqual(self.audit(source='corpus'),self.fresh(source='corpus'))


class NativeReferenceAuditTests(unittest.TestCase):
    for name in ('setUp','tearDown','api','call','example','word','link','detail'):
        locals()[name]=getattr(test_gloss_inheritance.GlossInheritanceTests,name)

    def check(self,**options):
        with server.connect(audit=False) as db:
            q=dict(language='ordos',**options)
            self.assertEqual(grammar.audit(db,dict(q,reuse='1')),grammar.audit(db,dict(q,reuse='0')))

    def test_cold_whole_word_and_morpheme_references_use_full_review(self):
        example=self.example([('home-n','家-GEN'),('x','NOM-GEN')])
        whole=self.word('home-n',['家-GEN']);child=self.word('n',['GEN'])
        self.link(example,whole,'@word',kind='independent')
        self.link(example,child,'1:host',kind='independent')
        self.check()
        with server.connect(audit=False) as db:
            db.execute("UPDATE independent_links SET ref_unit_form='stale' WHERE unit_key='1:host'")
        # A distinct scope forces another true cold build of the changed ref.
        self.check(source='independent')
        self.check(source='independent',issue='pending')


class GrammarWordsetTests(unittest.TestCase):
    def test_raw_recipe_frame_has_separate_domain_and_checks_full_rows_on_digest_hit(self):
        from array import array
        with closing(sqlite3.connect(':memory:')) as db:
            grammar_persistent.initialize(db)
            grammar_wordsets.initialize(db)  # The legacy helper remains independently readable.
            db.execute("INSERT INTO audit_patterns VALUES(1,'pattern')")
            db.execute("INSERT INTO audit_contents(id,form,gloss,pattern) VALUES(1,'a','NOM',1)")
            store=grammar_wordsets.Store(db,bulk=True);store.limit=0
            words=[(0,1,1,1,0,0,17)];frame=array('q',[1,17]).tobytes()
            raw_id=store.intern(words,_raw_frame=frame)
            expanded_id=store.intern(words)
            self.assertNotEqual(raw_id,expanded_id)
            self.assertEqual(store.intern(words,_raw_frame=frame),raw_id)
            store.flush()
            self.assertEqual(store.intern(words,_raw_frame=frame),raw_id)
            digest=db.execute('SELECT digest FROM audit_wordsets WHERE id=?',(raw_id,)).fetchone()[0]
            class Collision:
                def digest(self):return digest
            with patch.object(grammar_wordsets,'sha256',return_value=Collision()):
                with self.assertRaises(ValueError):
                    store.intern([(0,1,None,1,0,0,18)],_raw_frame=array('q',[1,18]).tobytes())
            with self.assertRaises(ValueError):grammar_wordsets.Store(db).intern(words,_raw_frame=frame)

    def test_plain_native_fast_case_keeps_complete_analyzer_facts(self):
        forms=['a','家','a.b','  a  ','  ','\t\n','\u00a0','...','?','。','«»','😀','','a-b','a#','a<n>','#sup[2]',r'a\?',
               '-a','a-','-','a--b','a=b','a+b','a~b','家-人',' a=b+c ','a-<b>','a-[b]',
               '#','##',r'\#','+','=','~','--','-=']
        labels=['NOM','1SG.nom',' house. ','','  ','\u00a0','、','A-B','x<y>','#sup[2]','quote["x"]',
                '-NOM','NOM-','-','A--B','A=B','A+B','A~B','a-b-c',' A=B+C ',' A - B ','+','=','~','--','-=']
        cache=grammar.AuditAnalysisCache()
        for form in forms:
            for gloss in labels:
                for punct in (False,True):
                    word=dict(form=form,gloss=gloss,punctuation=punct,punctuation_form=form,morph_groups=[])
                    self.assertEqual(grammar_native.word_fact(word,cache),cache.fact(word),(form,gloss,punct))
                    word['punctuation_form']=form+'x'
                    self.assertEqual(grammar_native.word_fact(word,cache),cache.fact(word),(form,gloss,punct))
        for form,gloss in (('a','NOM'),('a-b','NOM-GEN'),('a~b','NOM~GEN'),('a<n>','NOM<GEN>')):
            for legacy in (None,False,True):
                for confirmation in (None,False,dict(form=form,gloss=gloss)):
                    for groups in ([],None,False,{},[dict(id='g',type='root',members=['0:host'],snapshot=dict(form=form,gloss=gloss),gloss='GEN')]):
                        word=dict(form=form,gloss=gloss)
                        if legacy is not None:word['_legacy_tilde']=legacy
                        if confirmation is not None:word['infix_confirmation']=confirmation
                        word['morph_groups']=groups
                        oracle=grammar.AuditAnalysisCache();actual=grammar.AuditAnalysisCache()
                        try:expected=oracle.fact(word)
                        except (TypeError,ValueError,KeyError) as error:
                            with self.assertRaises(type(error)):grammar_native.word_fact(word,actual)
                        else:self.assertEqual(grammar_native.word_fact(word,actual),expected,word)
        for extra in (dict(display_gloss='shown'),dict(kind='infix')):
            for form,gloss in (('a','NOM'),('a-b','GEN'),('a-b','GEN-NOM')):
                word=dict(extra,form=form,gloss=gloss)
                self.assertEqual(grammar_native.word_fact(word,grammar.AuditAnalysisCache()),
                                 grammar.AuditAnalysisCache().fact(word))

    def test_bulk_pending_identity_survives_memo_eviction_and_collision(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.row_factory=sqlite3.Row;grammar_persistent.initialize(db)
            grammar_wordsets.initialize(db)
            db.execute("INSERT INTO audit_patterns VALUES(1,'pattern')")
            db.execute("INSERT INTO audit_contents(id,form,gloss,pattern) VALUES(1,'a','NOM',1)")
            store=grammar_wordsets.Store(db,bulk=True);store.limit=0
            words=[(0,1,1,1,0,0,0)];ws=store.intern(words)
            self.assertFalse(db.execute('SELECT 1 FROM audit_wordsets').fetchone())
            self.assertEqual(ws,store.intern(words))
            digest=next(iter(store.headers))
            class Collision:
                def digest(self):return digest
            with patch.object(grammar_wordsets,'sha256',return_value=Collision()):
                with self.assertRaises(ValueError):store.intern([(0,1,None,1,0,0,0)])
            store.flush()
            self.assertEqual(ws,store.intern(words))
            null_id=store.intern([(0,1,None,1,0,0,0)])
            zero_id=store.intern([(0,1,0,1,0,0,0)])
            self.assertNotEqual(null_id,zero_id)
            store.flush()

    def test_exact_identity_collision_and_shared_set_reclamation(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.row_factory=sqlite3.Row;grammar_persistent.initialize(db)
            grammar_wordsets.initialize(db)
            db.execute("INSERT INTO audit_patterns VALUES(1,'pattern')")
            db.execute("INSERT INTO audit_contents(id,form,gloss,pattern) VALUES(1,'a','NOM',1)")
            db.execute("INSERT INTO audit_owners(kind,id,owner_key) VALUES('corpus','one',1),('corpus','two',2)")
            store=grammar_wordsets.Store(db);words=[(0,1,1,1,0,0,0)]
            ws=store.intern(words);self.assertEqual(ws,store.intern(words))
            db.executemany('INSERT INTO audit_owner_wordsets VALUES(?,?,0)',[(1,ws),(2,ws)])
            digest=db.execute('SELECT digest FROM audit_wordsets WHERE id=?',(ws,)).fetchone()[0]
            class Collision:
                def digest(self):return digest
            with patch.object(grammar_wordsets,'sha256',return_value=Collision()):
                with self.assertRaises(ValueError):grammar_wordsets.Store(db).intern([(0,1,None,1,0,0,0)])
            grammar_persistent._updated(db,[('corpus','one')]);grammar_wordsets.forget(db);grammar_wordsets.reclaim(db);grammar_persistent._reclaim(db)
            self.assertTrue(db.execute('SELECT 1 FROM audit_wordsets WHERE id=?',(ws,)).fetchone())
            grammar_persistent._updated(db,[('corpus','two')]);grammar_wordsets.forget(db);grammar_wordsets.reclaim(db);grammar_persistent._reclaim(db)
            self.assertFalse(db.execute('SELECT 1 FROM audit_wordsets').fetchone())
            self.assertFalse(db.execute('SELECT 1 FROM audit_contents').fetchone())
