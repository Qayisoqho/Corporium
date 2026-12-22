import hashlib
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from corporium import sqlite_snapshot


class SnapshotCompactionTests(unittest.TestCase):
    def prepare(self,path):
        with closing(sqlite3.connect(path)) as db:
            db.executescript('''CREATE TABLE words(id TEXT PRIMARY KEY,value BLOB,n REAL);
              CREATE UNIQUE INDEX named_value ON words(value) WHERE n>0;
              CREATE TABLE slots(owner TEXT,position INTEGER,value,PRIMARY KEY(owner,position)) WITHOUT ROWID;
              CREATE TABLE sequence(id INTEGER PRIMARY KEY AUTOINCREMENT,value TEXT);
              CREATE TABLE discarded(value BLOB);
              INSERT INTO discarded VALUES(zeroblob(83886080));DELETE FROM discarded;
              INSERT INTO words(rowid,id,value,n) VALUES(7,'a',x'00ff',0.25),(800,'b',NULL,-0.0);
              INSERT INTO slots VALUES('a',3,9223372036854775807);
              INSERT INTO sequence VALUES(1000,'retired');DELETE FROM sequence;
              PRAGMA user_version=47;PRAGMA application_id=1557;''')
            db.commit()

    def test_compaction_preserves_sparse_rowids_values_indexes_and_sequence(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'snapshot.sqlite3';self.prepare(path)
            size=path.stat().st_size
            self.assertTrue(sqlite_snapshot.compact(path))
            self.assertLess(path.stat().st_size,size//10)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                self.assertEqual(db.execute('SELECT rowid,* FROM words ORDER BY rowid').fetchall(),[(7,'a',b'\x00\xff',.25),(800,'b',None,0.0)])
                self.assertEqual(db.execute('SELECT * FROM slots').fetchall(),[('a',3,9223372036854775807)])
                self.assertEqual(db.execute("INSERT INTO sequence(value) VALUES('new') RETURNING id").fetchone()[0],1001)
                self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],47)
                self.assertEqual(db.execute('PRAGMA application_id').fetchone()[0],1557)
                with self.assertRaises(sqlite3.IntegrityError):db.execute("INSERT INTO words VALUES('c',x'00ff',1)")

    def test_cancelled_compaction_keeps_original_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'snapshot.sqlite3';self.prepare(path)
            def digest():
                with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
            before=digest()
            def cancelled(*args):raise InterruptedError('cancelled')
            with self.assertRaises(InterruptedError):sqlite_snapshot.compact(path,cancelled)
            self.assertEqual(digest(),before)
            self.assertFalse(path.with_suffix('.compact.sqlite3').exists())
