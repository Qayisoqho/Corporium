"""Set-based native source capture with canonical distinct-recipe evaluation.

Temporary integer identities belong to this transaction only. Persistent keys,
occurrences, dirty owners and their deletion semantics keep the existing format.
"""
from corporium import corpus
from corporium import long_tasks
from corporium import word_values

MIN_OWNERS=400
FIELDS=('lid','match_form','match_gloss','form','gloss','display_form','alias')


def refresh(db,kind,lookups,word,scope):
    from corporium import auto_match_index as index
    selected=index.dirty_query(kind,scope)
    if selected is None or not word_values.enabled(db):return
    query,args=selected
    count=db.execute('SELECT count(*) FROM ('+query+' LIMIT ?)',(*args,max(10001,MIN_OWNERS+1))).fetchone()[0]
    if count<=MIN_OWNERS:return
    previous=db.execute('PRAGMA temp.cache_size').fetchone()[0]
    page=db.execute('PRAGMA temp.page_size').fetchone()[0]
    current=-previous*1024 if previous<0 else previous*page
    budget=262144 if count>10000 else 32768
    expanded=current<budget*1024
    if expanded:db.execute('PRAGMA temp.cache_size=-'+str(budget))
    main_previous=db.execute('PRAGMA cache_size').fetchone()[0]
    main_page=db.execute('PRAGMA page_size').fetchone()[0]
    main_bytes=-main_previous*1024 if main_previous<0 else main_previous*main_page
    main_expanded=count>10000 and main_bytes<384*1024**2
    if main_expanded:db.execute('PRAGMA cache_size=-393216')
    try:_refresh(db,kind,lookups,word,query,args)
    finally:
        if expanded:db.execute('PRAGMA temp.cache_size='+str(previous))
        if main_expanded:db.execute('PRAGMA cache_size='+str(main_previous))


def _refresh(db,kind,lookups,word,query,args):
    names=('owners','units','forms','parents','duplicates','slots','recipes','words','roots','inputs','input_slots','word_flags','labels','unit_recipes')
    for name in names:db.execute('DROP TABLE IF EXISTS temp.auto_bulk_'+name)
    db.execute('''CREATE TEMP TABLE auto_bulk_owners(n INTEGER PRIMARY KEY,id TEXT UNIQUE,lid TEXT,native INTEGER)''')
    if kind=='corpus':
        db.execute('''INSERT INTO temp.auto_bulk_owners(id,lid) SELECT e.id,COALESCE(NULLIF(s.language_id,''),t.language_id)
          FROM ('''+query+''') d CROSS JOIN entries e ON e.id=d.id CROSS JOIN texts t ON t.id=e.text_id
          CROSS JOIN sentence_text_rows s ON s.kind='corpus' AND s.owner_id=e.id''',args)
        # The ordinary projection has exactly the same semantic-input boundary
        # as corpus_batches. Special parents retain its complete analyzer.
        invalid="""u.active=1 AND (u.id IS NULL OR typeof(u.form)<>'text' OR typeof(u.gloss)<>'text'
              OR typeof(u.position)<>'integer' OR u.kind IS NULL OR u.kind NOT IN ('word','morpheme'))"""
        count=db.execute('SELECT count(*) FROM temp.auto_bulk_owners').fetchone()[0]
        dense=count>10000 and count*2>=db.execute('SELECT count(*) FROM entries').fetchone()[0]
        invalid=('id IN (SELECT u.entry_id FROM corpus_units AS u NOT INDEXED WHERE '+invalid+')' if dense else
                 'EXISTS(SELECT 1 FROM corpus_units u WHERE u.entry_id=o.id AND '+invalid+')')
        db.execute("DELETE FROM temp.auto_bulk_owners AS o WHERE typeof(lid)<>'text' OR "+invalid)
        _corpus(db,lookups)
    else:
        db.execute('''INSERT INTO temp.auto_bulk_owners(id,lid) SELECT e.id,COALESCE(NULLIF(s.language_id,''),e.language_id)
          FROM ('''+query+''') d CROSS JOIN dictionary_examples e ON e.id=d.id
          CROSS JOIN sentence_text_rows s ON s.kind='independent' AND s.owner_id=e.id''',args)
        db.execute('''DELETE FROM temp.auto_bulk_owners AS o WHERE typeof(lid)<>'text'
          OR EXISTS(SELECT 1 FROM independent_word_overrides v WHERE v.example_id=o.id)
          OR EXISTS(SELECT 1 FROM sentence_word_rows w LEFT JOIN word_value_profiles p ON p.id=w.extra
            WHERE w.kind='independent' AND w.owner_id=o.id
              AND (p.id IS NULL OR typeof(w.form)<>'text' OR typeof(w.gloss)<>'text' OR typeof(w.position)<>'integer'))''')
        _independent(db,word)
        _publish(db,kind,lookups)
    for name in names:db.execute('DROP TABLE IF EXISTS temp.auto_bulk_'+name)


def _slots(db):
    db.execute('''CREATE TEMP TABLE auto_bulk_slots(owner INTEGER,position INTEGER,ordinal INTEGER,unit TEXT,shadow TEXT,
      lid TEXT,match_form TEXT,match_gloss TEXT,form TEXT,gloss TEXT,display_form TEXT,alias TEXT)''')


def _corpus(db,lookups):
    # Read the wide word relation and its attributes once. The unit pass needs
    # only these small numeric flags, not another random wide-word/profile
    # lookup for every word among a million units.
    db.execute('''CREATE TEMP TABLE auto_bulk_word_flags(owner INTEGER,position INTEGER,punctuation,special INTEGER,
      PRIMARY KEY(owner,position)) WITHOUT ROWID''')
    db.execute('''INSERT INTO temp.auto_bulk_word_flags SELECT o.n,w.position,p.punctuation,
      instr(w.form,'<') OR instr(w.form,'#') OR instr(w.gloss,'#')
      FROM temp.auto_bulk_owners o CROSS JOIN sentence_word_rows w ON w.kind='corpus' AND w.owner_id=o.id
      LEFT JOIN word_value_profiles p ON p.id=w.extra''')
    db.execute('''DELETE FROM temp.auto_bulk_owners WHERE n IN (SELECT owner FROM temp.auto_bulk_word_flags
      WHERE special OR typeof(punctuation) NOT IN ('null','integer','real'))''')
    count=db.execute('SELECT count(*) FROM temp.auto_bulk_owners').fetchone()[0]
    total=db.execute('SELECT count(*) FROM entries').fetchone()[0]
    # A dense first build reads the wide authority physically, once. Small
    # changed scopes keep the existing owner index instead of scanning others.
    # A window's partial ordering otherwise tempts SQLite to scan a UUID
    # index and randomly fetch every wide source row. Explicit physical scan
    # is only for dense builds; the logical order is still fully specified.
    source=('corpus_units AS u NOT INDEXED CROSS JOIN temp.auto_bulk_owners o ON o.id=u.entry_id'
            if count>10000 and count*2>=total else 'temp.auto_bulk_owners o CROSS JOIN corpus_units u ON u.entry_id=o.id')
    db.execute('CREATE TEMP TABLE auto_bulk_forms(raw TEXT PRIMARY KEY,form TEXT) WITHOUT ROWID')
    db.executemany('INSERT INTO temp.auto_bulk_forms VALUES(?,?)',
        ((form,corpus.clean(form)) for (form,) in long_tasks.steps(db.execute(
            "SELECT DISTINCT u.form FROM "+source+" WHERE u.active=1 AND u.kind='word'"))))
    _keys(db,'''SELECT o.lid,CASE WHEN u.kind='word' THEN f.form ELSE u.form END match_form,
      u.gloss match_gloss,u.form,u.gloss,u.form display_form,'' alias FROM '''+source+'''
      LEFT JOIN temp.auto_bulk_forms f ON u.kind='word' AND f.raw=u.form WHERE u.active=1''',lookups)
    _retire(db,'corpus')
    db.execute('CREATE TEMP TABLE auto_bulk_labels(n INTEGER PRIMARY KEY,form TEXT,gloss TEXT,UNIQUE(form,gloss))')
    db.execute('INSERT INTO temp.auto_bulk_labels(form,gloss) SELECT DISTINCT match_form,match_gloss FROM temp.auto_bulk_recipes')
    db.execute('ALTER TABLE temp.auto_bulk_recipes ADD COLUMN meaning INTEGER')
    db.execute('''UPDATE temp.auto_bulk_recipes AS k SET meaning=(SELECT n FROM temp.auto_bulk_labels l
      WHERE l.form=k.match_form AND l.gloss=k.match_gloss)''')
    db.execute('''CREATE TEMP TABLE auto_bulk_unit_recipes(lid TEXT,form TEXT,gloss TEXT,kind INTEGER,key_id INTEGER,meaning INTEGER,
      PRIMARY KEY(lid,form,gloss,kind)) WITHOUT ROWID''')
    db.execute('''INSERT INTO temp.auto_bulk_unit_recipes SELECT k.lid,k.form,k.gloss,0,k.key_id,k.meaning
      FROM temp.auto_bulk_recipes k JOIN temp.auto_bulk_forms f ON f.raw=k.form AND f.form=k.match_form''')
    db.execute('''INSERT INTO temp.auto_bulk_unit_recipes SELECT lid,form,gloss,1,key_id,meaning
      FROM temp.auto_bulk_recipes WHERE match_form=form''')
    # Only a pinned operation's physical row address is used in this narrow
    # working relation. Public occurrences still contain the stable UUIDs.
    db.execute('''CREATE TEMP TABLE auto_bulk_units(unit INTEGER PRIMARY KEY,id TEXT,parent INTEGER,owner INTEGER,
      kind INTEGER,position INTEGER,recipe INTEGER,meaning INTEGER,punctuation)''')
    db.execute('''INSERT INTO temp.auto_bulk_units SELECT u.rowid,u.id,p.rowid,o.native,
      u.kind='morpheme',u.position,k.key_id,k.meaning,w.punctuation FROM '''+source+'''
      LEFT JOIN corpus_units p ON u.kind='morpheme' AND p.id=u.parent_id
      CROSS JOIN temp.auto_bulk_unit_recipes k ON k.lid=o.lid AND k.form=u.form AND k.gloss=u.gloss AND k.kind=(u.kind='morpheme')
      LEFT JOIN temp.auto_bulk_word_flags w ON u.kind='word' AND w.owner=o.n AND w.position=u.position
      WHERE u.active=1''')
    db.execute('''CREATE TEMP TABLE auto_bulk_duplicates(parent INTEGER PRIMARY KEY,shadow INTEGER)''')
    db.execute('''INSERT INTO temp.auto_bulk_duplicates SELECT parent_id,id FROM (
      SELECT u.parent parent_id,u.unit id,row_number() OVER(PARTITION BY u.parent ORDER BY u.position DESC,u.id DESC) n
      FROM temp.auto_bulk_units u CROSS JOIN temp.auto_bulk_units p ON p.unit=u.parent
      WHERE u.kind=1 AND p.kind=0 AND p.owner=u.owner AND p.meaning=u.meaning) WHERE n=1''')
    db.execute('''INSERT INTO auto_match_occurrences SELECT 0,owner,position,0,id,shadow,key_id FROM (
      SELECT u.owner,row_number() OVER(PARTITION BY u.owner ORDER BY u.kind,u.position,u.id)-1 position,
        u.id,shadow.id shadow,u.recipe key_id FROM temp.auto_bulk_units u
      LEFT JOIN temp.auto_bulk_duplicates d ON d.parent=u.unit
      LEFT JOIN temp.auto_bulk_units shadow ON shadow.unit=d.shadow
      WHERE (u.kind=0 AND NOT COALESCE(u.punctuation,0))
        OR (u.kind=1 AND NOT EXISTS(SELECT 1 FROM temp.auto_bulk_duplicates p WHERE p.parent=u.parent)))
      WHERE key_id IS NOT NULL''')
    db.execute("DELETE FROM auto_match_dirty WHERE kind='corpus' AND id IN (SELECT id FROM temp.auto_bulk_owners)")


def _independent(db,word):
    from corporium import auto_match_sources as sources
    db.execute('''CREATE TEMP TABLE auto_bulk_words AS SELECT o.n owner,w.position,w.form,w.gloss,p.search_id root
      FROM temp.auto_bulk_owners o CROSS JOIN sentence_word_rows w ON w.kind='independent' AND w.owner_id=o.id
      CROSS JOIN word_value_profiles p ON p.id=w.extra''')
    columns=','.join('max(CASE WHEN e.slot=? AND v.value_type<>\'null\' THEN e.value_id END) a'+str(i) for i in range(6))
    db.execute('CREATE TEMP TABLE auto_bulk_roots AS SELECT r.root,'+columns+''' FROM
      (SELECT DISTINCT root FROM temp.auto_bulk_words) r CROSS JOIN word_value_nodes n ON n.id=r.root
      LEFT JOIN word_value_edges e ON e.parent_id=n.id LEFT JOIN word_value_nodes v ON v.id=e.value_id
      WHERE n.value_type='object' GROUP BY r.root''',sources.WORD_INPUTS)
    db.execute('CREATE UNIQUE INDEX temp.auto_bulk_root ON auto_bulk_roots(root)')
    db.execute('''DELETE FROM temp.auto_bulk_roots WHERE EXISTS(SELECT 1 FROM word_value_edges e
      LEFT JOIN word_value_nodes v ON v.id=e.value_id
      WHERE e.parent_id=root AND e.slot IN ('''+','.join('?' for _ in sources.WORD_INPUTS)+''')
      GROUP BY e.slot HAVING count(*)>1 OR max(v.id IS NULL))''',sources.WORD_INPUTS)
    db.execute('''DELETE FROM temp.auto_bulk_owners WHERE n IN (SELECT w.owner FROM temp.auto_bulk_words w
      WHERE NOT EXISTS(SELECT 1 FROM temp.auto_bulk_roots r WHERE r.root=w.root))''')
    fields=','.join('r.a'+str(i) for i in range(6))
    db.execute('''CREATE TEMP TABLE auto_bulk_inputs(n INTEGER PRIMARY KEY,form TEXT,gloss TEXT,root INTEGER,
      a0 INTEGER,a1 INTEGER,a2 INTEGER,a3 INTEGER,a4 INTEGER,a5 INTEGER)''')
    db.execute('''INSERT INTO temp.auto_bulk_inputs(form,gloss,root,a0,a1,a2,a3,a4,a5)
      SELECT w.form,w.gloss,min(w.root),'''+fields+''' FROM temp.auto_bulk_words w CROSS JOIN temp.auto_bulk_roots r ON r.root=w.root
      CROSS JOIN temp.auto_bulk_owners o ON o.n=w.owner GROUP BY w.form,w.gloss,'''+fields)
    db.execute('CREATE UNIQUE INDEX temp.auto_bulk_input_key ON auto_bulk_inputs(form,gloss,a0,a1,a2,a3,a4,a5)')
    db.execute('''CREATE TEMP TABLE auto_bulk_input_slots(input INTEGER,ordinal INTEGER,unit TEXT,
      match_form TEXT,match_gloss TEXT,form TEXT,gloss TEXT,display_form TEXT,alias TEXT)''')
    def values():
        for row in long_tasks.steps(db.execute('SELECT n,form,gloss,root FROM temp.auto_bulk_inputs')):
            n,form,gloss,root=row
            for ordinal,(unit,aliases) in enumerate(sources.independent_slots(word(form,gloss,root))):
                yield (n,ordinal,unit['key'],unit.get('lookup_form',unit['form']),unit.get('display_gloss',unit['gloss']),
                       unit['form'],unit['gloss'],unit.get('display_form',unit['form']),'\x1f'.join(aliases))
    db.executemany('INSERT INTO temp.auto_bulk_input_slots VALUES(?,?,?,?,?,?,?,?,?)',values())
    _slots(db)
    condition=' AND '.join('i.a'+str(i)+' IS r.a'+str(i) for i in range(6))
    db.execute('''INSERT INTO temp.auto_bulk_slots SELECT w.owner,w.position,s.ordinal,s.unit,NULL,o.lid,
      s.match_form,s.match_gloss,s.form,s.gloss,s.display_form,s.alias
      FROM temp.auto_bulk_words w CROSS JOIN temp.auto_bulk_owners o ON o.n=w.owner
      CROSS JOIN temp.auto_bulk_roots r ON r.root=w.root
      CROSS JOIN temp.auto_bulk_inputs i ON i.form=w.form AND i.gloss=w.gloss AND '''+condition+'''
      CROSS JOIN temp.auto_bulk_input_slots s ON s.input=i.n''')


def _keys(db,query,lookups):
    from corporium import auto_match_index as index
    from corporium.lexicon import auto_gloss_key
    fields=','.join(FIELDS)
    db.execute('CREATE TEMP TABLE auto_bulk_recipes(n INTEGER PRIMARY KEY,'+','.join(name+' TEXT' for name in FIELDS)+
               ',form_key TEXT,edge_key TEXT,all_key TEXT,gloss_key BLOB,key_id INTEGER)')
    db.execute('INSERT INTO temp.auto_bulk_recipes('+fields+') SELECT DISTINCT '+fields+' FROM ('+query+')')
    pending=[]
    for n,lid,form,gloss in long_tasks.steps(db.execute('SELECT n,lid,match_form,match_gloss FROM temp.auto_bulk_recipes')):
        if form.strip() and not corpus.boundary_count(form):
            pending.append((*index.form_keys(form),index.gloss_bytes(auto_gloss_key(gloss,lookups.get(lid,{}))),n))
        if len(pending)>=400:
            db.executemany('UPDATE temp.auto_bulk_recipes SET form_key=?,edge_key=?,all_key=?,gloss_key=? WHERE n=?',pending);pending.clear()
    if pending:db.executemany('UPDATE temp.auto_bulk_recipes SET form_key=?,edge_key=?,all_key=?,gloss_key=? WHERE n=?',pending)
    db.execute('INSERT OR IGNORE INTO auto_match_keys('+fields+',form_key,edge_key,all_key,gloss_key) SELECT '+fields+
               ',form_key,edge_key,all_key,gloss_key FROM temp.auto_bulk_recipes WHERE form_key IS NOT NULL ORDER BY n')
    condition=' AND '.join('k.'+name+'=r.'+name for name in FIELDS)
    db.execute('UPDATE temp.auto_bulk_recipes AS r SET key_id=(SELECT k.id FROM auto_match_keys k WHERE '+condition+') WHERE form_key IS NOT NULL')
    db.execute('CREATE UNIQUE INDEX temp.auto_bulk_recipe_key ON auto_bulk_recipes('+fields+')')


def _retire(db,kind):
    number=0 if kind=='corpus' else 1
    db.execute('CREATE TEMP TABLE IF NOT EXISTS auto_match_retired(id INTEGER PRIMARY KEY)')
    db.execute('INSERT OR IGNORE INTO temp.auto_match_retired SELECT key_id FROM temp.auto_bulk_recipes WHERE key_id IS NOT NULL')
    db.execute('''INSERT OR IGNORE INTO temp.auto_match_retired SELECT p.key_id FROM temp.auto_bulk_owners s
      CROSS JOIN auto_match_owners o ON o.kind=? AND o.owner_id=s.id
      CROSS JOIN auto_match_occurrences p ON p.kind=? AND p.owner=o.id''',(number,number))
    db.execute('''DELETE FROM auto_match_occurrences WHERE kind=? AND owner IN (
      SELECT o.id FROM temp.auto_bulk_owners s JOIN auto_match_owners o ON o.kind=? AND o.owner_id=s.id)''',(number,number))
    db.execute('INSERT OR IGNORE INTO auto_match_owners(kind,owner_id) SELECT ?,id FROM temp.auto_bulk_owners',(number,))
    db.execute('''UPDATE temp.auto_bulk_owners AS o SET native=(SELECT a.id FROM auto_match_owners a
      WHERE a.kind=? AND a.owner_id=o.id)''',(number,))
    return number


def _publish(db,kind,lookups):
    _keys(db,'SELECT '+','.join(FIELDS)+' FROM temp.auto_bulk_slots',lookups)
    number=_retire(db,kind)
    condition=' AND '.join('k.'+name+'=s.'+name for name in FIELDS)
    db.execute('''INSERT INTO auto_match_occurrences SELECT ?,o.id,s.position,s.ordinal,s.unit,s.shadow,k.key_id
      FROM temp.auto_bulk_slots s CROSS JOIN temp.auto_bulk_owners b ON b.n=s.owner
      CROSS JOIN auto_match_owners o ON o.kind=? AND o.owner_id=b.id
      CROSS JOIN temp.auto_bulk_recipes k ON '''+condition+''' WHERE k.key_id IS NOT NULL''',(number,number))
    db.execute('DELETE FROM auto_match_dirty WHERE kind=? AND id IN (SELECT id FROM temp.auto_bulk_owners)',(kind,))
