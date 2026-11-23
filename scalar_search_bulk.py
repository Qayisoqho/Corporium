"""Cold scalar search: normalize distinct values, then join their occurrences."""
import corpus
import record_sources
import sentence_rows
import word_values
import long_tasks
MIN_OWNERS=10000

def prepare(db,intern):
    if not record_sources.native(db) or not word_values.enabled(db):return False
    if db.execute('SELECT 1 FROM sentence_search_postings LIMIT 1').fetchone():return False
    if not db.execute("SELECT 1 FROM sentence_search_dirty WHERE basic=1 AND kind IN ('corpus','independent') LIMIT 1 OFFSET ?",(MIN_OWNERS-1,)).fetchone():return False
    fields=('ipa','translation','notes','language_notes','text_notes','original')
    malformed=' OR '.join(f"((s.present&{1<<sentence_rows.FIELDS.index(name)})!=0 AND typeof(s.{name})!='text')" for name in fields if name!='original')
    if db.execute('''SELECT 1 FROM sentence_search_dirty d CROSS JOIN sentence_text_rows s
      ON s.kind=d.kind AND s.owner_id=d.owner_id WHERE d.basic=1 AND ('''+malformed+') LIMIT 1').fetchone():return False
    if db.execute("SELECT 1 FROM corpus_units WHERE kind='word' AND active=1 GROUP BY entry_id,position HAVING count(*)>1 LIMIT 1").fetchone():return False
    for name in ('scalar_search_cells','scalar_search_terms'):db.execute('DROP TABLE IF EXISTS temp.'+name)
    db.execute('CREATE TEMP TABLE scalar_search_cells(mode INTEGER,kind TEXT,owner TEXT,field TEXT,word INTEGER,raw TEXT,unit TEXT)')
    db.execute('CREATE TEMP TABLE scalar_search_terms(mode INTEGER,raw TEXT,value_id INTEGER,PRIMARY KEY(mode,raw)) WITHOUT ROWID')
    for name in fields:
        mode=int(name=='original');bit=1<<sentence_rows.FIELDS.index(name)
        db.execute(f'''INSERT INTO temp.scalar_search_cells SELECT ?,s.kind,s.owner_id,?,-1,s.{name},NULL
          FROM sentence_search_dirty d CROSS JOIN sentence_text_rows s ON s.kind=d.kind AND s.owner_id=d.owner_id
          WHERE d.basic=1 AND (s.present&?)!=0 AND s.{name} IS NOT NULL AND s.{name}<>'' ''',(mode,name,bit))
    db.execute('''INSERT INTO temp.scalar_search_cells SELECT 2,w.kind,w.owner_id,'form',w.position,w.form,
        CASE WHEN w.kind='corpus' THEN COALESCE(u.id,p.annotation_id) ELSE p.annotation_id END
      FROM sentence_search_dirty d CROSS JOIN sentence_word_rows w ON w.kind=d.kind AND w.owner_id=d.owner_id
      LEFT JOIN word_value_profiles p ON p.id=w.extra
      LEFT JOIN corpus_units u ON w.kind='corpus' AND u.entry_id=w.owner_id AND u.position=w.position AND u.active=1 AND u.kind='word'
      WHERE d.basic=1''')
    def terms():
        for mode,raw in long_tasks.steps(db.execute('SELECT DISTINCT mode,raw FROM temp.scalar_search_cells')):
            if mode==2 and corpus.boundary_count(raw):continue
            value=raw if mode==1 else corpus.clean(raw) if mode==2 else corpus.plain(raw)
            if value:yield mode,raw,intern(value)
    db.executemany('INSERT INTO temp.scalar_search_terms VALUES(?,?,?)',terms())
    db.execute('''INSERT INTO sentence_search_postings SELECT DISTINCT c.kind,c.owner,c.field,c.word,t.value_id,c.unit
      FROM temp.scalar_search_cells c CROSS JOIN temp.scalar_search_terms t ON t.mode=c.mode AND t.raw=c.raw''')
    db.execute('''INSERT OR IGNORE INTO sentence_search_owners SELECT s.kind,s.owner_id
      FROM sentence_search_dirty d CROSS JOIN sentence_text_rows s ON s.kind=d.kind AND s.owner_id=d.owner_id WHERE d.basic=1''')
    db.execute("UPDATE sentence_search_dirty SET basic=0 WHERE kind IN ('corpus','independent')")
    db.execute('DELETE FROM sentence_search_dirty WHERE basic=0 AND morph=0')
    for name in ('scalar_search_cells','scalar_search_terms'):db.execute('DROP TABLE temp.'+name)
    return True
