"""Set-based manual cells and native corpus dictionary writings.

Independent segmentation and dictionary-derived layers retain their complete
reader. Empty writing results still retain target dependencies.
"""
from corporium import corpus
from corporium import dictionary_rows
from corporium import search_bulk
from corporium import word_structure
from collections import OrderedDict
from contextlib import closing


class WritingCache(OrderedDict):
    """Byte-bounded fallback reuse for independent segmentation and derived layers."""
    capacity=4096

    def __init__(self):
        super().__init__();self.bytes=0

    @staticmethod
    def cost(key,rows):
        return 256+sum(128+4*(len(field)+len(text)) for field,text in rows)+4*sum(len(str(v)) for v in key)

    def __setitem__(self,key,value):
        if key in self:self.bytes-=self.cost(key,self[key])
        super().__setitem__(key,value);self.bytes+=self.cost(key,value)
        while self and (len(self)>self.capacity or self.bytes>16*1024**2):self.popitem(last=False)

    def popitem(self,last=True):
        key,value=super().popitem(last=last);self.bytes-=self.cost(key,value)
        return key,value


def writing_batches(db,kind,rows):
    """Bound native subtree prefetch; one oversized definition travels alone."""
    ids=[r[0] for r in rows]
    sizes={r[0]:r[1] for r in db.execute('''SELECT target_id,count(*)*256+
      4*sum(COALESCE(length(value),0)+COALESCE(length(slot),0)) FROM dictionary_value_rows
      WHERE target_kind=? AND target_id IN ('''+','.join('?' for _ in ids)+') GROUP BY target_id',(kind,*ids))}
    pending=[];size=0
    for row in rows:
        cost=sizes.get(row[0],256)
        if pending and size+cost>4*1024**2:yield pending;pending=[];size=0
        pending.append(row);size+=cost
    if pending:yield pending


def refresh(db, scope, values):
    from corporium import annotations
    from corporium import long_tasks
    names=('owners','cells','targets','writings','writing_targets','writers')
    for name in names:db.execute('DROP TABLE IF EXISTS temp.material_bulk_'+name)
    try:
        db.execute('''CREATE TEMP TABLE material_bulk_owners(kind TEXT,owner_id TEXT,language TEXT,
          PRIMARY KEY(kind,owner_id)) WITHOUT ROWID''')
        db.execute('''INSERT INTO temp.material_bulk_owners
          SELECT d.kind,d.owner_id,COALESCE(NULLIF(s.language_id,''),t.language_id)
          FROM material_search_dirty d JOIN corpus_sentence_keys s ON s.id=d.owner_id
          JOIN texts t ON t.id=s.text_id WHERE d.kind='corpus' AND d.custom=1'''+scope+'''
          AND NOT EXISTS(SELECT 1 FROM annotation_layers l WHERE l.source='dictionary'
            AND l.language_id=COALESCE(NULLIF(s.language_id,''),t.language_id))''')
        has_writings = db.execute('SELECT 1 FROM writing_types LIMIT 1').fetchone() is not None
        has_writing_targets = False
        if has_writings:
            db.execute('CREATE TEMP TABLE material_bulk_writing_targets(target_id TEXT PRIMARY KEY) WITHOUT ROWID')
            # Match dictionary_source_leaves_v2's partial predicate so SQLite
            # seeks writing_types IDs directly instead of scanning dictionary_value_rows.
            db.execute('''INSERT INTO temp.material_bulk_writing_targets
              SELECT DISTINCT v.target_id FROM writing_types w
              CROSS JOIN dictionary_value_rows v ON v.value=w.id AND v.slot='type_id'
              WHERE v.value_type NOT IN ('object','array','null') AND v.value IS NOT NULL AND v.value<>''
                AND v.value_type='text' ''')
            has_writing_targets = db.execute('SELECT 1 FROM temp.material_bulk_writing_targets LIMIT 1').fetchone() is not None
        if has_writing_targets:
            db.execute('''WITH writing_owners AS MATERIALIZED (
                SELECT l.example_id FROM temp.material_bulk_writing_targets x CROSS JOIN independent_links l ON l.lexeme_id=x.target_id)
              INSERT INTO temp.material_bulk_owners
              SELECT d.kind,d.owner_id,e.language_id FROM material_search_dirty d
              JOIN dictionary_examples e ON e.id=d.owner_id WHERE d.kind='independent' AND d.custom=1'''+scope+'''
              AND NOT EXISTS(SELECT 1 FROM annotation_layers l WHERE l.source='dictionary' AND l.language_id=e.language_id)
              AND d.owner_id NOT IN (SELECT example_id FROM writing_owners)''')
        else:
            db.execute('''INSERT INTO temp.material_bulk_owners
              SELECT d.kind,d.owner_id,e.language_id FROM material_search_dirty d
              JOIN dictionary_examples e ON e.id=d.owner_id WHERE d.kind='independent' AND d.custom=1'''+scope+'''
              AND NOT EXISTS(SELECT 1 FROM annotation_layers l WHERE l.source='dictionary' AND l.language_id=e.language_id)''')
        chosen=' WHERE (kind,owner_id) IN (SELECT kind,owner_id FROM temp.material_bulk_owners)'
        cold_custom = db.execute('SELECT 1 FROM material_search_custom LIMIT 1').fetchone() is None
        old = set()
        if not cold_custom:
            old = {r[0] for r in db.execute('SELECT DISTINCT value_id FROM material_search_custom'+chosen)}
            for table in ('material_search_custom','material_search_custom_deps','material_search_targets'):
                db.execute('DELETE FROM '+table+chosen)
        else:
            for table in ('material_search_custom_deps','material_search_targets'):
                if db.execute('SELECT 1 FROM '+table+' LIMIT 1').fetchone():
                    db.execute('DELETE FROM '+table+chosen)

        vocab = search_bulk.Vocab(db, 'projection_search')
        normalize = corpus.normalize
        has_layers = db.execute("SELECT 1 FROM annotation_layers WHERE source IS NOT 'dictionary' LIMIT 1").fetchone() is not None
        has_writers = False
        if has_writing_targets:
            db.execute('CREATE TEMP TABLE material_bulk_writers(owner TEXT PRIMARY KEY) WITHOUT ROWID')
            db.execute('''INSERT OR IGNORE INTO temp.material_bulk_writers SELECT u.entry_id
              FROM temp.material_bulk_writing_targets x CROSS JOIN lexical_links l ON l.lexeme_id=x.target_id
              CROSS JOIN corpus_units u ON u.id=l.unit_id AND u.active=1
              JOIN temp.material_bulk_owners d ON d.kind='corpus' AND d.owner_id=u.entry_id''')
            has_writers = db.execute('SELECT 1 FROM temp.material_bulk_writers LIMIT 1').fetchone() is not None

        vocab_get = vocab.get
        def emit_rows(cursor):
            buf = []
            misses = []
            def flush():
                if not buf:
                    return
                vocab.flush()
                if misses:
                    ids = vocab.resolve_many(misses)
                    rows = [(k, o, f, w, org, v if type(v) is int else ids[v], raw) for k, o, f, w, org, v, raw in buf]
                    misses.clear()
                else:
                    rows = buf
                db.executemany('INSERT OR IGNORE INTO material_search_custom VALUES(?,?,?,?,?,?,?)', rows)
                buf.clear()
                long_tasks.checkpoint()
            for row in cursor:
                raw = row[5]
                norm = raw if raw.isascii() else normalize(raw, True)
                vid = vocab_get(norm)
                if vid is None:
                    misses.append(norm)
                    buf.append((row[0], row[1], row[2], row[3], row[4], norm, raw))
                else:
                    buf.append((row[0], row[1], row[2], row[3], row[4], vid, raw))
                if len(buf) >= 16384 or len(misses) >= 8192:
                    flush()
            flush()

        if has_layers:
            with closing(db.cursor()) as cur:
                cur.row_factory = None
                for kind in ('corpus', 'independent'):
                    if kind == 'corpus':
                        word = "LEFT JOIN corpus_units w ON w.id=c.unit_id AND w.entry_id=c.record_id AND w.kind='word' AND w.active=1"
                        identity = 'w.id'
                    else:
                        word = 'LEFT JOIN independent_words w ON w.example_id=c.record_id AND w.word_id=c.unit_id'
                        identity = 'w.word_id'
                    # d is scanned in PK(kind, owner_id) order; emitting directly avoids
                    # materializing a temporary cells table, DISTINCT, and ORDER BY sort.
                    cursor = cur.execute(f'''SELECT d.kind,c.record_id,'layer:'||c.layer_id,
                        CASE WHEN l.anchor='word' THEN w.position ELSE -1 END,'cell',c.value
                      FROM temp.material_bulk_owners d CROSS JOIN annotation_cells c ON c.owner_kind=d.kind AND c.record_id=d.owner_id
                      JOIN annotation_layers l ON l.id=c.layer_id AND l.language_id=d.language {word}
                      WHERE d.kind=? AND l.source IS NOT 'dictionary' AND c.value<>''
                        AND ((l.anchor='word' AND {identity} IS NOT NULL) OR (l.anchor IS NOT 'word' AND c.unit_id=?))''',
                        (kind, annotations.SENTENCE))
                    emit_rows(cursor)

        if has_writers:
            db.execute('''CREATE TEMP TABLE material_bulk_targets(owner TEXT,word INTEGER,target TEXT,language TEXT)''')
            # Native dictionary-write triggers also queue linked owners when a
            # definition acquires its first writing. Owners with any writing retain
            # all their target dependencies, including targets without spellings.
            db.execute('''INSERT INTO temp.material_bulk_targets SELECT DISTINCT d.owner_id,COALESCE(p.position,u.position),l.lexeme_id,d.language
              FROM temp.material_bulk_writers a CROSS JOIN corpus_units u ON u.entry_id=a.owner AND u.active=1
              CROSS JOIN lexical_links l ON l.unit_id=u.id
              CROSS JOIN temp.material_bulk_owners d ON d.kind='corpus' AND d.owner_id=u.entry_id
              LEFT JOIN corpus_units p ON p.id=u.parent_id
              WHERE EXISTS(SELECT 1 FROM writing_types w WHERE w.language_id=d.language)''')
            db.execute('CREATE INDEX temp.material_bulk_targets_key ON material_bulk_targets(target,language)')
            db.execute('CREATE TEMP TABLE material_bulk_writings(target TEXT,language TEXT,field TEXT,text TEXT)')
            types={r[0]:r[1] for r in db.execute('SELECT id,language_id FROM writing_types')}
            for kind,table in (('lexeme','lexemes'),('morpheme','morphemes')):
                cursor=db.execute(f'''SELECT DISTINCT t.target,t.language FROM temp.material_bulk_targets t
                  JOIN {table} e ON e.id=t.target AND e.language_id=t.language ORDER BY t.target,t.language''')
                batches=(part for chunk in search_bulk.batches(cursor,limit=200) for part in writing_batches(db,kind,chunk))
                for batch in batches:
                    bodies=dictionary_rows.subtrees(db,kind,(r[0] for r in batch),('orthographies','writings','word_structure'))
                    def writings():
                        for target,language in batch:
                            body=bodies.get(target,{})
                            if kind=='morpheme' and body.get('orthographies') is None:body['orthographies']=body.get('writings') or []
                            for w in (*body.get('orthographies',[]),*body.get('writings',[]),*word_structure.writing_rows(body)):
                                if types.get(w.get('type_id'))==language and w.get('text',''):
                                    yield target,language,'writing:'+w['type_id'],w['text']
                    db.executemany('INSERT INTO temp.material_bulk_writings VALUES(?,?,?,?)',writings())
            db.execute("INSERT OR IGNORE INTO material_search_targets SELECT DISTINCT target,'corpus',owner FROM temp.material_bulk_targets WHERE target IS NOT NULL AND target<>''")
            cursor = db.execute('''SELECT 'corpus',t.owner,COALESCE(w.field,''),COALESCE(t.word,-1),'writing',w.text
              FROM temp.material_bulk_writings w JOIN temp.material_bulk_targets t ON t.target=w.target AND t.language=w.language
              ORDER BY t.owner,w.field,t.word''')
            emit_rows(cursor)

        vocab.flush()
        db.execute('DELETE FROM material_search_dirty'+chosen+' AND basic=0')
        db.execute('UPDATE material_search_dirty SET custom=0'+chosen)
        values.release(old)
    finally:
        for name in names:db.execute('DROP TABLE IF EXISTS temp.material_bulk_'+name)
