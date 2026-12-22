"""One operation's exact library numbering, shared by matching and review heads."""


class Numbering:
    def __init__(self, db, lid):
        self.db=db;self.lid=lid;self.ready=False

    def prepare(self, selected=None):
        if self.ready:return
        db=self.db
        db.execute('CREATE TEMP TABLE IF NOT EXISTS auto_match_example_order(id TEXT PRIMARY KEY,revision INTEGER,position INTEGER) WITHOUT ROWID')
        db.execute('DELETE FROM temp.auto_match_example_order')
        if selected is None:
            db.execute('''INSERT INTO temp.auto_match_example_order SELECT id,revision,row_number() OVER(ORDER BY rowid)
              FROM dictionary_examples WHERE language_id=?''',(self.lid,))
        else:
            assert selected in ('auto_match_selected_owners','auto_durable_owners')
            count=db.execute("SELECT count(*) FROM temp."+selected+" WHERE kind='independent'").fetchone()[0]
            if count<=16:
                db.execute('''INSERT INTO temp.auto_match_example_order SELECT e.id,e.revision,
                  (SELECT count(*) FROM dictionary_examples p WHERE p.language_id=? AND p.rowid<=e.rowid)
                  FROM temp.'''+selected+''' s CROSS JOIN dictionary_examples e ON e.id=s.id
                  WHERE s.kind='independent' AND e.language_id=?''',(self.lid,self.lid))
            else:
                db.execute('''INSERT INTO temp.auto_match_example_order WITH numbered AS MATERIALIZED (
                  SELECT id,revision,row_number() OVER(ORDER BY rowid) position FROM dictionary_examples WHERE language_id=?)
                  SELECT e.id,e.revision,e.position FROM numbered e JOIN temp.'''+selected+" s ON s.id=e.id AND s.kind='independent'",(self.lid,))
        self.ready=True
