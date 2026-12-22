"""Scope, stable fields and request isolation regressions."""
import copy
import json
from pathlib import Path
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from corporium import corpus_statistics
from corporium import dictionary_rows
from corporium import desktop
from corporium import server
from corporium import statistics_facts
from corporium import operations
from corporium import backup_policy
from corporium import word_analysis_memory
from test_sentence_dictionary import SentenceDictionaryTests as Fixture


class ArchitectureTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','args','entry','complete','undo'):
        locals()[name]=getattr(Fixture,name)

    def test_small_statistics_scope_leaves_other_texts_queued(self):
        a=self.source('corpus',[('alpha','A')]);b=self.source('corpus',[('beta','B')])
        with server.connect(audit=False) as db:
            tid=db.execute('SELECT text_id FROM entries WHERE id=?',(a['id'],)).fetchone()[0]
            scope=corpus_statistics.normalize(dict(mode='texts',text_ids=[tid]))
            actual=corpus_statistics.calculate(db,'ordos',scope)
            self.assertEqual([r[0] for r in db.execute('SELECT id FROM statistics_record_facts')],[a['id']])
            self.assertTrue(db.execute('SELECT 1 FROM statistics_fact_dirty WHERE id=?',(b['id'],)).fetchone())
            with patch.object(statistics_facts,'ready',return_value=False):
                self.assertEqual(actual,corpus_statistics.calculate(db,'ordos',scope))

    def test_startup_reuses_owner_queue_and_recovers_missing_triggers(self):
        src=self.source('corpus',[('alpha','A')])
        with server.connect(audit=False) as db:word_analysis_memory.refresh(db)
        with server.connect(audit=False) as db:
            statements=[];db.set_trace_callback(statements.append)
            word_analysis_memory.initialize(db)
            self.assertFalse(any('INSERT OR IGNORE INTO word_analysis_dirty SELECT' in s for s in statements))
            db.execute('DROP TRIGGER word_memory_entries_UPDATE')
            db.execute('DELETE FROM word_analysis_owners');db.execute('DELETE FROM word_analysis_index')
            word_analysis_memory.initialize(db)
            self.assertTrue(db.execute('SELECT 1 FROM word_analysis_dirty WHERE owner_id=?',(src['id'],)).fetchone())

    def test_word_memory_prepares_requested_forms_and_retires_old_spelling(self):
        a=self.source('corpus',[('alpha','A')]);b=self.source('corpus',[('beta','B')])
        with server.connect(audit=False) as db:
            word_analysis_memory.refresh(db,'ordos',{'alpha'})
            self.assertEqual([r[0] for r in db.execute('SELECT owner_id FROM word_analysis_owners')],[a['id']])
            self.assertTrue(db.execute('SELECT 1 FROM word_analysis_dirty WHERE owner_id=?',(b['id'],)).fetchone())
            body=server.record_sources.read(db,'entries',a['id']);body['words'][0]['form']='changed'
            server.record_sources.write(db,'entries',a['id'],body)
            word_analysis_memory.refresh(db,'ordos',{'alpha'})
            self.assertFalse(db.execute("SELECT 1 FROM word_analysis_index WHERE form_key='alpha'").fetchone())

    def test_stable_field_nodes_survive_insertion_and_roundtrip(self):
        item=self.entry('alpha','A');rid=item['id']
        with server.connect(audit=False) as db:
            old=dictionary_rows.raw_bodies(db,'lexeme',[rid])[rid]
            body=copy.deepcopy(old)
            body['variants']=[dict(id='variant-'+str(i),form='v'+str(i),notes='note'+str(i)) for i in range(30)]
            dictionary_rows.write(db,'lexeme',rid,body)
        with server.connect(audit=False) as db:
            old_rows=dictionary_rows._read_nodes(db,'lexeme',[rid])[rid]
            changed=copy.deepcopy(body);changed['variants'].insert(0,dict(id='new',form='new',notes='new'))
            nodes=dictionary_rows._stable_nodes(changed,old_rows)
            rows=[dict(node=i,parent=n[0],slot=n[1],value_type=n[2],value=n[3]) for i,n in nodes.items()]
            self.assertEqual(dictionary_rows._decode(rows),changed)
            previous={r['node']:tuple(r[k] for k in ('parent','slot','value_type','value')) for r in old_rows}
            self.assertLess(sum(previous.get(i)!=v for i,v in nodes.items()),40)
            dictionary_rows.write(db,'lexeme',rid,changed)
            self.assertEqual(dictionary_rows.raw_bodies(db,'lexeme',[rid])[rid],changed)
            dictionary_rows.write(db,'lexeme',rid,body)
            self.assertEqual(dictionary_rows.raw_bodies(db,'lexeme',[rid])[rid],body)

    def test_usage_order_and_new_multipart_children_follow_slots(self):
        from corporium import auto_match_sources
        from corporium import dictionary_option_catalog
        rid=self.entry('unmatched','meaning')['id']
        with server.connect(audit=False) as db:
            body=dictionary_rows.raw_bodies(db,'lexeme',[rid])[rid]
            original=body['usages'][0]['id']
            body['variants']=[dict(id='v',form='unmatched-variant',form_parts=[],notes='after empty array')]
            body['orthographies']=[dict(id='old-writing',label='Old',text='old')]
            dictionary_rows.write(db,'lexeme',rid,body)
            body['usages'].insert(0,dict(id='new-first',pos='new',senses=[]))
            body['orthographies'].insert(0,dict(id='new-writing',label='New',text='new'))
            body['variants'][0]['form_parts']=[dict(text='part',left='',right='')]
            dictionary_rows.write(db,'lexeme',rid,body)
            self.assertEqual([r['usage_id'] for r in dictionary_rows.usage_fields(db,'lexeme',[rid])],['new-first',original])
            keys={'corpus':{'ordos':{'part'}}}
            self.assertEqual([r['id'] for r in auto_match_sources.catalog(db,keys,lambda form:form,narrow=False)],[rid])
            partial=auto_match_sources.matching_bodies(db,[dict(id=rid,target_kind='lexeme')])[rid]
            self.assertEqual([u['id'] for u in partial['usages']],['new-first',original])
            self.assertEqual(partial['variants'][0]['form_parts'],body['variants'][0]['form_parts'])
            shape=list(dictionary_option_catalog._shapes(db,'lexeme',[rid],False))[0][1]
            self.assertEqual([r['label'] for r in dictionary_option_catalog._body(shape)['orthographies']],['New','Old'])

    def test_bundled_scripts_do_not_open_project_database(self):
        for path in ('/view-lifecycle.js','/render-ready.js','/timeline.js','/font-stack.css'):
            with patch.object(server,'connect',side_effect=AssertionError('static resource opened project')):
                self.assertEqual(self.call(path)[0],200)

    def test_failed_snapshot_prevents_deletion(self):
        src=self.source('corpus',[('alpha','A')])
        with server.connect(audit=False) as db:
            target=dict(db.execute('SELECT id,text_id,revision FROM entries WHERE id=?',(src['id'],)).fetchone(),confirmed=True)
            with patch.object(backup_policy,'sqlite_snapshot',side_effect=OSError('disk full')):
                with self.assertRaises(OSError):operations.organize(db,'delete-entry',target,Path(self.temp.name)/'backups')
            self.assertTrue(db.execute('SELECT 1 FROM entries WHERE id=?',(src['id'],)).fetchone())

    def test_snapshot_fallback_preserves_earlier_uncommitted_edits(self):
        src=self.source('corpus',[('alpha','A')])
        with server.connect(audit=False) as db:
            target=dict(db.execute('SELECT id,text_id,revision FROM entries WHERE id=?',(src['id'],)).fetchone(),confirmed=True)
            db.execute('UPDATE texts SET title=? WHERE id=?',('uncommitted',target['text_id']))
            folder=Path(self.temp.name)/'backups'
            result=operations.organize(db,'delete-entry',target,folder)
            self.assertTrue(result['backup'].endswith('.json'))
            data=json.loads((folder/result['backup']).read_text(encoding='utf8'))
            self.assertEqual(data['texts'][0]['title'],'uncommitted')
            self.assertEqual(data['entries'][0]['id'],src['id'])
            db.rollback()

    def test_sqlite_operation_snapshot_restores_undo_and_redo(self):
        from corporium import restore_backup
        src=self.source('corpus',[('alpha','A')])
        with server.connect(audit=False) as db:
            target=dict(db.execute('SELECT id,text_id,revision FROM entries WHERE id=?',(src['id'],)).fetchone(),confirmed=True)
            history=[tuple(r) for r in db.execute('SELECT id,changes FROM undo_steps ORDER BY id')]
        result=self.api('delete-entry',target)
        self.assertTrue(result['backup'].endswith('.sqlite3'))
        restored=Path(self.temp.name)/'restore-undo.sqlite3'
        restore_backup.restore(Path(self.temp.name)/'backups'/result['backup'],restored)
        original=server.DB
        try:
            server.DB=restored
            with server.connect(audit=False) as db:
                self.assertEqual([tuple(r) for r in db.execute('SELECT id,changes FROM undo_steps ORDER BY id')],history)
            self.undo()
            with server.connect(audit=False) as db:self.assertFalse(db.execute('SELECT 1 FROM entries').fetchone())
            self.undo(True)
            with server.connect(audit=False) as db:self.assertTrue(db.execute('SELECT 1 FROM entries WHERE id=?',(src['id'],)).fetchone())
        finally:server.DB=original


del Fixture  # Do not collect the imported fixture class a second time.


class RequestIsolationTests(unittest.TestCase):
    def test_static_resource_does_not_wait_for_project_writer(self):
        handler=object.__new__(desktop.make_handler(SimpleNamespace(current=True),'token'))
        handler.path='/view-lifecycle.js';handler.authenticated=lambda:True
        done=threading.Event();result=[]
        handler.send=lambda data,**kw:(result.append(data),done.set())
        with desktop.LOCK:
            worker=threading.Thread(target=handler.do_GET);worker.start()
            self.assertTrue(done.wait(1),'static request waited for project lock')
        worker.join();self.assertTrue(result)

    def test_response_bytes_leave_lock_only_after_transaction(self):
        handler=object.__new__(desktop.make_handler(SimpleNamespace(),'token'))
        with patch.object(server.Handler,'send_bytes') as send:
            with handler.project_request():
                self.assertTrue(desktop.LOCK._is_owned())
                handler.send_bytes(b'payload',200,'application/json')
                send.assert_not_called()
            send.assert_called_once_with(b'payload',200,'application/json')
            self.assertFalse(desktop.LOCK._is_owned())

    def test_small_reads_keep_immediate_delivery_large_reads_release_lock(self):
        handler=object.__new__(desktop.make_handler(SimpleNamespace(),'token'))
        with patch.object(server.Handler,'send_bytes') as send:
            with handler.project_request(defer_small=False):
                handler.send_bytes(b'small',200,'application/json')
                send.assert_called_once_with(b'small',200,'application/json')
                handler.send_bytes(b'x'*(64*1024+1),200,'application/json')
                self.assertEqual(send.call_count,1)
            self.assertEqual(send.call_count,2)
