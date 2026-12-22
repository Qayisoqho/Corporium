"""Set-based count preparation for ordinary native records.

Structural references, overrides and legacy scalar types retain the complete
statistics reader. No research or undo table is written here.
"""
from corporium import word_values


def prepare(db,kind,ids,*,morph_links=False,links_prepared=False,owners_table=None,bulk_links=False):
    if (not ids and owners_table is None) or not word_values.enabled(db):return set()
    for sql in (
      'CREATE TEMP TABLE IF NOT EXISTS statistics_fast_owners(n INTEGER PRIMARY KEY,id TEXT UNIQUE)',
      'CREATE TEMP TABLE IF NOT EXISTS statistics_fast_sizes(owner INTEGER PRIMARY KEY,n INTEGER,invalid INTEGER)'):
        db.execute(sql)
    db.execute('DELETE FROM temp.statistics_fast_owners');db.execute('DELETE FROM temp.statistics_fast_sizes')
    if owners_table is None:
        db.executemany('INSERT INTO temp.statistics_fast_owners(id) VALUES(?)',((key,) for key in ids))
    else:
        # The bootstrap caller owns this fixed temporary relation. Passing its
        # identities through Python/one enormous IN list defeats the bulk path.
        if owners_table!='statistics_bulk_owners':raise ValueError('Invalid count owner relation')
        db.execute('INSERT INTO temp.statistics_fast_owners(id) SELECT id FROM temp.statistics_bulk_owners WHERE kind=?',(kind,))
    source_table='entries' if kind=='corpus' else 'dictionary_examples'
    db.execute(f'''DELETE FROM temp.statistics_fast_owners AS o
      WHERE NOT EXISTS(SELECT 1 FROM {source_table} e WHERE e.id=o.id)
      OR NOT EXISTS(SELECT 1 FROM sentence_text_rows s WHERE s.kind=? AND s.owner_id=o.id)''',(kind,))
    if kind=='independent':
        db.execute('''DELETE FROM temp.statistics_fast_owners AS o WHERE EXISTS(
          SELECT 1 FROM independent_links l WHERE l.example_id=o.id AND
            (l.word_position IS NOT NULL OR l.ref_form IS NOT NULL OR l.ref_snapshot IS NOT NULL))
          OR EXISTS(SELECT 1 FROM independent_word_overrides v WHERE v.example_id=o.id)''')
    elif morph_links:
        db.execute('''DELETE FROM temp.statistics_fast_owners AS o WHERE EXISTS(
          SELECT 1 FROM corpus_units u CROSS JOIN lexical_links l ON l.unit_id=u.id
          LEFT JOIN morphemes m ON m.id=l.lexeme_id LEFT JOIN component_links c ON c.id=l.id
          WHERE u.entry_id=o.id AND u.active=1 AND (m.id IS NOT NULL OR c.id IS NOT NULL))''')
    count=db.execute('SELECT count(*) FROM temp.statistics_fast_owners').fetchone()[0]
    if not count:return set()
    from corporium import statistics_wordsets, statistics_native, statistics_direct
    if not statistics_direct.prepare(db,kind,count):
        statistics_wordsets.fast(db,kind,statistics_native.Frames(db,kind,count))
    table='entries' if kind=='corpus' else 'dictionary_examples'
    parent='CROSS JOIN texts t ON t.id=e.text_id' if kind=='corpus' else ''
    language='t.language_id' if kind=='corpus' else 'e.language_id'
    text='e.text_id' if kind=='corpus' else 'NULL'
    position='e.position' if kind=='corpus' else 'e.rowid'
    targets="EXISTS(SELECT 1 FROM independent_links l WHERE l.example_id=e.id)" if kind=='independent' else '0'
    db.execute(f'''INSERT INTO statistics_record_facts
      SELECT ?,e.id,{text},{language},{position},e.rowid,
        COALESCE(NULLIF(CASE WHEN (s.present&32)!=0 THEN s.language_id END,''),{language}),
        CASE WHEN (s.present&64)!=0 THEN s.grammaticality ELSE '' END,
        COALESCE(z.n,0)-COALESCE(a.n,0),
        {targets},COALESCE(a.m,0),COALESCE(a.n,0),COALESCE(a.c,0)
      FROM temp.statistics_fast_owners o CROSS JOIN {table} e ON e.id=o.id {parent}
      CROSS JOIN sentence_text_rows s ON s.kind=? AND s.owner_id=e.id
      LEFT JOIN temp.statistics_fast_sizes z ON z.owner=o.n
      LEFT JOIN temp.statistics_fast_wordsets a ON a.owner=o.n''',(kind,kind))
    # Ordinary direct references are already indexed native relations. Queue
    # triggers/readers resolve those identities directly, including missing
    # targets. Only the complete fallback needs additional semantic dependencies
    # (for example the resolved native morpheme of an adopted component).
    return {r[0] for r in db.execute('SELECT id FROM temp.statistics_fast_owners')}
