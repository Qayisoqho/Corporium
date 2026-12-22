"""Bulk source preparation keeps the complete inheritance and undo rules."""
from unittest.mock import patch
import unittest

from corporium import gloss_inheritance
from corporium import auto_link_update
from corporium import server
import test_sentence_dictionary as fixture


class AssociationBatchSourceTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','entry','undo'):
        locals()[name]=getattr(fixture.SentenceDictionaryTests,name)

    def owners(self):
        self.entry('a','A');self.entry('b','B')
        return [self.source('corpus',[('a','A'),('b','B'),('unique'+str(i),'U'+str(i))]) for i in range(5)]

    def content(self,owners):
        from corporium import record_sources
        with server.connect(audit=False) as db:
            return [gloss_inheritance.load(db,'corpus',owner['id'],record_sources.read(db,'entries',owner['id']),
                        metadata=False,lightweight=True) for owner in owners]

    def test_batched_full_reconciler_matches_one_owner_reads_and_roundtrips(self):
        owners=self.owners();before=self.content(owners)
        # Force the complete path, including meanings and binding writes; the
        # test must not pass by taking the ordinary append shortcut instead.
        with patch.object(gloss_inheritance,'bind_appended_words',return_value=set()):
            with patch.object(gloss_inheritance,'BULK_RECONCILE_MIN',10**9):
                plan=self.api('lexeme-auto-preview?language=ordos&reuse_preview=1')
                self.api('lexeme-auto-link',dict(token=plan['token'],reuse_preview=True))
            expected=self.content(owners);self.undo();self.assertEqual(self.content(owners),before)
            with patch.object(gloss_inheritance,'BULK_RECONCILE_MIN',0):
                plan=self.api('lexeme-auto-preview?language=ordos&reuse_preview=1')
                self.api('lexeme-auto-link',dict(token=plan['token'],reuse_preview=True))
            actual=self.content(owners)
            # Render-only source stamps and generated relationship IDs differ
            # between two legitimate saves; the complete research body agrees.
            def research(values):
                import copy
                values=copy.deepcopy(values)
                for value in values:
                    value.pop('gloss_revision',None);value.pop('_gloss_active_bindings',None)
                    for word in value['words']:word.pop('gloss_sources',None)
                return values
            self.assertEqual(research(actual),research(expected))
            self.undo();self.assertEqual(self.content(owners),before)
            self.undo(True);self.assertEqual(research(self.content(owners)),research(actual))

    def test_error_during_batched_reconciliation_rolls_back_sources_and_history(self):
        owners=self.owners();before=self.content(owners);state=self.api('undo-state')
        plan=self.api('lexeme-auto-preview?language=ordos&reuse_preview=1')
        original=gloss_inheritance.reconcile_owner;seen=0
        def fail(*args,**kwargs):
            nonlocal seen
            seen+=1
            if seen==2:raise ValueError('cancelled full reconciliation')
            return original(*args,**kwargs)
        with patch.object(gloss_inheritance,'bind_appended_words',return_value=set()), \
             patch.object(gloss_inheritance,'BULK_RECONCILE_MIN',0), \
             patch.object(gloss_inheritance,'reconcile_owner',side_effect=fail):
            status,error=self.call('/api/lexeme-auto-link',dict(token=plan['token'],reuse_preview=True))
        self.assertEqual(status,400);self.assertIn('cancelled',str(error))
        self.assertEqual(self.content(owners),before)
        self.assertEqual(self.api('undo-state'),state)
        with server.connect(audit=False) as db:
            self.assertFalse(db.execute('SELECT 1 FROM lexical_links LIMIT 1').fetchone())
            self.assertFalse(db.execute('SELECT 1 FROM derived_pending_changes LIMIT 1').fetchone())

    def test_multirow_insert_keeps_triggers_history_and_failed_statement_rollback(self):
        self.entry('a','A');owner=self.source('corpus',[('a','A')]*80)
        before=self.content([owner]);state=self.api('undo-state')
        plan=self.api('lexeme-auto-preview?language=ordos&reuse_preview=1')
        import sqlite3
        with patch.object(auto_link_update,'uuid') as ids:
            ids.uuid4.return_value='duplicate-test-link'
            with self.assertRaises(sqlite3.IntegrityError):
                self.call('/api/lexeme-auto-link',dict(token=plan['token'],reuse_preview=True))
        self.assertEqual(self.content([owner]),before);self.assertEqual(self.api('undo-state'),state)
        with server.connect(audit=False) as db:
            self.assertFalse(db.execute('SELECT 1 FROM lexical_links LIMIT 1').fetchone())
            self.assertFalse(db.execute('SELECT 1 FROM read_view_association_batch LIMIT 1').fetchone())
        plan=self.api('lexeme-auto-preview?language=ordos&reuse_preview=1')
        self.assertEqual(self.api('lexeme-auto-link',dict(token=plan['token'],reuse_preview=True))['count'],80)
        after=self.content([owner]);self.undo();self.assertEqual(self.content([owner]),before)
        self.undo(True);self.assertEqual(self.content([owner]),after)
