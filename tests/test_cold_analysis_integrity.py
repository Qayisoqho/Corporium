"""Building and reusing analysis projections must not rewrite research/history."""
import hashlib
import unittest

from corporium import analysis_workspace
from corporium import auto_persistent
from corporium import grammar
from corporium import journal
from corporium import server
import test_sentence_dictionary as fixture
import test_save_validation as validation_fixture


class ColdAnalysisIntegrityTests(unittest.TestCase):
    for name in ('setUp', 'tearDown', 'call', 'api', 'source', 'entry'):
        locals()[name] = getattr(fixture.SentenceDictionaryTests, name)

    def source_state(self):
        native = ('sentence_text_rows', 'sentence_word_rows', 'dictionary_value_rows',
                  'word_value_nodes', 'word_value_edges', 'word_value_profiles',
                  'independent_link_fragments', 'independent_link_ref_values',
                  'independent_override_values', 'independent_override_parts',
                  'undo_steps', 'undo_settings')
        result = {}
        with server.connect(audit=False) as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table in sorted(set(journal.TABLES + native) & tables):
                rows = sorted(repr(tuple(row)) for row in db.execute('SELECT * FROM "' + table + '"'))
                result[table] = hashlib.sha256('\n'.join(rows).encode()).hexdigest()
        return result

    def run_all(self):
        with server.connect(audit=False) as db:
            stats = analysis_workspace.run(db, 'ordos', dict(query=dict(kind='counts', scope=dict(mode='language'))))
        with server.connect(audit=False) as db:
            audit = grammar.audit(db, dict(language='ordos', reuse='1'))
        with server.connect(audit=False) as db:
            plan = auto_persistent.plan(db, 'ordos', ('', '-=.', 'edges'), prepare_index=True)
            self.assertIsNotNone(plan)
        return stats['summary'], audit, list(plan['matches'])

    def test_cold_build_restart_and_reuse_leave_authority_and_undo_unchanged(self):
        self.entry('house', 'HOME')
        self.entry('ka', 'LOC')
        for kind in ('corpus', 'independent'):
            self.source(kind, [('house', 'HOME'), ('ka', 'LOC'), ('unknown', 'UNREGISTERED')])
        original = self.source_state()
        first = self.run_all()
        self.assertEqual(self.source_state(), original)
        server.init()
        second = self.run_all()
        self.assertEqual(first, second)
        self.assertEqual(self.source_state(), original)


class AnalysisSourceIndexTests(unittest.TestCase):
    for name in ('setUp', 'tearDown', 'call', 'ok', 'word', 'note', 'prime'):
        locals()[name] = getattr(validation_fixture.SaveValidationTests, name)

    def test_index_only_install_retains_real_complete_witness(self):
        from corporium import analysis_source_indexes
        from corporium import save_validation
        self.prime(self.word())
        with server.connect(audit=False) as db:
            self.assertIsNotNone(save_validation.snapshot(db))
            self.assertTrue(analysis_source_indexes.ensure(db))
            self.assertIsNotNone(save_validation.snapshot(db))
            self.assertFalse(analysis_source_indexes.ensure(db))

    def test_index_install_cannot_grant_unchecked_source_trust(self):
        from corporium import analysis_source_indexes
        from corporium import save_validation
        self.word()
        with server.connect(audit=False) as db:
            self.assertIsNone(save_validation.snapshot(db))
            self.assertTrue(analysis_source_indexes.ensure(db))
            self.assertIsNone(save_validation.snapshot(db))
