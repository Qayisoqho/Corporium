"""Typed incremental count results with immutable generation references.

Sentence facts remain the rule authority. This store shares immutable fact
versions and changes only affected membership/frequency rows. Old generations
remain readable for saved results; new runs never serialize an internal document.
"""
from collections import Counter,defaultdict
from hashlib import sha256
import json
import math
import unicodedata
import uuid

from corporium import corpus_statistics
from corporium import derived_state
from corporium import long_tasks
from corporium import native_projection
from corporium import record_sources
from corporium import statistics_facts

VERSION=2
PREFIX='sqlite-counts-v2:'
LEGACY_PREFIX='sqlite-counts-v1:'
READ_PREFIXES=(PREFIX,LEGACY_PREFIX)
VALUE_PREFIX='sqlite-analysis-v1:'


def initialize(db):
    from corporium import save_validation
    prior=save_validation.snapshot(db);schema=db.execute('PRAGMA main.schema_version').fetchone()[0]
    record_sources.schema_sql(db,'''
      CREATE TABLE IF NOT EXISTS count_sql_profiles(id TEXT PRIMARY KEY,language TEXT,token BLOB,epoch INTEGER,generation INTEGER,incarnation TEXT);
      CREATE TABLE IF NOT EXISTS count_sql_versions(id INTEGER PRIMARY KEY,kind TEXT,owner TEXT,epoch INTEGER,incarnation TEXT,
        text_id TEXT,owner_language TEXT,language TEXT,position INTEGER,source_order INTEGER,text_order INTEGER,
        excluded INTEGER,targets INTEGER,grammaticality TEXT,morphemes INTEGER,slots INTEGER,clitics INTEGER,
        ready INTEGER NOT NULL DEFAULT 0,morph_words INTEGER NOT NULL DEFAULT 0,root_words INTEGER NOT NULL DEFAULT 0,
        UNIQUE(kind,owner,incarnation,epoch));
      CREATE TABLE IF NOT EXISTS count_sql_form_values(form TEXT PRIMARY KEY,fold TEXT) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS count_sql_words(version INTEGER,ordinal INTEGER,position INTEGER,form TEXT,fold TEXT,
        PRIMARY KEY(version,ordinal)) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS count_sql_word_form ON count_sql_words(form,version,ordinal);
      CREATE INDEX IF NOT EXISTS count_sql_word_fold ON count_sql_words(fold,version,ordinal);
      CREATE TABLE IF NOT EXISTS count_sql_morphemes(version INTEGER,ordinal INTEGER,morpheme TEXT,form TEXT,gloss TEXT,role TEXT,n INTEGER,
        PRIMARY KEY(version,ordinal)) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS count_sql_morpheme_lookup ON count_sql_morphemes(morpheme,role,version,ordinal);
      CREATE TABLE IF NOT EXISTS count_sql_morpheme_words(version INTEGER,ordinal INTEGER,word INTEGER,
        PRIMARY KEY(version,ordinal,word)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS count_sql_members(profile TEXT,kind TEXT,owner TEXT,start INTEGER,finish INTEGER,
        version INTEGER,chosen INTEGER,referenced INTEGER,PRIMARY KEY(profile,kind,owner,start)) WITHOUT ROWID;
      CREATE UNIQUE INDEX IF NOT EXISTS count_sql_member_current ON count_sql_members(profile,kind,owner) WHERE finish IS NULL;
      CREATE INDEX IF NOT EXISTS count_sql_member_versions ON count_sql_members(profile,version,start,finish);
      CREATE TABLE IF NOT EXISTS count_sql_keys(id INTEGER PRIMARY KEY,family TEXT,language TEXT,form TEXT,morpheme TEXT,role TEXT,
        UNIQUE(family,language,form,morpheme,role));
      CREATE TABLE IF NOT EXISTS count_sql_items(profile TEXT,item INTEGER,start INTEGER,finish INTEGER,
        n INTEGER,words INTEGER,sentences INTEGER,texts INTEGER,types INTEGER,form TEXT,gloss TEXT,
        PRIMARY KEY(profile,item,start)) WITHOUT ROWID;
      CREATE UNIQUE INDEX IF NOT EXISTS count_sql_item_current ON count_sql_items(profile,item) WHERE finish IS NULL;
      CREATE INDEX IF NOT EXISTS count_sql_item_frequency ON count_sql_items(profile,n DESC,form,item) WHERE finish IS NULL;
      CREATE INDEX IF NOT EXISTS count_sql_item_form ON count_sql_items(profile,form,item) WHERE finish IS NULL;
      CREATE TABLE IF NOT EXISTS count_sql_text_items(profile TEXT,item INTEGER,text_id TEXT,n INTEGER,
        PRIMARY KEY(profile,item,text_id)) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS count_sql_text_bucket ON count_sql_text_items(profile,text_id,item);
      CREATE TABLE IF NOT EXISTS count_sql_totals(profile TEXT,kind TEXT,text_id TEXT,
        sentences INTEGER,words INTEGER,excluded INTEGER,morphemes INTEGER,slots INTEGER,clitics INTEGER,
        morph_words INTEGER,root_words INTEGER,referenced INTEGER,overlap INTEGER,
        PRIMARY KEY(profile,kind,text_id)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS count_sql_judgments(profile TEXT,language TEXT,judgment TEXT,sentences INTEGER,words INTEGER,
        PRIMARY KEY(profile,language,judgment)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS count_sql_judgment_sources(profile TEXT,language TEXT,judgment TEXT,owner TEXT,source_order INTEGER,
        PRIMARY KEY(profile,owner)) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS count_sql_judgment_order ON count_sql_judgment_sources(profile,language,judgment,source_order);
      CREATE TABLE IF NOT EXISTS count_sql_item_forms(profile TEXT,item INTEGER,form TEXT,n INTEGER,
        PRIMARY KEY(profile,item,form)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS count_sql_generations(profile TEXT,generation INTEGER,PRIMARY KEY(profile,generation)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS count_sql_custom(id TEXT PRIMARY KEY,profile TEXT,generation INTEGER,own_token BLOB,lookup TEXT UNIQUE);
      CREATE TABLE IF NOT EXISTS count_sql_custom_rows(custom TEXT,ordinal INTEGER,key TEXT,form TEXT,gloss TEXT,language TEXT,n INTEGER,words INTEGER,
        PRIMARY KEY(custom,ordinal),UNIQUE(custom,key)) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS count_sql_custom_frequency ON count_sql_custom_rows(custom,n DESC,form,language,key);
      CREATE TABLE IF NOT EXISTS count_sql_custom_indices(custom TEXT,ordinal INTEGER,hit INTEGER,
        PRIMARY KEY(custom,ordinal,hit)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS count_sql_profile_access(profile TEXT PRIMARY KEY,used INTEGER) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS count_sql_contexts(id TEXT PRIMARY KEY,profile TEXT,generation INTEGER,custom TEXT);
      CREATE TABLE IF NOT EXISTS analysis_native_headers(id TEXT PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS count_sql_garbage_profiles(profile TEXT PRIMARY KEY) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS count_sql_garbage_custom(id TEXT PRIMARY KEY) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS count_sql_garbage_versions(id INTEGER PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS count_sql_garbage_nodes(table_name TEXT,owner TEXT,PRIMARY KEY(table_name,owner)) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS count_sql_retired_members ON count_sql_members(profile,finish,start,kind,owner) WHERE finish IS NOT NULL;
      CREATE INDEX IF NOT EXISTS count_sql_retired_items ON count_sql_items(profile,finish,start,item) WHERE finish IS NOT NULL;
      CREATE INDEX IF NOT EXISTS count_sql_version_members ON count_sql_members(version);
    ''')
    for name in ('count_sql_values','count_sql_frozen','analysis_native_values'):native_projection.initialize(db,name)
    from corporium import statistics_wordsets
    statistics_wordsets.initialize(db)
    if prior is not None and schema!=db.execute('PRAGMA main.schema_version').fetchone()[0]:
        save_validation.initialize(db,prior)


def native(payload):return isinstance(payload,str) and payload.startswith(READ_PREFIXES)


def marker(profile,generation,context='',custom=''):
    return PREFIX+profile+':'+str(generation)+(':'+context if context or custom else '')+(':'+custom if custom else '')


def parts(payload):
    raw=_parts(payload)
    return raw[0],int(raw[1]),raw[2] if len(raw)>2 else ''


def custom_id(payload):
    raw=_parts(payload)
    return raw[3] if len(raw)>3 else ''


def _parts(payload):
    prefix=next((prefix for prefix in READ_PREFIXES if payload.startswith(prefix)),None)
    if prefix is None:raise ValueError('不支持的 SQLite 统计结果格式')
    return payload[len(prefix):].split(':')


def _active(alias,generation):return f'{alias}.start<=? AND ({alias}.finish IS NULL OR {alias}.finish>?)'


def _selected(db,lid,scope,only=None):
    db.execute('CREATE TEMP TABLE IF NOT EXISTS count_sql_selected(kind TEXT,id TEXT,chosen INTEGER,referenced INTEGER,PRIMARY KEY(kind,id)) WITHOUT ROWID')
    db.execute('DELETE FROM temp.count_sql_selected')
    if only is not None:
        db.execute('CREATE TEMP TABLE IF NOT EXISTS count_sql_changed(kind TEXT,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID')
        db.execute('DELETE FROM temp.count_sql_changed')
        db.executemany('INSERT OR IGNORE INTO temp.count_sql_changed VALUES(?,?)',only)
    drive='temp.count_sql_changed c CROSS JOIN statistics_record_facts f ON f.kind=c.kind AND f.id=c.id' if only is not None else 'statistics_record_facts f'
    texts={r['id']:dict(r) for r in db.execute("SELECT id,title,rowid FROM texts WHERE ?='all' OR language_id=?",(lid,lid))}
    chosen=set(scope['text_ids']) if scope['mode']=='texts' else set(texts) if scope['mode']=='language' else set()
    if not chosen<=texts.keys():raise ValueError('所选文本已删除或不属于当前语言，请重新选择')
    db.execute('CREATE TEMP TABLE IF NOT EXISTS count_sql_chosen(id TEXT PRIMARY KEY) WITHOUT ROWID')
    db.execute('DELETE FROM temp.count_sql_chosen')
    db.executemany('INSERT INTO temp.count_sql_chosen VALUES(?)',((key,) for key in chosen))
    reference=("EXISTS(SELECT 1 FROM statistics_reference_totals r WHERE r.entry_id=f.id AND r.language_id=f.language_id AND (?='all' OR r.language_id=?))"
               if scope['include_dictionary'] else '0')
    args=(lid,lid) if scope['include_dictionary'] else ()
    db.execute('''INSERT INTO temp.count_sql_selected SELECT kind,id,chosen,referenced FROM (
      SELECT f.kind,f.id,EXISTS(SELECT 1 FROM temp.count_sql_chosen t WHERE t.id=f.text_id) chosen,'''+reference+''' referenced
      FROM '''+drive+''' JOIN entries e ON f.kind='corpus' AND e.id=f.id
      WHERE NOT EXISTS(SELECT 1 FROM statistics_fact_dirty d WHERE d.kind=f.kind AND d.id=f.id))
      WHERE chosen OR referenced''',args)
    if scope['include_dictionary'] or scope['include_independent']:
        condition='' if scope['include_independent'] else ' AND f.targets<>0'
        db.execute('''INSERT INTO temp.count_sql_selected SELECT f.kind,f.id,0,0 FROM '''+drive+'''
          JOIN dictionary_examples e ON f.kind='independent' AND e.id=f.id WHERE (?='all' OR f.owner_language=?)'''+condition+'''
          AND NOT EXISTS(SELECT 1 FROM statistics_fact_dirty d WHERE d.kind=f.kind AND d.id=f.id)''',(lid,lid))
    return texts,chosen


def _versions(db,epoch,incarnation):
    db.execute('''INSERT OR IGNORE INTO count_sql_versions(kind,owner,epoch,incarnation,text_id,owner_language,language,position,source_order,text_order,
      excluded,targets,grammaticality,morphemes,slots,clitics)
      SELECT f.kind,f.id,?,?,f.text_id,f.owner_language,f.language_id,f.position,f.source_rowid,t.rowid,
        f.excluded,f.targets,f.grammaticality,f.mpw_morphemes,f.mpw_slots,f.mpw_clitics
      FROM temp.count_sql_selected s CROSS JOIN statistics_record_facts f ON f.kind=s.kind AND f.id=s.id
      LEFT JOIN texts t ON t.id=f.text_id''',(epoch,incarnation))
    db.execute('CREATE TEMP TABLE IF NOT EXISTS count_sql_selected_versions(kind TEXT,owner TEXT,version INTEGER,PRIMARY KEY(kind,owner)) WITHOUT ROWID')
    db.execute('DELETE FROM temp.count_sql_selected_versions')
    db.execute('''INSERT INTO temp.count_sql_selected_versions SELECT v.kind,v.owner,v.id FROM temp.count_sql_selected s
      CROSS JOIN count_sql_versions v ON v.kind=s.kind AND v.owner=s.id AND v.incarnation=? AND v.epoch=?''',(incarnation,epoch))
    db.execute('CREATE TEMP TABLE IF NOT EXISTS count_sql_new_versions(id INTEGER PRIMARY KEY,kind TEXT,owner TEXT)')
    db.execute('DELETE FROM temp.count_sql_new_versions')
    db.execute('''INSERT INTO temp.count_sql_new_versions SELECT v.id,v.kind,v.owner FROM temp.count_sql_selected_versions s
      CROSS JOIN count_sql_versions v ON v.id=s.version WHERE v.ready=0''')
    db.execute('''INSERT INTO count_sql_version_wordsets SELECT v.id,s.wordset FROM temp.count_sql_new_versions v
      JOIN statistics_fact_wordsets s ON s.kind=v.kind AND s.id=v.owner''')
    first_words=(not db.execute('SELECT 1 FROM count_sql_words LIMIT 1').fetchone() and
                 db.execute('''SELECT 1 FROM temp.count_sql_new_versions v CROSS JOIN statistics_fact_words w
                   ON w.kind=v.kind AND w.id=v.owner LIMIT 1''').fetchone() is not None)
    db.create_function('count_sql_fold',1,str.casefold,deterministic=True)
    db.execute('''INSERT OR IGNORE INTO count_sql_form_values SELECT form,count_sql_fold(form) FROM (
      SELECT DISTINCT w.form FROM temp.count_sql_new_versions v CROSS JOIN statistics_fact_words w ON w.kind=v.kind AND w.id=v.owner)''')
    db.execute('CREATE TEMP TABLE IF NOT EXISTS count_sql_word_forms(n INTEGER PRIMARY KEY,form TEXT UNIQUE,fold TEXT)')
    db.execute('DELETE FROM temp.count_sql_word_forms')
    if db.execute('SELECT count(*) FROM (SELECT 1 FROM temp.count_sql_new_versions LIMIT 401)').fetchone()[0]<=400:
        db.execute('''INSERT INTO temp.count_sql_word_forms(form,fold) SELECT n.form,n.fold FROM count_sql_form_values n
          WHERE n.form IN (SELECT w.form FROM temp.count_sql_new_versions v
            CROSS JOIN statistics_fact_words w ON w.kind=v.kind AND w.id=v.owner)''')
    else:
        db.execute('INSERT INTO temp.count_sql_word_forms(form,fold) SELECT form,fold FROM count_sql_form_values')
    if first_words:
        # Existing generations keep their live lookup indexes. An empty store
        # can build the exact same indexes after its ordered bootstrap instead
        # of maintaining two random text-key trees for each inserted word.
        from corporium import save_validation
        trusted=save_validation.snapshot(db)
        db.execute('DROP INDEX IF EXISTS count_sql_word_form')
        db.execute('DROP INDEX IF EXISTS count_sql_word_fold')
    db.execute('''INSERT INTO count_sql_words SELECT r.version,r.ordinal,r.position,f.form,f.fold FROM (
      SELECT v.id version,row_number() OVER(PARTITION BY v.id ORDER BY w.position)-1 ordinal,w.position,n.n form_id
      FROM temp.count_sql_new_versions v CROSS JOIN statistics_fact_words w ON w.kind=v.kind AND w.id=v.owner
      CROSS JOIN temp.count_sql_word_forms n ON n.form=w.form) r
      CROSS JOIN temp.count_sql_word_forms f ON f.n=r.form_id''')
    if first_words:
        db.execute('CREATE INDEX count_sql_word_form ON count_sql_words(form,version,ordinal)')
        db.execute('CREATE INDEX count_sql_word_fold ON count_sql_words(fold,version,ordinal)')
        save_validation.initialize(db,trusted)
    db.execute('''INSERT INTO count_sql_morphemes SELECT v.id,m.ordinal,m.morpheme_id,m.form,m.gloss,m.role,m.n
      FROM temp.count_sql_new_versions v CROSS JOIN statistics_fact_morphemes m ON m.kind=v.kind AND m.id=v.owner''')
    db.execute('''INSERT INTO count_sql_morpheme_words SELECT v.id,m.ordinal,m.word FROM temp.count_sql_new_versions v
      CROSS JOIN statistics_fact_morpheme_words m ON m.kind=v.kind AND m.id=v.owner''')
    if not db.execute('SELECT 1 FROM count_sql_morpheme_words LIMIT 1').fetchone():
        db.execute('''UPDATE count_sql_versions SET ready=1,morph_words=0,root_words=0
          WHERE id IN (SELECT id FROM temp.count_sql_new_versions)''')
    else:
        db.execute('''UPDATE count_sql_versions SET ready=1,
          morph_words=(SELECT count(DISTINCT word) FROM count_sql_morpheme_words w WHERE w.version=count_sql_versions.id),
          root_words=(SELECT count(DISTINCT w.word) FROM count_sql_morphemes m JOIN count_sql_morpheme_words w
            ON w.version=m.version AND w.ordinal=m.ordinal WHERE m.version=count_sql_versions.id AND m.role='root')
          WHERE id IN (SELECT id FROM temp.count_sql_new_versions)''')


def _keys(db,case):
    from corporium import statistics_wordsets
    statistics_wordsets.selected_forms(db)
    form='w.form' if case else 'w.fold'
    db.execute('''INSERT OR IGNORE INTO count_sql_keys(family,language,form,morpheme,role)
      SELECT DISTINCT 'forms',v.language,'''+form+''','','' FROM temp.count_sql_selected_versions s
      CROSS JOIN count_sql_versions v ON v.id=s.version
      CROSS JOIN count_sql_words w ON w.version=v.id''')
    value='w.form' if case else 'w.fold'
    db.execute('''INSERT OR IGNORE INTO count_sql_keys(family,language,form,morpheme,role)
      SELECT DISTINCT 'forms',s.language,'''+value+''','','' FROM (
        SELECT DISTINCT v.language,m.wordset FROM temp.count_sql_selected_versions selected
        CROSS JOIN count_sql_versions v ON v.id=selected.version
        CROSS JOIN count_sql_version_wordsets m ON m.version=v.id) s
      CROSS JOIN temp.count_sql_set_forms f ON f.wordset=s.wordset CROSS JOIN count_sql_word_values w ON w.id=f.value''')
    db.execute('''INSERT OR IGNORE INTO count_sql_keys(family,language,form,morpheme,role)
      SELECT DISTINCT 'morphemes',v.language,'',m.morpheme,m.role FROM temp.count_sql_selected_versions s
      CROSS JOIN count_sql_versions v ON v.id=s.version
      CROSS JOIN count_sql_morphemes m ON m.version=v.id''')


def _contributions(db,version,case):
    from corporium import statistics_wordsets
    v=db.execute('SELECT * FROM count_sql_versions WHERE id=?',(version,)).fetchone()
    text=v['text_id'] or '@independent';form_column='form' if case else 'fold'
    words=list(db.execute('SELECT ordinal,form,fold FROM '+statistics_wordsets.word_relation(db)+' WHERE version=? ORDER BY ordinal',(version,)))
    forms=Counter(row[form_column] for row in words);result={}
    for form,n in forms.items():
        key=db.execute("SELECT id FROM count_sql_keys WHERE family='forms' AND language=? AND form=? AND morpheme='' AND role=''",(v['language'],form)).fetchone()[0]
        result[key]=dict(n=n,words=n,forms=Counter(),form=form,gloss='',text=text)
    for m in db.execute('SELECT * FROM count_sql_morphemes WHERE version=? ORDER BY ordinal',(version,)):
        key=db.execute("SELECT id FROM count_sql_keys WHERE family='morphemes' AND language=? AND form='' AND morpheme=? AND role=?",(v['language'],m['morpheme'],m['role'])).fetchone()[0]
        indices=[r[0] for r in db.execute('SELECT word FROM count_sql_morpheme_words WHERE version=? AND ordinal=? ORDER BY word',(version,m['ordinal']))]
        result[key]=dict(n=m['n'],words=len(indices),forms=Counter(words[i][form_column] for i in indices),form=m['form'],gloss=m['gloss'],text=text)
    return result


def _reference(db,table,columns,values,delta):
    where=' AND '.join(c+'=?' for c in columns)
    if delta>0:
        db.execute('INSERT INTO '+table+'('+','.join(columns)+',n) VALUES('+','.join('?' for _ in range(len(values)+1))+') ON CONFLICT('+','.join(columns)+') DO UPDATE SET n=n+excluded.n',(*values,delta))
    else:
        db.execute('UPDATE '+table+' SET n=n+? WHERE '+where,(delta,*values))
        db.execute('DELETE FROM '+table+' WHERE '+where+' AND n=0',values)


def _delta(db,profile,generation,old,new,case):
    previous=_contributions(db,old,case) if old is not None else {}
    current=_contributions(db,new,case) if new is not None else {}
    for item in previous.keys()|current.keys():
        a=previous.get(item);b=current.get(item)
        row=db.execute('SELECT * FROM count_sql_items WHERE profile=? AND item=? AND finish IS NULL',(profile,item)).fetchone()
        for source,sign in ((a,-1),(b,1)):
            if source is None:continue
            _reference(db,'count_sql_text_items',('profile','item','text_id'),(profile,item,source['text']),sign)
            for form,n in source['forms'].items():_reference(db,'count_sql_item_forms',('profile','item','form'),(profile,item,form),sign*n)
        n=(row['n'] if row else 0)+(b['n'] if b else 0)-(a['n'] if a else 0)
        words=(row['words'] if row else 0)+(b['words'] if b else 0)-(a['words'] if a else 0)
        sentences=(row['sentences'] if row else 0)+bool(b)-bool(a)
        texts=db.execute("SELECT count(*) FROM count_sql_text_items WHERE profile=? AND item=? AND text_id<>'@independent'",(profile,item)).fetchone()[0]
        types=db.execute('SELECT count(*) FROM count_sql_item_forms WHERE profile=? AND item=?',(profile,item)).fetchone()[0]
        source=b or a
        value=(n,words,sentences,texts,types,source['form'],source['gloss'])
        if row is not None and tuple(row[k] for k in ('n','words','sentences','texts','types','form','gloss'))==value:continue
        if row is not None:
            if row['start']==generation:db.execute('DELETE FROM count_sql_items WHERE profile=? AND item=? AND start=?',(profile,item,generation))
            else:db.execute('UPDATE count_sql_items SET finish=? WHERE profile=? AND item=? AND finish IS NULL',(generation,profile,item))
        if n:db.execute('INSERT INTO count_sql_items VALUES(?,?,?,NULL,?,?,?,?,?,?,?)',(profile,item,generation,*value))


def _initial_items(db,profile,generation,case):
    form='w.form' if case else 'w.fold'
    from corporium import statistics_wordsets
    statistics_wordsets.initial_forms(db,profile,generation,case)
    db.execute('''INSERT INTO count_sql_items SELECT ?,k.id,?,NULL,sum(m.n),0,count(DISTINCT v.id),
      count(DISTINCT v.text_id),0,m.form,m.gloss FROM count_sql_members s CROSS JOIN count_sql_versions v ON v.id=s.version
      CROSS JOIN count_sql_morphemes m ON m.version=v.id CROSS JOIN count_sql_keys k
      ON k.family='morphemes' AND k.language=v.language AND k.morpheme=m.morpheme AND k.role=m.role
      WHERE s.profile=? AND s.finish IS NULL GROUP BY k.id''',(profile,generation,profile))
    db.execute('''INSERT INTO count_sql_text_items SELECT ?,k.id,COALESCE(v.text_id,'@independent'),count(DISTINCT v.id)
      FROM count_sql_members s CROSS JOIN count_sql_versions v ON v.id=s.version
      CROSS JOIN count_sql_morphemes m ON m.version=v.id CROSS JOIN count_sql_keys k
      ON k.family='morphemes' AND k.language=v.language AND k.morpheme=m.morpheme AND k.role=m.role
      WHERE s.profile=? AND s.finish IS NULL GROUP BY k.id,COALESCE(v.text_id,'@independent')''',(profile,profile))
    db.execute('''INSERT INTO count_sql_item_forms SELECT ?,k.id,'''+form+''',count(*)
      FROM count_sql_members s CROSS JOIN count_sql_versions v ON v.id=s.version
      CROSS JOIN count_sql_morphemes m ON m.version=v.id CROSS JOIN count_sql_keys k
      ON k.family='morphemes' AND k.language=v.language AND k.morpheme=m.morpheme AND k.role=m.role
      CROSS JOIN count_sql_morpheme_words mw ON mw.version=m.version AND mw.ordinal=m.ordinal
      CROSS JOIN count_sql_words w ON w.version=v.id AND w.ordinal=mw.word
      WHERE s.profile=? AND s.finish IS NULL GROUP BY k.id,'''+form,(profile,profile))
    db.execute('''UPDATE count_sql_items SET words=(SELECT COALESCE(sum(n),0) FROM count_sql_item_forms f WHERE f.profile=count_sql_items.profile AND f.item=count_sql_items.item),
      types=(SELECT count(*) FROM count_sql_item_forms f WHERE f.profile=count_sql_items.profile AND f.item=count_sql_items.item)
      WHERE profile=? AND item IN (SELECT id FROM count_sql_keys WHERE family='morphemes')''',(profile,))


def changed_owners(db,events):
    owners={(kind,owner) for kind,owner,_ in events if kind in ('corpus','independent')}
    targets={owner for kind,owner,_ in events if kind=='target'}
    for target in list(targets):targets.update(r[0] for r in db.execute('SELECT lexeme_id FROM morpheme_components WHERE morpheme_id=?',(target,)))
    for target in targets:
        owners.update(tuple(r) for r in db.execute('SELECT kind,id FROM statistics_fact_dependencies WHERE target=?',(target,)))
        owners.update(tuple(r) for r in db.execute("""SELECT 'corpus',u.entry_id FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id WHERE l.lexeme_id=?
          UNION SELECT 'independent',example_id FROM independent_links WHERE lexeme_id=?""",(target,target)))
    return owners


def changed_text_order(db,profile,events):
    # Text titles may refresh only the header. An external rowid move also
    # changes occurrence order and vocabulary indices, even with no dirty
    # sentence body. Test the versions actually used by this profile.
    for text in {owner for kind,owner,_ in events if kind=='text'}:
        if db.execute('''SELECT 1 FROM count_sql_members m CROSS JOIN count_sql_versions v ON v.id=m.version
          JOIN texts t ON t.id=v.text_id WHERE m.profile=? AND m.finish IS NULL AND v.text_id=?
          AND v.text_order IS NOT t.rowid LIMIT 1''',(profile,text)).fetchone():return True
    return False


def prepare(db,lid,scope,case=True,separate_clitics=False,*,engine=None):
    from corporium import material_search_index
    # Keep the bounded bulk page cache through version publication and grouping,
    # rather than shrinking it immediately after source-fact preparation.
    with material_search_index.writing_cache(db):
        previous=db.execute('PRAGMA cache_size').fetchone()[0]
        page_size=db.execute('PRAGMA page_size').fetchone()[0]
        current=-previous*1024 if previous<0 else previous*page_size
        large=(db.execute("SELECT 1 FROM sqlite_master WHERE name='statistics_fact_dirty'").fetchone() and
               db.execute('SELECT count(*) FROM (SELECT 1 FROM statistics_fact_dirty LIMIT 10001)').fetchone()[0]>10000)
        expanded=bool(large and current<128*1024**2)
        if expanded:db.execute('PRAGMA cache_size=-131072')
        temp_previous=db.execute('PRAGMA temp.cache_size').fetchone()[0]
        temp_page=db.execute('PRAGMA temp.page_size').fetchone()[0]
        temp_current=-temp_previous*1024 if temp_previous<0 else temp_previous*temp_page
        temp_kib=65536 if large else 32768
        temp_expanded=temp_current<temp_kib*1024
        if temp_expanded:db.execute('PRAGMA temp.cache_size=-'+str(temp_kib))
        try:return _prepare_profile(db,lid,scope,case,separate_clitics,engine=engine)
        finally:
            if temp_expanded:db.execute('PRAGMA temp.cache_size='+str(temp_previous))
            if expanded:db.execute('PRAGMA cache_size='+str(previous))


def _prepare_profile(db,lid,scope,case=True,separate_clitics=False,*,engine=None):
    from corporium import read_views
    initialize(db)
    raw=native_projection.freeze([lid,scope,case,separate_clitics,VERSION,engine])
    profile=sha256(repr(raw).encode()).hexdigest()
    import time
    db.execute('INSERT INTO count_sql_profile_access VALUES(?,?) ON CONFLICT(profile) DO UPDATE SET used=excluded.used',(profile,time.time_ns()))
    if db.execute('SELECT 1 FROM count_sql_garbage_profiles WHERE profile=?',(profile,)).fetchone():
        db.execute('DELETE FROM count_sql_garbage_profiles WHERE profile=?',(profile,))
        db.execute("UPDATE count_sql_profiles SET token=NULL,incarnation='' WHERE id=?",(profile,))
    token=read_views.token(db,'statistics')
    prior=db.execute('SELECT * FROM count_sql_profiles WHERE id=?',(profile,)).fetchone()
    stamp=derived_state.stamp(db)
    if stamp is None:
        # Missing/changed source watchers cannot certify an incremental result.
        # Reinstall trusted code and queue every current/prior fact; historical
        # result generations remain untouched and validation stays independent.
        from corporium import save_validation
        trusted=save_validation.snapshot(db)
        derived_state.initialize(db);statistics_facts.initialize(db)
        db.execute("""INSERT OR IGNORE INTO statistics_fact_dirty
          SELECT 'corpus',id FROM entries UNION SELECT 'independent',id FROM dictionary_examples
          UNION SELECT kind,id FROM statistics_record_facts""")
        save_validation.initialize(db,trusted)
        stamp=derived_state.stamp(db)
    events=derived_state.changes(db,prior['epoch']) if prior is not None and stamp and prior['incarnation']==stamp[0] else []
    external_owners=changed_owners(db,events)
    reordered=prior is not None and changed_text_order(db,profile,events)
    if prior is not None and token is not None and prior['token']==token and not external_owners and not reordered and not any(kind=='all' for kind,_,_ in events):
        if stamp:db.execute('UPDATE count_sql_profiles SET epoch=? WHERE id=?',(stamp[1],profile))
        return profile,prior['generation'],True
    # Native child-table edits from another SQLite connection do not need to
    # touch their parent row. The durable source map supplies these identities.
    for kind,owner in external_owners:
        db.execute('INSERT OR IGNORE INTO statistics_fact_dirty VALUES(?,?)',(kind,owner))
    dirty=[tuple(r) for r in db.execute('SELECT kind,id FROM statistics_fact_dirty')]
    if prior is not None and stamp and prior['incarnation']==stamp[0] and not dirty and not external_owners and not reordered and not any(kind=='all' for kind,_,_ in events):
        # Catalog-only edits (for example an unused dictionary entry or a
        # judgment label) do not require copying any unchanged word facts.
        texts={r['id']:dict(r) for r in db.execute("SELECT id,title,rowid FROM texts WHERE ?='all' OR language_id=?",(lid,lid))}
        chosen=set(scope['text_ids']) if scope['mode']=='texts' else set(texts) if scope['mode']=='language' else set()
        if not chosen<=texts.keys():raise ValueError('所选文本已删除或不属于当前语言，请重新选择')
        generation=prior['generation']+1
        db.execute('UPDATE count_sql_profiles SET token=?,epoch=?,generation=? WHERE id=?',(token,stamp[1],generation,profile))
        statistics=_statistics(db,profile,generation,lid,scope,case,texts,chosen,separate_clitics)
        db.execute('INSERT INTO count_sql_generations VALUES(?,?)',(profile,generation))
        native_projection.write(db,'count_sql_values',profile+':'+str(generation),statistics)
        return profile,generation,False
    if not statistics_facts.ready(db,lid,scope):return None
    stamp=derived_state.stamp(db);epoch=stamp[1] if stamp else (prior['epoch']+1 if prior else 1)
    generation=prior['generation']+1 if prior else 1
    incarnation=stamp[0] if stamp else uuid.uuid4().hex
    if prior is not None and stamp and prior['incarnation']==incarnation:
        events=derived_state.changes(db,prior['epoch'])
        affected=set(dirty)|{(kind,owner) for kind,owner,_ in events if kind in ('corpus','independent')}
        full=any(kind in ('all','language','text') for kind,_,_ in events)
    else:affected=set();full=True
    texts,chosen=_selected(db,lid,scope,None if full else affected)
    _versions(db,epoch,incarnation);_keys(db,case)
    if prior is None:
        db.execute('INSERT INTO count_sql_profiles VALUES(?,?,?,?,?,?)',(profile,lid,token,epoch,generation,incarnation))
        db.execute('''INSERT INTO count_sql_members SELECT ?,s.kind,s.id,?,NULL,v.id,s.chosen,s.referenced
          FROM temp.count_sql_selected s JOIN temp.count_sql_selected_versions p ON p.kind=s.kind AND p.owner=s.id
          CROSS JOIN count_sql_versions v ON v.id=p.version''',(profile,generation))
        _initial_items(db,profile,generation,case)
        _initial_totals(db,profile)
    elif full:
        # A restored project/changed engine may need a complete new generation.
        # Bulk SQL keeps this linear without millions of per-owner statements.
        db.execute('UPDATE count_sql_members SET finish=? WHERE profile=? AND finish IS NULL',(generation,profile))
        db.execute('UPDATE count_sql_items SET finish=? WHERE profile=? AND finish IS NULL',(generation,profile))
        db.execute('DELETE FROM count_sql_text_items WHERE profile=?',(profile,))
        db.execute('DELETE FROM count_sql_item_forms WHERE profile=?',(profile,))
        db.execute('''INSERT INTO count_sql_members SELECT ?,s.kind,s.id,?,NULL,p.version,s.chosen,s.referenced
          FROM temp.count_sql_selected s JOIN temp.count_sql_selected_versions p ON p.kind=s.kind AND p.owner=s.id''',(profile,generation))
        _initial_items(db,profile,generation,case)
        _initial_totals(db,profile)
        db.execute('UPDATE count_sql_profiles SET token=?,epoch=?,generation=?,incarnation=? WHERE id=?',(token,epoch,generation,incarnation,profile))
    else:
        query='SELECT m.* FROM count_sql_members m'
        if not full:query+=' JOIN temp.count_sql_changed c ON c.kind=m.kind AND c.id=m.owner'
        previous={(r['kind'],r['owner']):r for r in db.execute(query+' WHERE m.profile=? AND m.finish IS NULL',(profile,))}
        current={(r['kind'],r['id']):r for r in db.execute('''SELECT s.*,p.version FROM temp.count_sql_selected s
          JOIN temp.count_sql_selected_versions p ON p.kind=s.kind AND p.owner=s.id''')}
        for key in long_tasks.steps(previous.keys()|current.keys()):
            a=previous.get(key);b=current.get(key)
            if a is not None and b is not None and (a['version'],a['chosen'],a['referenced'])==(b['version'],b['chosen'],b['referenced']):continue
            _delta(db,profile,generation,a['version'] if a else None,b['version'] if b else None,case)
            _totals_delta(db,profile,a,b)
            if a:db.execute('UPDATE count_sql_members SET finish=? WHERE profile=? AND kind=? AND owner=? AND finish IS NULL',(generation,profile,*key))
            if b:db.execute('INSERT INTO count_sql_members VALUES(?,?,?,?,NULL,?,?,?)',(profile,*key,generation,b['version'],b['chosen'],b['referenced']))
        db.execute('UPDATE count_sql_profiles SET token=?,epoch=?,generation=?,incarnation=? WHERE id=?',(token,epoch,generation,incarnation,profile))
    statistics=_statistics(db,profile,generation,lid,scope,case,texts,chosen,separate_clitics)
    db.execute('INSERT INTO count_sql_generations VALUES(?,?)',(profile,generation))
    native_projection.write(db,'count_sql_values',profile+':'+str(generation),statistics)
    return profile,generation,False


TOTAL_FIELDS=('sentences','words','excluded','morphemes','slots','clitics','morph_words','root_words','referenced','overlap')


def _initial_totals(db,profile):
    for table in ('count_sql_totals','count_sql_judgments','count_sql_judgment_sources'):
        db.execute('DELETE FROM '+table+' WHERE profile=?',(profile,))
    db.execute('''INSERT INTO count_sql_totals SELECT ?,v.kind,COALESCE(v.text_id,''),count(*),sum(v.slots),sum(v.excluded),
      sum(v.morphemes),sum(v.slots),sum(v.clitics),sum(v.morph_words),sum(v.root_words),sum(m.referenced),sum(m.chosen AND m.referenced)
      FROM count_sql_members m JOIN count_sql_versions v ON v.id=m.version WHERE m.profile=? AND m.finish IS NULL GROUP BY v.kind,v.text_id''',(profile,profile))
    db.execute('''INSERT INTO count_sql_judgments SELECT ?,v.language,v.grammaticality,count(*),sum(v.slots)
      FROM count_sql_members m JOIN count_sql_versions v ON v.id=m.version WHERE m.profile=? AND m.finish IS NULL AND v.kind='independent'
      GROUP BY v.language,v.grammaticality''',(profile,profile))
    db.execute('''INSERT INTO count_sql_judgment_sources SELECT ?,v.language,v.grammaticality,v.owner,v.source_order
      FROM count_sql_members m JOIN count_sql_versions v ON v.id=m.version WHERE m.profile=? AND m.finish IS NULL AND v.kind='independent' ''',(profile,profile))


def _totals_delta(db,profile,previous,current):
    update=','.join(field+'='+field+'+excluded.'+field for field in TOTAL_FIELDS)
    for sign,member in ((-1,previous),(1,current)):
        if member is None:continue
        row=db.execute('SELECT * FROM count_sql_versions WHERE id=?',(member['version'],)).fetchone()
        values=(1,row['slots'],row['excluded'],row['morphemes'],row['slots'],row['clitics'],row['morph_words'],row['root_words'],member['referenced'],int(bool(member['chosen'] and member['referenced'])))
        db.execute('INSERT INTO count_sql_totals VALUES('+','.join('?' for _ in range(13))+') ON CONFLICT(profile,kind,text_id) DO UPDATE SET '+update,
            (profile,row['kind'],row['text_id'] or '',*(sign*(value or 0) for value in values)))
        if row['kind']=='independent':
            key=(profile,row['language'],row['grammaticality'])
            db.execute('''INSERT INTO count_sql_judgments VALUES(?,?,?,?,?) ON CONFLICT(profile,language,judgment)
              DO UPDATE SET sentences=sentences+excluded.sentences,words=words+excluded.words''',(*key,sign,sign*row['slots']))
            if sign<0:db.execute('DELETE FROM count_sql_judgment_sources WHERE profile=? AND owner=?',(profile,row['owner']))
            else:db.execute('INSERT OR REPLACE INTO count_sql_judgment_sources VALUES(?,?,?,?,?)',(*key,row['owner'],row['source_order']))
    db.execute('DELETE FROM count_sql_totals WHERE profile=? AND sentences=0',(profile,))
    db.execute('DELETE FROM count_sql_judgments WHERE profile=? AND sentences=0',(profile,))


def _statistics(db,profile,generation,lid,scope,case,texts,chosen,separate):
    from corporium import grammaticality
    from corporium import mpw_statistics
    rows={tid:dict(id=tid,title=texts[tid]['title'],kind='text',sentences=0,words=0,excluded=0) for tid in texts if tid in chosen}
    grouped=db.execute('''SELECT g.* FROM count_sql_totals g LEFT JOIN texts t ON t.id=g.text_id
      WHERE g.profile=? ORDER BY g.kind,t.rowid''',(profile,)).fetchall()
    totals=Counter();independent=dict(id='independent',title='独立例句库',kind='independent',sentences=0,words=0,excluded=0)
    for group in grouped:
        for field in ('sentences','words','excluded','morphemes','slots','clitics','morph_words','root_words','referenced','overlap'):totals[field]+=group[field] or 0
        if group['kind']=='independent':row=independent;key='@independent'
        else:
            tid=group['text_id'];key=tid
            title=texts[tid]['title'] if tid in texts else db.execute('SELECT title FROM texts WHERE id=?',(tid,)).fetchone()[0]
            row=rows.setdefault(tid,dict(id=tid,title=title,kind='dictionary_reference',sentences=0,words=0,excluded=0))
        for field in ('sentences','words','excluded'):row[field]=group[field]
        row['mpw']=mpw_statistics.result(group['morphemes'],group['slots'],group['clitics'],separate)
        row['types']=db.execute("SELECT count(*) FROM count_sql_text_items t JOIN count_sql_keys k ON k.id=t.item WHERE t.profile=? AND t.text_id=? AND k.family='forms'",(profile,key)).fetchone()[0]
    for row in [*rows.values(),independent]:
        row.setdefault('mpw',mpw_statistics.result(0,0,0,separate));row.setdefault('types',0)
    catalogs={r['id']:grammaticality.definitions(r['metadata']) for r in db.execute('SELECT id,metadata FROM languages')}
    judgments=[]
    for r in db.execute('''SELECT g.language,g.judgment grammaticality,g.sentences,g.words FROM count_sql_judgments g
      WHERE g.profile=? ORDER BY (SELECT s.source_order FROM count_sql_judgment_sources s
        WHERE s.profile=g.profile AND s.language=g.language AND s.judgment=g.judgment ORDER BY s.source_order LIMIT 1)''',(profile,)):
        item=grammaticality.selected(r['grammaticality'],catalogs[r['language']])
        judgments.append(dict(language_id=r['language'],id=item['id'],name=item['name'],symbol=item['symbol'],sentences=r['sentences'],words=r['words']))
    return dict(words=totals['words'],sentences=totals['sentences'],texts=len(rows),
        lexemes=db.execute("SELECT count(*) FROM lexemes WHERE ?='all' OR language_id=?",(lid,lid)).fetchone()[0] if scope['include_dictionary'] else 0,
        excluded=totals['excluded'],dictionary_included=scope['include_dictionary'],dictionary_corpus_sentences=totals['referenced'],
        overlap_sentences=totals['overlap'],corpus_sentences=totals['sentences']-independent['sentences'],independent_sentences=independent['sentences'],
        rows=[*rows.values()]+([independent] if scope['include_dictionary'] or scope['include_independent'] else []),grammaticality=judgments,
        types=db.execute("SELECT count(*) FROM count_sql_items i JOIN count_sql_keys k ON k.id=i.item WHERE i.profile=? AND i.finish IS NULL AND k.family='forms'",(profile,)).fetchone()[0],
        morpheme_words=totals['morph_words'],root_words=totals['root_words'],case=case,
        mpw=mpw_statistics.result(totals['morphemes'],totals['slots'],totals['clitics'],separate))


def statistics(db,payload):
    profile,generation,_=parts(payload)
    key=profile+':'+str(generation)
    value=native_projection.read_many(db,'count_sql_values',[key]).get(key)
    if value is None:raise ValueError('统计结果已不存在，请重新运行')
    return value


def _members(db,profile,generation):
    return db.execute('''SELECT v.*,m.chosen,m.referenced FROM count_sql_members m JOIN count_sql_versions v ON v.id=m.version
      WHERE m.profile=? AND '''+_active('m',generation)+'''
      ORDER BY CASE v.kind WHEN 'corpus' THEN 0 ELSE 1 END,v.text_order,v.position,v.source_order,v.owner''',(profile,generation,generation))


def _item(row):
    if row['family']=='forms':
        value=dict(key=json.dumps((row['language'],row['key_form']),ensure_ascii=False),form=row['key_form'],language_id=row['language'])
    else:
        value=dict(key=json.dumps((row['morpheme'],row['role'])),id=row['morpheme'],form=row['form'],gloss=row['gloss'],language_id=row['language'],kind=row['role'],types=row['types'])
    value.update(count=row['n'],words=row['words'],sentences=row['sentences'],texts=row['texts'])
    return value


def _item_query(db,profile,generation):
    current=db.execute('SELECT generation FROM count_sql_profiles WHERE id=?',(profile,)).fetchone()
    active='i.finish IS NULL' if current and current[0]==generation else _active('i',generation)
    args=[profile] if current and current[0]==generation else [profile,generation,generation]
    return ('SELECT i.*,k.family,k.language,k.form key_form,k.morpheme,k.role FROM count_sql_items i JOIN count_sql_keys k ON k.id=i.item WHERE i.profile=? AND '+active),args


def _occurrences(db,profile,generation,key=None,limit=None,offset=0):
    # Start with the matching physical postings, then test profile membership.
    # Neither a UNION word view nor every wide owner header is materialized.
    columns="v.id version,v.kind,v.owner,w.ordinal,w.position,{form} form,CASE v.kind WHEN 'corpus' THEN 0 ELSE 1 END kind_order,v.text_order,v.position owner_position,v.source_order"
    legacy="count_sql_words w"
    shared="count_sql_word_values f CROSS JOIN count_sql_wordset_words w ON w.value=f.id CROSS JOIN count_sql_version_wordsets s ON s.wordset=w.wordset"
    legacy_version='w.version';shared_version='s.version';condition='';shared_condition=''
    more=[]
    member_index=(' INDEXED BY count_sql_member_versions' if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='index' AND name='count_sql_member_versions'").fetchone() else '')
    if key is not None and key['family']=='forms':
        field='form' if key['case'] else 'fold'
        condition=' AND v.language=? AND w.'+field+'=?';shared_condition=' AND v.language=? AND f.'+field+'=?'
        more=[key['language'],key['form']]
    elif key is not None:
        matching="count_sql_morphemes x CROSS JOIN count_sql_morpheme_words p ON p.version=x.version AND p.ordinal=x.ordinal"
        legacy=matching+' CROSS JOIN count_sql_words w ON w.version=x.version AND w.ordinal=p.word'
        shared=matching+' CROSS JOIN count_sql_version_wordsets s ON s.version=x.version CROSS JOIN count_sql_wordset_words w ON w.wordset=s.wordset AND w.ordinal=p.word CROSS JOIN count_sql_word_values f ON f.id=w.value'
        legacy_version=shared_version='x.version'
        condition=shared_condition=' AND x.morpheme=? AND x.role=?';more=[key['morpheme'],key['role']]
    def branch(source,version,form,where):
        distinct='DISTINCT ' if key is not None and key['family']!='forms' else ''
        return ('SELECT '+distinct+columns.format(form=form)+' FROM '+source+
                ' CROSS JOIN count_sql_versions v ON v.id='+version+' CROSS JOIN count_sql_members m'+member_index+' ON m.version=v.id'+
                ' WHERE m.profile=? AND '+_active('m',generation)+where)
    query='SELECT version,kind,owner,ordinal,position,form FROM ('+branch(legacy,legacy_version,'w.form',condition)
    args=[profile,generation,generation,*more]
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='count_sql_version_wordsets'").fetchone():
        query+=' UNION ALL '+branch(shared,shared_version,'f.form',shared_condition)
        args.extend((profile,generation,generation,*more))
    query+=') ORDER BY kind_order,text_order,owner_position,source_order,owner,ordinal'
    if limit is not None:query+=' LIMIT ? OFFSET ?';args.extend((limit,offset))
    return db.execute(query,args)


def _hits(rows):
    for r in rows:
        owner=('independent:' if r['kind']=='independent' else '')+r['owner']
        yield dict(entry_id=owner,word=r['position'],form=r['form'],value=r['form'],unit_id='')


def page(db,payload,request):
    profile,generation,_=parts(payload);stats=statistics(db,payload)
    view=request.get('vocabulary_view','overview');order=request.get('vocabulary_order','frequency')
    if view not in ('overview','forms','morphemes','roots','stems','affixes','custom'):raise ValueError('词汇统计视图无效')
    if order not in ('frequency','form'):raise ValueError('词汇统计排序无效')
    custom=custom_id(payload)
    if view=='custom':
        if not custom:raise ValueError('此结果没有自定义条目统计，请重新运行')
        from corporium.statistics_custom import page as custom_page
        return custom_page(db,payload,request)
    family='forms' if view in ('overview','forms') else 'morphemes';role={'roots':'root','stems':'stem','affixes':'affix'}.get(view)
    query,args=_item_query(db,profile,generation)
    query+=' AND k.family=?';args.append(family)
    if role:query+=' AND k.role=?';args.append(role)
    denominator=db.execute('SELECT COALESCE(sum(n),0) FROM ('+query+')',args).fetchone()[0]
    needle=request.get('vocabulary_query','')
    if not isinstance(needle,str) or len(needle)>2000:raise ValueError('词频筛选内容无效')
    needle=unicodedata.normalize('NFC',needle.strip())
    if not stats['case']:needle=needle.casefold()
    if needle:
        db.create_function('count_sql_search',1,lambda s:unicodedata.normalize('NFC',s) if stats['case'] else unicodedata.normalize('NFC',s).casefold(),deterministic=True)
        query+=' AND (instr(count_sql_search(i.form),?)>0'+(' OR instr(count_sql_search(i.gloss),?)>0' if family!='forms' else '')+')'
        args.extend([needle]*(2 if family!='forms' else 1))
    total=db.execute('SELECT count(*) FROM ('+query+')',args).fetchone()[0];pages=max(1,math.ceil(total/100))
    try:current=max(1,min(int(request.get('vocabulary_page',1)),pages))
    except (ValueError,TypeError):raise ValueError('词频页码无效') from None
    selected=None;rows=[];hits=[];example_total=0
    if request.get('vocabulary_item'):
        try:identity=json.loads(request['vocabulary_item'])
        except (ValueError,TypeError):raise ValueError('词频项目已不存在于当前结果中') from None
        if not isinstance(identity,list) or len(identity)!=2:raise ValueError('词频项目已不存在于当前结果中')
        where=' AND k.language=? AND k.form=?' if family=='forms' else ' AND k.morpheme=? AND k.role=?'
        item=db.execute(query+where,[*args,*identity]).fetchone()
        if item is None:raise ValueError('词频项目已不存在于当前结果中')
        selected=_item(item);example_total=item['words'];pages=max(1,math.ceil(example_total/30));current=max(1,min(int(request.get('vocabulary_page',1)),pages))
        key=dict(family=family,case=stats['case'],language=item['language'],form=item['key_form'],morpheme=item['morpheme'],role=item['role'])
        occurrences=list(_occurrences(db,profile,generation,key,30,(current-1)*30))
        wanted={r['version'] for r in occurrences};prefix={};count=0
        for member in _members(db,profile,generation):
            if member['id'] in wanted:prefix[member['id']]=count
            count+=member['slots']
        hits=[dict(hit,index=prefix[row['version']]+row['ordinal']) for row,hit in zip(occurrences,_hits(occurrences))]
    elif view!='overview':
        ordering='i.n DESC,i.form,k.language,i.item' if order=='frequency' else 'i.form,k.language,i.item'
        rows=[_item(r) for r in db.execute(query+' ORDER BY '+ordering+' LIMIT 100 OFFSET ?',(*args,(current-1)*100))]
    profile_data=dict(view=view,order=order,total=total,denominator=denominator,page=current,pages=pages,rows=rows,selected=selected,example_total=example_total)
    if custom:profile_data['selection']=native_projection.read_many(db,'count_sql_values',[custom+':selection'])[custom+':selection']
    return stats,profile_data,hits


def result(db,payload,*,records=True):
    from corporium.vocabulary_statistics import Collector
    profile,generation,context=parts(payload);stats=statistics(db,payload)
    collector=Collector(db,stats['case'],prepared=True)
    from corporium import statistics_wordsets
    words_relation=statistics_wordsets.word_relation(db)
    for v in long_tasks.steps(_members(db,profile,generation)):
        words=list(db.execute('SELECT position,form FROM '+words_relation+' WHERE version=? ORDER BY ordinal',(v['id'],)))
        morphs=[]
        for m in db.execute('SELECT * FROM count_sql_morphemes WHERE version=? ORDER BY ordinal',(v['id'],)):
            indices=[r[0] for r in db.execute('SELECT word FROM count_sql_morpheme_words WHERE version=? AND ordinal=? ORDER BY word',(v['id'],m['ordinal']))]
            morphs.append(dict(key=json.dumps((m['morpheme'],m['role'])),id=m['morpheme'],form=m['form'],gloss=m['gloss'],kind=m['role'],count=m['n'],indices=indices))
        owner=('independent:' if v['kind']=='independent' else '')+v['owner']
        collector.record_facts(owner,dict(words=words,morphemes=morphs),v['language'],v['text_id'])
    vocabulary=collector.finish(stats)
    if custom_id(payload):
        custom=custom_id(payload)
        selection=native_projection.read_many(db,'count_sql_values',[custom+':selection'])[custom+':selection']
        rows=[]
        for r in db.execute('SELECT ordinal FROM count_sql_custom_rows WHERE custom=? ORDER BY ordinal',(custom,)):
            key=custom+':row:'+str(r[0]);value=native_projection.read_many(db,'count_sql_values',[key])[key]
            value['indices']=[v[0] for v in db.execute('SELECT hit FROM count_sql_custom_indices WHERE custom=? AND ordinal=? ORDER BY hit',(custom,r[0]))]
            rows.append(value)
        vocabulary['selection']=dict(selection,rows=rows)
    value=dict(hits=collector.hits,vocabulary=vocabulary,statistics=stats)
    if context:
        value['languages']=native_projection.read_many(db,'count_sql_frozen',[context+':languages'])[context+':languages']
        if records:
            keys=[r[0] for r in db.execute("SELECT DISTINCT owner FROM count_sql_frozen WHERE owner GLOB ?",(context+':record:*',))]
            value['records']={key.split(':record:',1)[1]:card for key,card in native_projection.read_many(db,'count_sql_frozen',keys).items()}
    return value


def freeze(db,payload,records,languages):
    profile,generation,_=parts(payload);context=uuid.uuid4().hex
    native_projection.write(db,'count_sql_frozen',context+':languages',languages)
    for rid,card in long_tasks.steps(records):native_projection.write(db,'count_sql_frozen',context+':record:'+rid,card)
    db.execute('INSERT INTO count_sql_contexts VALUES(?,?,?,?)',(context,profile,generation,custom_id(payload)))
    return marker(profile,generation,context,custom_id(payload))


def frozen_records(db,payload,owners):
    _,_,context=parts(payload)
    if not context:return {}
    keys=[context+':record:'+key for key in owners]
    return {key.split(':record:',1)[1]:value for key,value in native_projection.read_many(db,'count_sql_frozen',keys).items()}


def value_store(db,value):
    initialize(db);key=uuid.uuid4().hex
    native_projection.write(db,'analysis_native_values',key,value)
    db.execute('INSERT INTO analysis_native_headers VALUES(?)',(key,))
    return VALUE_PREFIX+key


def value_read(db,payload):
    key=payload.removeprefix(VALUE_PREFIX)
    value=native_projection.read_many(db,'analysis_native_values',[key]).get(key)
    if value is None:raise ValueError('分析结果已不存在')
    return value


def occurrence(db,payload,index):
    from corporium import statistics_wordsets
    profile,generation,_=parts(payload);base=0
    for member in _members(db,profile,generation):
        if base+member['slots']>index:
            word=db.execute('SELECT ordinal,position,form FROM '+statistics_wordsets.word_relation(db)+' WHERE version=? AND ordinal=?',(member['id'],index-base)).fetchone()
            if word is None:break
            hit=next(_hits([dict(word,kind=member['kind'],owner=member['owner'])]))
            return hit,frozen_records(db,payload,[hit['entry_id']])
        base+=member['slots']
    raise ValueError('请选择有效例证')


def sections(db,payload):
    profile,generation,context=parts(payload)
    yield 'hits',enumerate(_hits(_occurrences(db,profile,generation)))
    if context:
        def cards():
            owners=[r[0] for r in db.execute('SELECT DISTINCT owner FROM count_sql_frozen WHERE owner GLOB ?',(context+':record:*',))]
            for start in range(0,len(owners),100):
                yield from ((key.split(':record:',1)[1],card) for key,card in native_projection.read_many(db,'count_sql_frozen',owners[start:start+100]).items())
        yield 'records',cards()
    # Full external vocabulary includes all occurrence indices. Build it only
    # at this exchange boundary; normal runs/pages never construct this object.
    complete=result(db,payload,records=False)
    yield 'statistics',complete['statistics']
    yield 'vocabulary',complete['vocabulary']
    if context:yield 'languages',complete['languages']
