"""Durable previews retain negative dependencies, ordering and source guards."""
from unittest.mock import patch
import unittest

from corporium import auto_persistent
from corporium import auto_preview_store
from corporium import lexicon
from corporium import server
import source_fixtures
import test_sentence_dictionary as fixture


class PersistentAutoTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','entry','undo'):
        locals()[name]=getattr(fixture.SentenceDictionaryTests,name)

    def durable(self):
        with server.connect(audit=False) as db:
            with patch.object(auto_preview_store,'THRESHOLD',0):result=auto_persistent.plan(db,'ordos',('', '-=.', 'edges'),prepare_index=True)
            self.assertIsNotNone(result)
            self.assertIsInstance(result['matches'],auto_persistent.PersistentMatches)
            return result

    def compare(self):
        result=self.durable()
        with server.connect(audit=False) as db:expected=lexicon.auto_link_plan(db,'ordos',_persistent=False)
        for field in ('matches','ambiguous','suggestions','already_linked','multipart_warnings'):
            actual=list(result[field]) if field=='matches' else result.get(field,[])
            self.assertEqual(actual,expected.get(field,[]),field)
        return result

    def test_negative_keys_find_new_target_and_then_new_ambiguity_after_restart(self):
        self.source('corpus',[('new','ROOT')]);self.source('independent',[('new','ROOT')])
        self.assertEqual(len(self.compare()['matches']),0)
        self.entry('new','ROOT')
        self.assertEqual(len(self.compare()['matches']),2)
        confirmation=self.api('homonym-preview?form=new&language=ordos')['token']
        self.api('lexeme-save',dict(headword='new',body=dict(usages=[dict(senses=[dict(short_gloss='ROOT')])]),homonym_confirmation=confirmation))
        result=self.compare();self.assertEqual(len(result['matches']),0);self.assertEqual(len(result['ambiguous']),2)
        server.init()
        original=lexicon.auto_link_plan
        def no_rebuild(*args,**kwargs):
            if kwargs.get('_collect_owners'):raise AssertionError('restart rebuilt owner matching')
            return original(*args,**kwargs)
        with patch.object(lexicon,'auto_link_plan',side_effect=no_rebuild):restarted=self.durable()
        self.assertEqual(restarted['ambiguous'],result['ambiguous'])

    def test_delta_only_matches_changed_owner_and_undo_restores_complete_plan(self):
        self.entry('a','A');self.entry('b','B')
        sources=[self.source('corpus',[('a','A'),('unique'+str(i),'UNIQUE')]) for i in range(8)]
        self.compare();owner=sources[3]['id']
        with server.connect(audit=False) as db:source_fixtures.patch_values(db,'entries',owner,((('words',0,'form'),'b'),(('words',0,'gloss'),'B')))
        original=lexicon.auto_link_plan;seen=[]
        def trace(*args,**kwargs):
            if kwargs.get('_collect_owners'):seen.append(kwargs['_owners'])
            return original(*args,**kwargs)
        with patch.object(lexicon,'auto_link_plan',side_effect=trace):self.compare()
        self.assertEqual(seen,[{('corpus',owner)}])
        reviewed=self.durable()
        result=self.api('lexeme-auto-link',dict(token=reviewed['token'],reuse_preview=True))
        self.assertEqual(result['count'],8)
        self.assertEqual(self.compare()['already_linked'],8)
        self.undo();self.assertEqual(len(self.compare()['matches']),8)
        self.undo(True);self.assertEqual(self.compare()['already_linked'],8)

    def test_independent_deletion_keeps_previous_review_numbers_immutable(self):
        self.entry('a','A')
        sources=[self.source('independent',[('a','A')]) for _ in range(4)]
        first=self.compare();old=list(first['matches'])
        with server.connect(audit=False) as db:db.execute('DELETE FROM dictionary_examples WHERE id=?',(sources[0]['id'],))
        current=self.compare()
        self.assertEqual([r['sentence_position'] for r in current['matches']],[1,2,3])
        self.assertEqual(list(first['matches']),old)

    def test_multi_owner_multipart_and_rollback_keep_reference_matcher_results(self):
        self.entry('a','A');self.entry('b','B');self.entry('a-b','A-B',form_parts=['a-','-b'])
        sources=[self.source(kind,[('a-b','A-B'),('a','A'),('b','B')]) for kind in ('corpus','independent','corpus')]
        self.compare();owner=sources[0]['id']
        with server.connect(audit=False) as db:
            db.execute('SAVEPOINT cancelled')
            source_fixtures.patch_values(db,'entries',owner,((('words',0,'gloss'),'changed'),))
            value=auto_persistent.plan(db,'ordos',('', '-=.', 'edges'),prepare_index=True)
            self.assertIsNone(value)
            db.execute('ROLLBACK TO cancelled');db.execute('RELEASE cancelled')
        server.init();self.compare()

    def test_reclaimed_generations_reject_instead_of_returning_partial_reviews(self):
        self.entry('a','A');self.entry('b','B');src=self.source('independent',[('a','A')])
        old=self.compare()
        for i in range(5):
            with server.connect(audit=False) as db:source_fixtures.patch_values(db,'dictionary_examples',src['id'],((('words',0,'form'),'b' if i%2==0 else 'a'),(('words',0,'gloss'),'B' if i%2==0 else 'A')))
            self.compare()
        with self.assertRaises(ValueError):list(old['matches'])

    def test_new_discontinuous_target_invalidates_previously_negative_atoms(self):
        for kind in ('corpus','independent'):self.source(kind,[('a-x-b','CIRC-ROOT-CIRC')])
        self.compare()
        self.entry('a…b','CIRC',form_parts=['a-','-b'])
        result=self.compare()
        self.assertEqual(len([r for r in result['suggestions'] if r.get('multipart_group')]),2)

    def test_direct_writer_never_spools_and_failed_generation_keeps_old_rows(self):
        self.entry('a','A');src=self.source('independent',[('a','A')]*25)
        with patch.object(auto_preview_store.Matches,'__init__',side_effect=AssertionError('temporary review spool')):
            first=self.compare()
        old=list(first['matches'])
        with server.connect(audit=False) as db:
            source_fixtures.patch_values(db,'dictionary_examples',src['id'],((('words',0,'gloss'),'changed'),))
        append=auto_persistent.DirectMatches.append
        def fail(sink,*args,**kwargs):
            append(sink,*args,**kwargs);sink.flush()
            raise RuntimeError('cancelled unpublished review')
        with patch.object(auto_persistent.DirectMatches,'append',fail):
            with self.assertRaisesRegex(RuntimeError,'cancelled unpublished'):
                self.durable()
        self.assertEqual(list(first['matches']),old)
        current=self.compare();self.assertEqual(len(current['matches']),24)
        self.assertEqual(list(first['matches']),old)

    def test_committed_source_is_checked_before_native_writer_excludes_observers(self):
        import sqlite3
        from pathlib import Path
        self.entry('a','A');self.source('corpus',[('a','A')])
        connect=sqlite3.connect;prepare=auto_persistent._index;written=[False]
        source=Path(server.DB).resolve().as_uri()+'?mode=ro'
        def observe(path,*args,**kwargs):
            if str(path)==source and written[0]:raise sqlite3.OperationalError('database is locked')
            return connect(path,*args,**kwargs)
        def write(*args,**kwargs):
            result=prepare(*args,**kwargs);written[0]=True;return result
        with patch.object(sqlite3,'connect',side_effect=observe),patch.object(auto_persistent,'_index',side_effect=write):
            result=self.durable()
        self.assertEqual(len(result['matches']),1)
