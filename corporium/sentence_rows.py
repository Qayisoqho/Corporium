"""SQLite source rows for sentence text and ordered word cells."""
import json
import sqlite3
from itertools import islice
from collections import OrderedDict
from corporium import record_sources
from corporium import word_values


TABLES = {'corpus': 'entries', 'independent': 'dictionary_examples'}
FIELDS = ('original', 'ipa', 'translation', 'source', 'notes', 'language_id',
          'grammaticality', 'function', 'raw', 'line', 'edited', 'language_notes', 'text_notes')
DISPLAY_FIELDS = ('ipa','translation','notes','edited')


def _select_header(kind, table, condition):
    present = '+'.join(f"(json_type(e.body,'$.{key}') IS NOT NULL)*{1 << i}"
                       for i, key in enumerate(FIELDS))
    fields = ','.join(f"json_extract(e.body,'$.{key}')" for key in FIELDS)
    keys = (*FIELDS, 'words', 'targets') if kind=='independent' else (*FIELDS, 'words')
    removed = ','.join(f"'$.{key}'" for key in keys)
    return f"""SELECT '{kind}',e.id,{present},json_type(e.body,'$.edited'),
        {fields},json_remove(e.body,{removed}) FROM {table} e {condition}"""


def _select_words(kind, table, condition):
    return f"""SELECT '{kind}',e.id,CAST(w.key AS INTEGER),
        w.value->>'$.form',w.value->>'$.gloss',json_remove(w.value,'$.form','$.gloss')
        FROM {table} e,json_each(e.body,'$.words') w {condition}"""


def initialize(db):
    record_sources.initialize(db)
    _initialize_corpus_keys(db)
    columns = ','.join(key + (' INTEGER' if key in ('line','edited') else ' TEXT') for key in FIELDS)
    db.execute(f'''CREATE TABLE IF NOT EXISTS sentence_text_rows(
        kind TEXT NOT NULL,owner_id TEXT NOT NULL,present INTEGER NOT NULL,edited_type TEXT,
        {columns},extra TEXT NOT NULL,PRIMARY KEY(kind,owner_id)) WITHOUT ROWID''')
    db.execute('''CREATE TABLE IF NOT EXISTS sentence_word_rows(
        kind TEXT NOT NULL,owner_id TEXT NOT NULL,position INTEGER NOT NULL,
        form TEXT,gloss TEXT,extra TEXT NOT NULL,PRIMARY KEY(kind,owner_id,position)) WITHOUT ROWID''')
    db.execute('''CREATE INDEX IF NOT EXISTS sentence_word_form ON sentence_word_rows(kind,form COLLATE NOCASE,owner_id,position)''')
    for kind, table in TABLES.items():
        events = ('DELETE',) if record_sources.native(db) else ('INSERT','UPDATE OF body,id','DELETE')
        for event in events:
            suffix = event.split()[0].lower()
            ref = 'OLD' if suffix == 'delete' else 'NEW'
            ids = '(OLD.id,NEW.id)' if suffix == 'update' else f'({ref}.id)'
            remove = ''.join(f"DELETE FROM {t} WHERE kind='{kind}' AND owner_id IN {ids};"
                             for t in ('sentence_text_rows','sentence_word_rows'))
            when = ''
            if suffix != 'delete':
                when = ' WHEN NOT '+record_sources.is_native(table,'NEW.id')
                if suffix == 'update':
                    when += ' AND (OLD.body IS NOT NEW.body OR OLD.id IS NOT NEW.id)'
            name=f'sentence_rows_{table}_{suffix}'
            sql=f'CREATE TRIGGER {name} AFTER {event} ON {table}{when} BEGIN {remove} END'
            previous=db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?",(name,)).fetchone()
            if previous and previous[0]==sql:continue
            if previous:db.execute('DROP TRIGGER '+name)
            db.execute(sql)


def _initialize_corpus_keys(db):
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='corpus_sentence_keys'").fetchone()
    native = record_sources.native(db)
    project = ("SELECT e.id,e.text_id,e.position,NULLIF(s.language_id,'') FROM entries e "
               "JOIN sentence_text_rows s ON s.kind='corpus' AND s.owner_id=e.id" if native else
               "SELECT e.id,e.text_id,e.position,NULLIF(json_extract(e.body,'$.language_id'),'') FROM entries e")
    if not exists:
        db.execute('''CREATE TABLE corpus_sentence_keys(
            id TEXT PRIMARY KEY,text_id TEXT,position INTEGER,language_id TEXT) WITHOUT ROWID''')
        # The search scope already holds the narrow fields in prepared projects.
        # Do not read every old sentence at startup just to prepare evidence.
        if native:
            db.execute('INSERT INTO corpus_sentence_keys '+project)
        elif db.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('sentence_scope_records','sentence_scope_dirty')").fetchone()[0]==2:
            db.execute("""INSERT INTO corpus_sentence_keys
                SELECT r.id,r.text_id,r.position,NULLIF(json_extract(r.body,'$.language_id'),'')
                FROM sentence_scope_records r WHERE r.kind='corpus' AND NOT EXISTS
                (SELECT 1 FROM sentence_scope_dirty d WHERE d.kind=r.kind AND d.id=r.id)""")
    for event in ('INSERT','UPDATE' if native else 'UPDATE OF body,id,text_id,position','DELETE'):
        suffix = event.split()[0].lower()
        remove = 'DELETE FROM corpus_sentence_keys WHERE id=OLD.id;' if suffix!='insert' else ''
        insert = ('INSERT INTO corpus_sentence_keys '+project+' WHERE e.id=NEW.id '
                  'ON CONFLICT(id) DO UPDATE SET text_id=excluded.text_id,position=excluded.position,language_id=excluded.language_id;'
                  if suffix!='delete' else '')
        change = record_sources.change_sql(db,'entries',record_sources.SCOPE)
        when = (f' WHEN OLD.id IS NOT NEW.id OR {change} OR OLD.text_id IS NOT NEW.text_id '
                'OR OLD.position IS NOT NEW.position' if suffix=='update' else '')
        record_sources.trigger(db,f'sentence_rows_corpus_keys_{suffix}',f'AFTER {event} ON entries{when} BEGIN {remove}{insert} END')


def corpus_keys(db, target):
    """Use the narrow order and language keys for a single dictionary target."""
    if record_sources.native(db):
        return 'corpus_sentence_keys'
    from corporium import material_search_index
    if not db.in_transaction:
        db.execute('BEGIN')
    complete = db.execute('SELECT (SELECT count(*) FROM corpus_sentence_keys)='
                          '(SELECT count(*) FROM entries)').fetchone()[0]
    if complete:
        return 'corpus_sentence_keys'
    missing = """FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id
        LEFT JOIN corpus_sentence_keys k ON k.id=u.entry_id
        WHERE l.lexeme_id=? AND k.id IS NULL"""
    live = ' AND EXISTS(SELECT 1 FROM entries e WHERE e.id=u.entry_id)'
    if db.execute('SELECT 1 '+missing+live+' LIMIT 1',(target,)).fetchone():
        try:
            with material_search_index.preparing(db):
                db.execute("""INSERT INTO corpus_sentence_keys
                    SELECT e.id,e.text_id,e.position,NULLIF(json_extract(e.body,'$.language_id'),'')
                    FROM (SELECT DISTINCT u.entry_id """+missing+') m JOIN entries e ON e.id=m.entry_id',(target,))
        except material_search_index.Unavailable:
            return "(SELECT id,text_id,position,NULLIF(json_extract(body,'$.language_id'),'') language_id FROM entries)"
    return 'corpus_sentence_keys'


def drop_backup_indexes(db):
    for kind, table in TABLES.items():
        for suffix in ('insert','update','delete'):
            db.execute(f'DROP TRIGGER IF EXISTS sentence_rows_{table}_{suffix}')
    for suffix in ('insert','update','delete'):
        db.execute(f'DROP TRIGGER IF EXISTS sentence_rows_corpus_keys_{suffix}')
    db.execute('DROP TABLE IF EXISTS corpus_sentence_keys')


def decode_header(row):
    body = json.loads(row['extra']) if row['extra']!='{}' else {}
    for i, key in enumerate(FIELDS):
        if row['present'] & (1 << i):
            body[key] = bool(row[key]) if key=='edited' and row['edited_type'] in ('true','false') else row[key]
    return body


def headers(db,kind,ids):
    if not ids:return {}
    marks=','.join('?' for _ in ids)
    return {row['owner_id']:decode_header(row) for row in db.execute(
        f'SELECT * FROM sentence_text_rows WHERE kind=? AND owner_id IN ({marks})',[kind,*ids])}


def decode_word(row, db=None, *, reader=None):
    word = word_values.read(db, row['extra'], reader=reader)
    word.update(form=row['form'],gloss=row['gloss'])
    return word


def word_rows(db,kind,ids,*,semantic=False,immutable_inputs=False):
    """Read the effective source slots without sentence headers or target drafts."""
    marks=','.join('?' for _ in ids)
    scope=f'WHERE w.kind=? AND w.owner_id IN ({marks}) ORDER BY w.owner_id,w.position'
    if kind=='corpus':
        identity = word_values.field('w.extra', 'annotation_id') if word_values.enabled(db) else "w.extra->>'$.annotation_id'"
        query=f"""SELECT w.owner_id,w.position,w.form,w.gloss,w.extra,{identity} annotation_id
                 FROM sentence_word_rows w """
    else:
        from corporium import independent_annotations
        form,gloss,identity,override=independent_annotations.override_sql(db)
        extra=independent_annotations.frozen_sql(db)
        identity_source = word_values.field('w.extra', 'annotation_id') if word_values.enabled(db) else "w.extra->>'$.annotation_id'"
        plain = 'w.extra' if word_values.enabled(db) else "json_remove("+extra+",'$.annotation_id','$.unit_id')"
        if word_values.enabled(db):
            plain = f'CASE WHEN NOT {independent_annotations.has_frozen_sql(db)} THEN w.extra ELSE json_remove({extra},\'$.annotation_id\',\'$.unit_id\') END'
        query=f"""SELECT w.owner_id,w.position,
            CASE WHEN o.position IS NULL THEN w.form ELSE {form} END form,
            CASE WHEN o.position IS NULL THEN w.gloss ELSE {gloss} END gloss,
            CASE WHEN o.position IS NULL THEN {plain}
                ELSE json_remove({override},'$.form','$.gloss','$.annotation_id','$.unit_id') END extra,
            CASE WHEN o.position IS NULL THEN {identity_source} ELSE {identity} END annotation_id
            FROM sentence_word_rows w LEFT JOIN independent_word_overrides o ON o.example_id=w.owner_id AND o.position=w.position """
    reader = word_values.Values(db) if word_values.enabled(db) else None
    cursor=db.execute(query+scope,[kind,*ids])
    while batch:=cursor.fetchmany(256):
        if reader:reader.prime((row['extra'] for row in batch if isinstance(row['extra'],int)),references=semantic)
        for row in batch:
            if reader and isinstance(row['extra'], int):
                row = dict(row)
                row['extra'] = word_values.Reference(row['extra'], reader,semantic=semantic,_current=immutable_inputs)
            yield row


def read(db, kind, ids):
    """Load only the requested owners, using SQL expansion to prepare old rows."""
    if not ids:
        return {}
    from corporium import material_search_index
    if not db.in_transaction:
        db.execute('BEGIN')
    table = TABLES[kind]
    ids = list(dict.fromkeys(ids))
    marks = ','.join('?' for _ in ids)
    scope = f'WHERE kind=? AND owner_id IN ({marks})'
    try:
        headers = list(db.execute('SELECT * FROM sentence_text_rows '+scope,[kind,*ids]))
    except sqlite3.OperationalError as exc:
        if 'no such table: sentence_text_rows' not in str(exc):
            raise
        # The oldest schema's unit migration runs before the sentence tables exist.
        return {r['id']:json.loads(r['body']) for r in db.execute(
            f'SELECT id,body FROM {table} WHERE id IN ({marks}) AND body IS NOT NULL',ids)}
    missing = set(ids) - {r['owner_id'] for r in headers}
    fallback = []
    if missing and not record_sources.native(db):
        condition = 'WHERE e.id IN ('+','.join('?' for _ in missing)+') AND e.body IS NOT NULL'
        header = _select_header(kind,table,condition)
        words = _select_words(kind,table,condition)
        try:
            with material_search_index.preparing(db):
                db.execute('INSERT INTO sentence_text_rows '+header,list(missing))
                db.execute('INSERT INTO sentence_word_rows '+words,list(missing))
            headers.extend(db.execute('SELECT * FROM sentence_text_rows WHERE kind=? AND owner_id IN ('+
                                      ','.join('?' for _ in missing)+')',[kind,*missing]))
        except material_search_index.Unavailable:
            names = ('kind','owner_id','present','edited_type',*FIELDS,'extra')
            headers.extend(dict(zip(names,r)) for r in db.execute(header,list(missing)))
            fallback = [dict(zip(('kind','owner_id','position','form','gloss','extra'),r))
                        for r in db.execute(words+' ORDER BY e.id,CAST(w.key AS INTEGER)',list(missing))]
    result = {}
    for row in headers:
        body = decode_header(row)
        body['words'] = []
        result[row['owner_id']] = body
    word_rows = db.execute('SELECT * FROM sentence_word_rows '+scope+' ORDER BY owner_id,position',[kind,*ids])
    reader = word_values.Values(db) if word_values.enabled(db) else None
    for rows in (word_rows,fallback):
        iterator=iter(rows)
        def batches(batch):
            # Split by the actual graph budget, not a fixed small word count.
            # A single oversized word keeps the ordinary complete reader.
            if reader and not reader.prime((row['extra'] for row in batch if isinstance(row['extra'],int)),values=True) and len(batch)>1:
                middle=len(batch)//2
                yield from batches(batch[:middle]);yield from batches(batch[middle:])
            else:yield batch
        while block:=list(islice(iterator,200)):
          for batch in batches(block):
            for row in batch:
                if reader and isinstance(row['extra'],int):
                    # No caller can write or roll back before this batch returns.
                    word=reader._read_current(row['extra'])
                    word.update(form=row['form'],gloss=row['gloss'])
                else:
                    word=decode_word(row,db,reader=reader)
                result[row['owner_id']]['words'].append(word)
    if kind=='independent':
        from corporium import independent_annotations
        for (owner,position),value in independent_annotations.frozen_for_owners(db,ids).items():
            result[owner]['words'][position]['gloss_frozen']=value
    return result


def one(db, kind, owner):
    return read(db,kind,[owner]).get(owner)


def count_inputs(db,kind,ids,*,_roots=None):
    """Read the columns used by word/MPW counts; retain full structural cases.

    This private statistics input is never an editor or source-write document.
    Independent structural evidence still uses the complete original reader.
    """
    if not word_values.enabled(db):return read(db,kind,ids)
    # Counts consume these header fields only. Transcripts, source drafts and
    # translations are fetched by read() below for structural exceptions.
    marks=','.join('?' for _ in ids)
    names=('language_id','grammaticality')
    result={row['owner_id']:{key:row[key] for key in names if row['present'] & (1<<FIELDS.index(key))}
            for row in db.execute('SELECT owner_id,present,language_id,grammaticality FROM sentence_text_rows '
                                  f'WHERE kind=? AND owner_id IN ({marks})',(kind,*ids))}
    for body in result.values():body['words']=[]
    full=set()
    marks=','.join('?' for _ in ids)
    if kind=='independent':
        from corporium import independent_annotations
        if not independent_annotations.enabled(db):return read(db,kind,ids)
        full.update(row[0] for row in db.execute('''SELECT DISTINCT example_id FROM independent_links
          WHERE (word_position IS NOT NULL OR ref_form IS NOT NULL OR ref_snapshot IS NOT NULL)
          AND example_id IN ('''+marks+')',ids))
    slim=[owner for owner in ids if owner not in full]
    if slim:
        punctuation=1<<word_values.FIELDS.index('punctuation')
        punctuation_form=1<<word_values.FIELDS.index('punctuation_form')
        sql='''SELECT w.*,p.id property_id,p.present,p.punctuation,p.punctuation_form,p.source_id
          FROM sentence_word_rows w LEFT JOIN word_value_profiles p ON p.id=w.extra
          WHERE w.kind=? AND w.owner_id IN ('''+','.join('?' for _ in slim)+') ORDER BY w.owner_id,w.position'
        rows=list(db.execute(sql,(kind,*slim)))
        cache=_roots if _roots is not None else OrderedDict()
        roots={row['source_id'] for row in rows if row['property_id'] is not None and row['present'] & (punctuation|punctuation_form)!=(punctuation|punctuation_form)}
        masks={root:cache.get(root,0) for root in roots}
        missing=[root for root in roots if root not in cache]
        for start in range(0,len(missing),200):
            batch=missing[start:start+200]
            for parent,slot in db.execute('''SELECT parent_id,slot FROM word_value_edges
              WHERE parent_id IN ('''+','.join('?' for _ in batch)+") AND slot IN ('punctuation','punctuation_form')",batch):
                masks[parent]|=punctuation if slot=='punctuation' else punctuation_form
        for root in roots:
            cache[root]=masks[root]
            cache.move_to_end(root)
            while len(cache)>8192:cache.popitem(last=False)
        for row in rows:
            if row['property_id'] is None:raise ValueError('词格的属性记录已不存在')
            if masks.get(row['source_id'],0) & ~row['present']:full.add(row['owner_id'])
            word=dict(form=row['form'],gloss=row['gloss'])
            if row['present'] & punctuation:
                word['punctuation']=None if row['punctuation'] is None else bool(row['punctuation'])
            if row['present'] & punctuation_form:word['punctuation_form']=row['punctuation_form']
            result[row['owner_id']]['words'].append(word)
    if full:result.update(read(db,kind,list(full)))
    return result


def for_counts(db,kind,rows,*,_roots=None):
    iterator=iter(rows)
    roots=_roots if _roots is not None else OrderedDict()
    while batch:=list(islice(iterator,200)):
        bodies=count_inputs(db,kind,[row['id'] for row in batch],_roots=roots)
        if kind=='independent':
            from corporium import independent_links
            independent_links.source_bodies(db,bodies)
        for row in batch:yield dict(row,body=bodies[row['id']])


def backup_json(db,kind):
    """Encode ordered native sentences in the established portable row format."""
    table=TABLES[kind]
    columns=record_sources.META[table]
    fields=[]
    absent=[]
    for i,key in enumerate(FIELDS):
        value='s.'+key
        if key=='edited':
            value="CASE WHEN s.edited_type IN ('true','false') THEN json(CASE WHEN s.edited THEN 'true' ELSE 'false' END) ELSE s.edited END"
        fields.append(f"'$.{key}',{value}")
        # The array-append path cannot address a member of this object.
        absent.append(f"CASE WHEN s.present & {1 << i} THEN '$[#]' ELSE '$.{key}' END")
    extra = word_values.json_sql(db, 'w.extra')
    words=f"""(SELECT json_group_array(json(word)) FROM (
          SELECT json_set({extra},'$.form',w.form,'$.gloss',w.gloss) word
          FROM sentence_word_rows w WHERE w.kind=s.kind AND w.owner_id=s.owner_id ORDER BY w.position))"""
    body=f"json_remove(json_set(s.extra,{','.join(fields)},'$.words',json({words})),{','.join(absent)})"
    metadata=','.join(f"'{name}',e.{name}" for name in columns)
    # Non-JSON extensions and rare SQLite real values keep the Python path so
    # the backup never normalizes or rounds a stored value accidentally.
    frozen=''
    if kind=='independent':
        from corporium import independent_annotations
        if independent_annotations.enabled(db):
            frozen=f'AND NOT EXISTS(SELECT 1 FROM {independent_annotations.FROZEN_VALUES} f WHERE f.owner_id=e.id)'
    query=f'''SELECT e.rowid,e.id,CASE WHEN s.owner_id IS NOT NULL AND json_valid(s.extra) {frozen}
          AND typeof(s.line)!='real' AND typeof(s.edited)!='real' AND NOT EXISTS(
              SELECT 1 FROM sentence_word_rows w WHERE w.kind=s.kind AND w.owner_id=s.owner_id
                  AND NOT json_valid({extra}))
          THEN json_object('rowid',e.rowid,{metadata},'body',{body}||'') END encoded
        FROM {table} e LEFT JOIN sentence_text_rows s ON s.kind=? AND s.owner_id=e.id ORDER BY e.rowid'''
    for rowid,owner,encoded in db.execute(query,(kind,)):
        if encoded is not None:
            yield encoded
            continue
        source=one(db,kind,owner)
        if source is None:raise ValueError('备份时未找到句子正文')
        row=db.execute('SELECT rowid,'+','.join(columns)+' FROM '+table+' WHERE rowid=?',(rowid,)).fetchone()
        yield json.dumps(record_sources.portable_row(dict(row,body=source)),ensure_ascii=False)


def audit_inputs(db,kind,ids,*,full_header=False):
    """Read fields used by the tag audit, omitting transcripts and translations."""
    marks=','.join('?' for _ in ids)
    result=headers(db,kind,ids) if full_header else {}
    cursor=db.cursor()
    cursor.row_factory=None
    for owner,language,source,extra in (() if full_header else cursor.execute(
            f'SELECT owner_id,language_id,source,extra FROM sentence_text_rows WHERE kind=? AND owner_id IN ({marks})',
            (kind,*ids))):
        detail=json.loads(extra) if extra!='{}' else {}
        body={key:detail[key] for key in ('reduplications','orphaned_morphology','gloss_revision',
                                         '_gloss_active_bindings') if key in detail}
        result[owner]=dict(body,language_id=language,source=source,ipa='',translation='',words=[])
    if full_header:
        for body in result.values():body['words']=[]
    common={};common_bytes=0
    reader=word_values.Values(db) if word_values.enabled(db) else None
    sql=f'''SELECT owner_id,form,gloss,extra FROM sentence_word_rows WHERE kind=? AND owner_id IN ({marks}) ORDER BY owner_id,position'''
    rows=cursor.execute(sql,(kind,*ids))
    while batch:=rows.fetchmany(200):
        if reader:reader.prime(extra for _,_,_,extra in batch if isinstance(extra,int))
        for owner,form,gloss,extra in batch:
            fields=common.get(extra)
            if fields is None:
                fields=reader.audit_current(extra) if reader and isinstance(extra,int) else word_values.read(db,extra)
                # One bounded source read has no callbacks or intervening source
                # writes. Shared profiles can reuse their input fields here;
                # each public word still receives its own top-level container.
                if len(common)<128:
                    cost=512+8*len(repr(fields))
                    if common_bytes+cost<=4*1024**2:common[extra]=fields;common_bytes+=cost
            value=word_values._copy(fields);value.update(form=form,gloss=gloss)
            result[owner]['words'].append(value)
    if kind=='independent':
        from corporium import independent_annotations
        for (owner,position),value in independent_annotations.frozen_for_owners(db,ids).items():
            result[owner]['words'][position]['gloss_frozen']=value
    return result


SEARCH_FIELDS = ('ipa', 'translation', 'notes', 'language_notes', 'text_notes', 'original')


def search_values(db, kind, ids, *, forms=True):
    """Read the scalar search fields and word forms without expanding analyses."""
    if not ids:
        return {}
    scope = 'WHERE s.kind=? AND s.owner_id IN ('+','.join('?' for _ in ids)+')'
    fields = ','.join(SEARCH_FIELDS)
    result = {}
    for row in db.execute('SELECT owner_id,present,'+fields+' FROM sentence_text_rows s '+scope,[kind,*ids]):
        result[row['owner_id']] = {key:row[key] for key in SEARCH_FIELDS if row['present'] & (1 << FIELDS.index(key))}
        result[row['owner_id']]['words'] = []
    if not forms:
        return result
    independent = kind == 'independent'
    native_identity = word_values.field('s.extra', 'annotation_id') if word_values.enabled(db) else "s.extra->>'$.annotation_id'"
    word_id = 'w.word_id' if independent else native_identity
    join = ('LEFT JOIN independent_words w ON w.example_id=s.owner_id AND w.position=s.position ' if independent else '')
    if independent:
        from corporium import association_rows
        if association_rows.enabled(db):
            # A LEFT JOIN to the compatibility view materializes every
            # independent word for each small owner batch. Its native identity
            # is this very profile column, so read only the selected profiles.
            word_id='p.annotation_id'
            join='LEFT JOIN word_value_profiles p ON p.id=s.extra '
    for row in db.execute('SELECT s.owner_id,s.position,s.form,'+word_id+' annotation_id FROM sentence_word_rows s '
                          +join+scope+' ORDER BY s.owner_id,s.position',[kind,*ids]):
        result[row['owner_id']]['words'].append(dict(form=row['form'],annotation_id=row['annotation_id']))
    return result


def _header(body):
    present = sum(1 << i for i,key in enumerate(FIELDS) if key in body)
    edited = body.get('edited')
    edited_type = ('true' if edited else 'false') if isinstance(edited,bool) else None
    extra = {key:value for key,value in body.items() if key not in (*FIELDS,'words')}
    return (present,edited_type,*(body.get(key) for key in FIELDS),
            json.dumps(extra,ensure_ascii=False,separators=(',',':')))


def _write_rows(db, kind, owner, body, previous):
    columns = ('present','edited_type',*FIELDS,'extra')
    header = _header(body)
    if previous is None or header != _header(previous):
        names = ','.join(columns)
        db.execute(f'''INSERT INTO sentence_text_rows(kind,owner_id,{names}) VALUES(
            {','.join('?' for _ in range(len(columns)+2))}) ON CONFLICT(kind,owner_id) DO UPDATE SET
            {','.join(f'{key}=excluded.{key}' for key in columns)}''',(kind,owner,*header))
    old_words = previous.get('words',[]) if previous else []
    new_words = body.get('words',[])
    changed = [(i,w) for i,w in enumerate(new_words) if i>=len(old_words) or old_words[i]!=w]
    from corporium import independent_annotations
    typed = kind=='independent' and independent_annotations.enabled(db)
    excluded = ('form','gloss','gloss_frozen') if typed else ('form','gloss')
    values = word_values.Values(db) if word_values.enabled(db) else None
    def extra_value(word):
        extra = {key:value for key,value in word.items() if key not in excluded}
        return values.store(extra) if values else json.dumps(extra,ensure_ascii=False,separators=(',',':'))
    db.executemany('''INSERT INTO sentence_word_rows VALUES(?,?,?,?,?,?)
        ON CONFLICT(kind,owner_id,position) DO UPDATE SET form=excluded.form,gloss=excluded.gloss,extra=excluded.extra''',
        [(kind,owner,i,w['form'],w['gloss'],extra_value(w)) for i,w in changed])
    if typed:
        from corporium.source_schema import same_value
        for i,w in changed:
            prior=old_words[i] if i<len(old_words) else {}
            if ('gloss_frozen' in w or 'gloss_frozen' in prior) and (
                    ('gloss_frozen' in w)!=('gloss_frozen' in prior) or
                    not same_value(w.get('gloss_frozen'),prior.get('gloss_frozen'))):
                independent_annotations.write_frozen(db,owner,i,w,prior)
    if len(new_words)<len(old_words):
        db.execute('DELETE FROM sentence_word_rows WHERE kind=? AND owner_id=? AND position>=?',
                   (kind,owner,len(new_words)))
    if kind=='independent' and (changed or len(new_words)<len(old_words)):
        _update_independent_slots(db,owner,changed,old_words,len(new_words))


def _update_independent_slots(db, owner, changed, previous, count):
    from corporium.source_schema import same_value
    from corporium import independent_links

    # Stable slot identities do not need a write when only the label changes.
    identities=[(owner,i,w.get('annotation_id')) for i,w in changed
                if i>=len(previous) or previous[i].get('annotation_id')!=w.get('annotation_id')]
    from corporium import association_rows
    if identities and not association_rows.word_view(db):
        db.executemany('''INSERT INTO independent_words(example_id,position,word_id) VALUES(?,?,?)
            ON CONFLICT(example_id,position) DO UPDATE SET word_id=excluded.word_id
            WHERE word_id IS NOT excluded.word_id''',identities)
    # Only actual overlays carry a source snapshot. Compare its values when
    # replaying a word edit, so object key order cannot retire an overlay.
    if changed:
        words=dict(changed)
        overlays=independent_links.overrides(db,[owner],list(words))
        stale=[(row['id'],) for row in overlays
               if not same_value(words[row['position']],independent_links.word_value(row['source']))]
        if stale:db.executemany('DELETE FROM independent_word_overrides WHERE id=?',stale)
    if count<len(previous):
        for table in ('independent_words','independent_word_overrides'):
            if table=='independent_words' and association_rows.word_view(db):continue
            db.execute(f'DELETE FROM {table} WHERE example_id=? AND position>=?',(owner,count))


def write(db, kind, owner, body, *, columns=None, insert=False, bump=True, only_changed=False, previous=None):
    """Write changed sentence fields and word rows in the caller's transaction."""
    table = TABLES[kind]
    source = {key:value for key,value in body.items() if key!='targets'} if kind=='independent' else body
    if not insert and previous is None:
        previous = one(db,kind,owner)
    if only_changed and previous==source and not columns:
        return source
    record_sources.publish(db,table,owner,source,previous,columns or {},
                           apply_rows=lambda: _write_rows(db,kind,owner,source,previous),
                           insert=insert,bump=bump)
    return source


def write_display_batch(db,kind,changes):
    """Write prevalidated display fields and keep the ordinary journal images."""
    assert record_sources.mode(db) in ('single','drop')
    table = TABLES[kind]
    bits = {key:1 << FIELDS.index(key) for key in DISPLAY_FIELDS}
    mask = sum(bits.values())
    columns = ','.join(key+'=?' for key in DISPLAY_FIELDS)
    with record_sources.writing_batch(db,table,{owner:(before,after) for owner,before,after,_ in changes}):
        def headers():
            for owner,_,body,_ in changes:
                edited = body.get('edited')
                edited_type = ('true' if edited else 'false') if type(edited) is bool else None
                present = sum(bit for key,bit in bits.items() if key in body)
                yield (mask,present,*(body.get(key) for key in DISPLAY_FIELDS),edited_type,kind,owner)

        db.executemany(f'''UPDATE sentence_text_rows SET present=(present & ~?) | ?,{columns},edited_type=?
                            WHERE kind=? AND owner_id=?''',headers())
        db.executemany(f'UPDATE {table} SET revision=max(revision,?)+1 WHERE id=?',
                       ((revision,owner) for owner,_,_,revision in changes))


def write_corpus_batch(db,changes):
    """Apply validated sentence updates whose identity and text placement stay fixed."""
    assert record_sources.mode(db) in ('single','drop')
    with record_sources.writing_batch(db,'entries',{owner:(before,after) for owner,before,after,_ in changes}):
        for owner,before,after,_ in changes:
            _write_rows(db,'corpus',owner,after,before)
        db.executemany('UPDATE entries SET revision=max(revision,?)+1 WHERE id=?',
                       ((revision,owner) for owner,_,_,revision in changes))
