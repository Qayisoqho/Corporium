"""Ordinary bulk counts stay in SQLite; only distinct forms enter Python.

Existing immutable word-position relations remain the backing for saved results.
Bulk owner inputs use allocated identities, with no content hash, frame packing,
or per-occurrence Python reconstruction. Small/high-repeat inputs keep sharing.
"""
from corporium import long_tasks
from corporium import statistics_native

MIN_OWNERS=400
MIN_FORMS=128


def prepare(db,kind,count):
    if count<=MIN_OWNERS:return False
    diverse=list(db.execute('''SELECT DISTINCT w.form FROM temp.statistics_fast_owners o
      CROSS JOIN sentence_word_rows w ON w.kind=? AND w.owner_id=o.id LIMIT ?''',(kind,MIN_FORMS)))
    shared=len(diverse)<MIN_FORMS
    for name in ('statistics_direct_source','statistics_direct_roots','statistics_direct_forms','statistics_direct_values',
                 'statistics_direct_sequences','statistics_direct_unique'):
        db.execute('DROP TABLE IF EXISTS temp.'+name)
    db.execute('''CREATE TEMP TABLE statistics_direct_source(owner INTEGER,position INTEGER,form,
      missing INTEGER,present INTEGER,root INTEGER,excluded INTEGER,PRIMARY KEY(owner,position)) WITHOUT ROWID''')
    db.execute('''INSERT INTO temp.statistics_direct_source SELECT o.n,w.position,w.form,p.id IS NULL,p.present,p.source_id,
      ((p.present&16)!=0 AND COALESCE(p.punctuation,0)!=0 AND (p.present&32)!=0 AND p.punctuation_form IS w.form)
      FROM temp.statistics_fast_owners o CROSS JOIN sentence_word_rows w ON w.kind=? AND w.owner_id=o.id
      LEFT JOIN word_value_profiles p ON p.id=w.extra''',(kind,))
    db.execute('''DELETE FROM temp.statistics_fast_owners WHERE n IN (
      SELECT owner FROM temp.statistics_direct_source GROUP BY owner HAVING min(position)<>0
      OR max(position)+1<>count(*) OR max(typeof(position)<>'integer' OR missing OR typeof(form)<>'text'))''')
    if shared:
        # Exact temporary frames are bounded, ordered integer encodings. Long
        # records retain the original complete reader rather than risking a
        # large aggregate value or truncating any input.
        db.execute('''DELETE FROM temp.statistics_fast_owners WHERE n IN (
          SELECT owner FROM temp.statistics_direct_source GROUP BY owner HAVING count(*)>4096)''')
    # Presence bits and an exceptional raw punctuation key must agree exactly,
    # including keys whose value is NULL. Inspect each root/presence once.
    db.execute('''CREATE TEMP TABLE statistics_direct_roots AS SELECT DISTINCT root,present&48 present
      FROM temp.statistics_direct_source WHERE present&48<>48''')
    db.execute('''DELETE FROM temp.statistics_direct_roots AS r WHERE NOT EXISTS(
      SELECT 1 FROM word_value_edges e WHERE e.parent_id=r.root AND
        (e.slot='punctuation' AND (r.present&16)=0 OR e.slot='punctuation_form' AND (r.present&32)=0))''')
    db.execute('CREATE UNIQUE INDEX temp.statistics_direct_root ON statistics_direct_roots(root,present)')
    db.execute('''DELETE FROM temp.statistics_fast_owners WHERE n IN (
      SELECT w.owner FROM temp.statistics_direct_source w JOIN temp.statistics_direct_roots r
        ON r.root=w.root AND r.present=(w.present&48))''')
    db.execute('''CREATE TEMP TABLE statistics_direct_forms(form TEXT PRIMARY KEY,value INTEGER,lexical INTEGER,m INTEGER,c INTEGER) WITHOUT ROWID''')
    forms=statistics_native.Forms(db,bulk=True);pending=[]
    for (raw,) in long_tasks.steps(db.execute('''SELECT DISTINCT w.form FROM temp.statistics_fast_owners o
      CROSS JOIN temp.statistics_direct_source w ON w.owner=o.n WHERE w.excluded=0''')):
        _,lexical,m,c,value=forms.get(raw);pending.append((raw,value,int(lexical),m,c))
        if len(pending)>=1000:
            db.executemany('INSERT INTO temp.statistics_direct_forms VALUES(?,?,?,?,?)',pending);pending.clear()
    forms.flush()
    if pending:db.executemany('INSERT INTO temp.statistics_direct_forms VALUES(?,?,?,?,?)',pending)
    db.execute('CREATE TEMP TABLE IF NOT EXISTS statistics_fast_wordsets(owner INTEGER PRIMARY KEY,wordset INTEGER,n INTEGER,m INTEGER,c INTEGER)')
    db.execute('DELETE FROM temp.statistics_fast_wordsets')
    if shared:
        _shared(db)
    else:
        db.execute('''CREATE TEMP TABLE statistics_direct_values(owner INTEGER,position INTEGER,value INTEGER,m INTEGER,c INTEGER,
          PRIMARY KEY(owner,position)) WITHOUT ROWID''')
        db.execute('''INSERT INTO temp.statistics_direct_values SELECT w.owner,w.position,f.value,f.m,f.c
          FROM temp.statistics_direct_source w CROSS JOIN temp.statistics_fast_owners o ON o.n=w.owner
          CROSS JOIN temp.statistics_direct_forms f ON f.form=w.form WHERE w.excluded=0 AND f.lexical''')
        db.execute('''INSERT INTO temp.statistics_fast_sizes SELECT o.n,count(w.position),0 FROM temp.statistics_fast_owners o
          LEFT JOIN temp.statistics_direct_source w ON w.owner=o.n GROUP BY o.n''')
        first=db.execute('SELECT COALESCE(max(id),0)+1 FROM count_sql_wordsets').fetchone()[0]
        db.execute('''INSERT INTO temp.statistics_fast_wordsets SELECT o.n,?+o.n-1,count(w.value),COALESCE(sum(w.m),0),COALESCE(sum(w.c),0)
          FROM temp.statistics_fast_owners o LEFT JOIN temp.statistics_direct_values w ON w.owner=o.n GROUP BY o.n''',(first,))
        # Keep the existing allocated immutable identity for diverse inputs.
        db.execute('''INSERT INTO count_sql_wordsets(id,digest,n,m,c) SELECT wordset,CAST('owner:'||wordset AS BLOB),n,m,c
          FROM temp.statistics_fast_wordsets ORDER BY wordset''')
        db.execute('''INSERT INTO count_sql_wordset_words SELECT s.wordset,
          row_number() OVER(PARTITION BY w.owner ORDER BY w.position)-1,w.position,w.value
          FROM temp.statistics_direct_values w CROSS JOIN temp.statistics_fast_wordsets s ON s.owner=w.owner''')
    db.execute('''INSERT INTO statistics_fact_wordsets SELECT ?,o.id,s.wordset FROM temp.statistics_fast_owners o
      CROSS JOIN temp.statistics_fast_wordsets s ON s.owner=o.n''',(kind,))
    for name in ('statistics_direct_source','statistics_direct_roots','statistics_direct_forms','statistics_direct_values',
                 'statistics_direct_sequences','statistics_direct_unique'):
        db.execute('DROP TABLE IF EXISTS temp.'+name)
    return True


def _shared(db):
    """Group exact sequences before invoking the existing verified Store."""
    from corporium import statistics_wordsets
    db.execute('''CREATE TEMP TABLE statistics_direct_sequences AS SELECT o.n owner,
      COALESCE(group_concat(CASE WHEN f.value IS NOT NULL THEN printf('%016x%016x',w.position,f.value) END,'' ORDER BY w.position),'') sequence,
      count(f.value) n,COALESCE(sum(f.m),0) m,COALESCE(sum(f.c),0) c,count(w.position) raw
      FROM temp.statistics_fast_owners o LEFT JOIN temp.statistics_direct_source w ON w.owner=o.n
      LEFT JOIN temp.statistics_direct_forms f ON f.form=w.form AND w.excluded=0 AND f.lexical GROUP BY o.n''')
    db.execute('INSERT INTO temp.statistics_fast_sizes SELECT owner,raw,0 FROM temp.statistics_direct_sequences')
    db.execute('''CREATE TEMP TABLE statistics_direct_unique(sequence TEXT,m INTEGER,c INTEGER,wordset INTEGER,
      PRIMARY KEY(sequence,m,c)) WITHOUT ROWID''')
    store=statistics_wordsets.Store(db,bulk=True)
    def values():
        for sequence,m,c in long_tasks.steps(db.execute('''SELECT sequence,m,c FROM temp.statistics_direct_sequences GROUP BY sequence,m,c''')):
            words=tuple((int(sequence[i:i+16],16),_signed(sequence[i+16:i+32])) for i in range(0,len(sequence),32))
            yield sequence,m,c,store.intern(words,m,c)
    db.executemany('INSERT INTO temp.statistics_direct_unique VALUES(?,?,?,?)',values());store.flush()
    db.execute('''INSERT INTO temp.statistics_fast_wordsets SELECT s.owner,u.wordset,s.n,s.m,s.c
      FROM temp.statistics_direct_sequences s JOIN temp.statistics_direct_unique u
        ON u.sequence=s.sequence AND u.m=s.m AND u.c=s.c''')


def _signed(value):
    number=int(value,16)
    return number if number<2**63 else number-2**64
