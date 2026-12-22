"""Durable change coverage, rollback and file/trigger identity proof."""
import sqlite3
import unittest
from contextlib import closing

from corporium import derived_state
from corporium import server
import source_fixtures
import test_sentence_dictionary as fixture


class DerivedStateTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source'):
        locals()[name]=getattr(fixture.SentenceDictionaryTests,name)

    def test_external_source_writes_and_deletes_survive_restart(self):
        entry=self.source('corpus',[('old','X')])
        with server.connect(audit=False) as db:before=derived_state.stamp(db)
        with closing(sqlite3.connect(server.DB)) as db:
            source_fixtures.patch_values(db,'entries',entry['id'],((('words',0,'form'),'new'),))
            db.commit()
        server.init()
        with server.connect(audit=False) as db:
            self.assertGreater(derived_state.stamp(db)[1],before[1])
            self.assertIn(('corpus',entry['id']),{r[:2] for r in derived_state.changes(db,before[1])})
            epoch=derived_state.stamp(db)[1]
            db.execute('DELETE FROM entries WHERE id=?',(entry['id'],))
        with server.connect(audit=False) as db:
            self.assertIn(('corpus',entry['id']),{r[:2] for r in derived_state.changes(db,epoch)})

    def test_rollback_cannot_publish_a_change_or_a_cache_generation(self):
        entry=self.source('corpus',[('old','X')])
        with server.connect(audit=False) as db:
            before=derived_state.stamp(db)
            db.execute('SAVEPOINT failed_edit')
            source_fixtures.patch_values(db,'entries',entry['id'],((('words',0,'form'),'failed'),))
            self.assertGreater(derived_state.stamp(db)[1],before[1])
            db.execute('ROLLBACK TO failed_edit');db.execute('RELEASE failed_edit')
            self.assertEqual(derived_state.stamp(db),before)

    def test_changed_trigger_is_not_a_trusted_restart_cache(self):
        with server.connect(audit=False) as db:
            self.assertIsNotNone(derived_state.stamp(db))
            db.execute('DROP TRIGGER derived_change_watch_sentence_word_rows_update')
            self.assertIsNone(derived_state.stamp(db))
        server.init()
        with server.connect(audit=False) as db:self.assertIsNotNone(derived_state.stamp(db))

    def test_local_sqlite_store_is_persistent_and_transactional(self):
        with server.connect(audit=False) as db:
            with derived_state.store(db,'test') as (cache,stamp):
                cache.execute('CREATE TABLE sample(id INTEGER PRIMARY KEY,value TEXT)')
                cache.execute("INSERT INTO sample VALUES(1,'committed')")
        server.init()
        with server.connect(audit=False) as db:
            with derived_state.store(db,'test') as (cache,stamp):
                self.assertEqual(cache.execute('SELECT value FROM sample').fetchone()[0],'committed')

    def test_batch_flushes_unique_owners_before_reads_and_on_exit(self):
        from corporium import read_views
        first=self.source('corpus',[('a','A')]);second=self.source('corpus',[('b','B')])
        with server.connect(audit=False) as db:
            before=derived_state.stamp(db)
            with read_views.association_batch(db):
                for i in range(12):db.execute('UPDATE entries SET revision=revision+1 WHERE id=?',(first['id'],))
                self.assertEqual(db.execute('SELECT count(*) FROM derived_pending_changes').fetchone()[0],1)
                middle=derived_state.stamp(db)
                self.assertEqual(middle[1],before[1]+1)
                self.assertIn(('corpus-meta',first['id']),{r[:2] for r in derived_state.changes(db,before[1])})
                db.execute('SAVEPOINT cancelled_owner')
                db.execute('UPDATE entries SET revision=revision+1 WHERE id=?',(second['id'],))
                db.execute('ROLLBACK TO cancelled_owner');db.execute('RELEASE cancelled_owner')
                db.execute('UPDATE entries SET revision=revision+1 WHERE id=?',(first['id'],))
            self.assertEqual(derived_state.stamp(db)[1],middle[1]+1)
            self.assertEqual({r[:2] for r in derived_state.changes(db,middle[1])},{('corpus-meta',first['id'])})
            self.assertEqual(db.execute('SELECT count(*) FROM derived_pending_changes').fetchone()[0],0)

    def test_batch_exception_rolls_back_queue_clock_and_rows(self):
        from corporium import read_views
        entry=self.source('corpus',[('old','X')])
        with server.connect(audit=False) as db:
            before=derived_state.stamp(db)
            with self.assertRaisesRegex(ValueError,'cancelled'):
                with read_views.association_batch(db):
                    db.execute('UPDATE entries SET revision=revision+1 WHERE id=?',(entry['id'],))
                    self.assertNotEqual(derived_state.stamp(db),before)
                    raise ValueError('cancelled')
            self.assertEqual(derived_state.stamp(db),before)
            self.assertEqual(db.execute('SELECT count(*) FROM derived_pending_changes').fetchone()[0],0)

    def test_compacted_observer_rebuilds_instead_of_losing_old_changes(self):
        with server.connect(audit=False) as db:
            epoch=derived_state.stamp(db)[1]
            db.executemany("INSERT OR REPLACE INTO derived_changes VALUES('corpus',?,?)",((str(i),epoch+i+1) for i in range(30)))
            db.execute('UPDATE derived_change_state SET epoch=?',(epoch+31,))
            derived_state.compact(db,limit=10)
            self.assertEqual(derived_state.changes(db,epoch),[('all','',epoch+31)])
            self.assertLessEqual(db.execute('SELECT count(*) FROM derived_changes').fetchone()[0],7)
