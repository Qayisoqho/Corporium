"""Adaptive numbering preserves unmatched, cross-language and deleted rows."""
import sqlite3
import unittest
from corporium.auto_example_order import Numbering


class ExampleOrderTests(unittest.TestCase):
    def test_small_large_and_complete_numbering_share_identical_positions(self):
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE dictionary_examples(id TEXT PRIMARY KEY,language_id TEXT,revision INTEGER)')
            db.executemany('INSERT INTO dictionary_examples VALUES(?,?,?)',((str(i),'other' if i%7==0 else 'a',i) for i in range(180)))
            db.execute("DELETE FROM dictionary_examples WHERE id IN ('10','59','130')")
            db.execute('CREATE TEMP TABLE auto_match_selected_owners(kind TEXT,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID')
            expected={r[0]:tuple(r) for r in db.execute("SELECT id,revision,row_number() OVER(ORDER BY rowid) FROM dictionary_examples WHERE language_id='a'")}
            for size in (0,1,10,17,60,180):
                ids={str(i) for i in range(180-size,180)}
                db.execute('DELETE FROM temp.auto_match_selected_owners')
                db.executemany("INSERT INTO temp.auto_match_selected_owners VALUES('independent',?)",((i,) for i in ids))
                db.execute("INSERT INTO temp.auto_match_selected_owners VALUES('corpus','1')")
                numbers=Numbering(db,'a');numbers.prepare('auto_match_selected_owners')
                self.assertEqual({r[0]:tuple(r) for r in db.execute('SELECT * FROM temp.auto_match_example_order')},{k:v for k,v in expected.items() if k in ids})
                changes=db.total_changes;numbers.prepare('auto_match_selected_owners')
                self.assertEqual(changes,db.total_changes)
            Numbering(db,'a').prepare()
            self.assertEqual({r[0]:tuple(r) for r in db.execute('SELECT * FROM temp.auto_match_example_order')},expected)
