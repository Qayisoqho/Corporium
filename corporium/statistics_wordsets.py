"""Immutable counted-word sequences shared by current facts and saved results.

Only positions and normalized forms are shared. Owner language, citations,
morpheme bindings, judgments and display order remain owner/version facts.
"""
from array import array
from collections import OrderedDict
from hashlib import sha256
from itertools import chain
from contextlib import contextmanager
import sys
from corporium import record_sources
from corporium import long_tasks


def word_relation(db):
    """Read old projects and view-free backups without a migration/write."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='count_sql_all_words'").fetchone():return 'count_sql_all_words'
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='count_sql_version_wordsets'").fetchone():return 'count_sql_words'
    return '''(SELECT version,ordinal,position,form,fold FROM count_sql_words
      UNION ALL SELECT s.version,w.ordinal,w.position,v.form,v.fold FROM count_sql_version_wordsets s
      JOIN count_sql_wordset_words w ON w.wordset=s.wordset JOIN count_sql_word_values v ON v.id=w.value)'''


def fact_relation(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='statistics_words'").fetchone():return 'statistics_words'
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='statistics_fact_wordsets'").fetchone():return 'statistics_fact_words'
    return '''(SELECT kind,id,position,form FROM statistics_fact_words
      UNION ALL SELECT f.kind,f.id,w.position,v.form FROM statistics_fact_wordsets f
      JOIN count_sql_wordset_words w ON w.wordset=f.wordset JOIN count_sql_word_values v ON v.id=w.value)'''


def initialize(db):
    from corporium import save_validation
    prior=save_validation.snapshot(db);schema=db.execute('PRAGMA main.schema_version').fetchone()[0]
    record_sources.schema_sql(db, '''
      CREATE TABLE IF NOT EXISTS count_sql_word_values(id INTEGER PRIMARY KEY,form TEXT NOT NULL,fold TEXT NOT NULL,
        UNIQUE(form,fold));
      CREATE TABLE IF NOT EXISTS count_sql_wordsets(id INTEGER PRIMARY KEY,digest BLOB UNIQUE NOT NULL,n INTEGER NOT NULL,
        m INTEGER NOT NULL,c INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS count_sql_wordset_words(wordset INTEGER REFERENCES count_sql_wordsets(id),ordinal INTEGER,position INTEGER,value INTEGER REFERENCES count_sql_word_values(id),
        PRIMARY KEY(wordset,ordinal)) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS count_sql_wordset_value ON count_sql_wordset_words(value,wordset,ordinal);
      CREATE TABLE IF NOT EXISTS count_sql_wordset_forms(wordset INTEGER REFERENCES count_sql_wordsets(id),value INTEGER REFERENCES count_sql_word_values(id),n INTEGER,
        PRIMARY KEY(wordset,value)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS count_sql_version_wordsets(version INTEGER PRIMARY KEY REFERENCES count_sql_versions(id),wordset INTEGER NOT NULL REFERENCES count_sql_wordsets(id));
      CREATE INDEX IF NOT EXISTS count_sql_wordset_versions ON count_sql_version_wordsets(wordset,version);
      CREATE TABLE IF NOT EXISTS count_sql_garbage_wordsets(id INTEGER PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS statistics_fact_wordsets(kind TEXT,id TEXT,wordset INTEGER NOT NULL REFERENCES count_sql_wordsets(id),
        PRIMARY KEY(kind,id)) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS statistics_fact_wordset ON statistics_fact_wordsets(wordset,kind,id);
      CREATE VIEW IF NOT EXISTS statistics_words AS
        SELECT kind,id,position,form FROM statistics_fact_words
        UNION ALL SELECT f.kind,f.id,w.position,v.form FROM statistics_fact_wordsets f
          JOIN count_sql_wordset_words w ON w.wordset=f.wordset JOIN count_sql_word_values v ON v.id=w.value;
    ''')
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='count_sql_words'").fetchone():
        db.execute('''CREATE VIEW IF NOT EXISTS count_sql_all_words AS
          SELECT version,ordinal,position,form,fold FROM count_sql_words
          UNION ALL SELECT s.version,w.ordinal,w.position,v.form,v.fold FROM count_sql_version_wordsets s
            JOIN count_sql_wordset_words w ON w.wordset=s.wordset JOIN count_sql_word_values v ON v.id=w.value''')
    if prior is not None and schema!=db.execute('PRAGMA main.schema_version').fetchone()[0]:
        save_validation.initialize(db,prior)


def drop_backup_views(db):
    db.execute('DROP VIEW IF EXISTS count_sql_all_words')


@contextmanager
def bootstrap_store(db):
    """Build an empty store's reverse postings once, inside the same transaction."""
    row=db.execute("SELECT sql FROM sqlite_master WHERE type='index' AND name='count_sql_wordset_value'").fetchone()
    empty=not db.execute('SELECT 1 FROM count_sql_wordset_words LIMIT 1').fetchone()
    if not row or not empty:
        yield;return
    from corporium import save_validation
    prior=save_validation.snapshot(db)
    db.execute('DROP INDEX count_sql_wordset_value')
    try:yield
    finally:
        db.execute(row[0])
        if prior is not None:save_validation.initialize(db,prior)


class Store:
    def __init__(self,db,*,bulk=False,cache_bytes=32*1024**2,cache_items=65536,batch_nodes=4096,header_items=65536,before_flush=None):
        self.db=db;self.cache=OrderedDict();self.bytes=0;self.bulk=bulk
        self.cache_bytes=cache_bytes;self.cache_items=cache_items;self.batch_nodes=batch_nodes;self.header_items=header_items;self.before_flush=before_flush
        headers=list(db.execute('SELECT digest,id,n,m,c FROM count_sql_wordsets LIMIT ?',(header_items+1,))) if bulk else []
        self.complete=bulk and len(headers)<=header_items
        self.headers={r[0]:tuple(r[1:]) for r in headers[:header_items]}
        self.next_id=db.execute('SELECT COALESCE(max(id),0)+1 FROM count_sql_wordsets').fetchone()[0]
        self.pending=[];self.words=[];self.identities={};self.pending_headers={}

    def flush(self):
        if not self.pending:return
        if self.before_flush:self.before_flush()
        self.db.executemany('INSERT INTO count_sql_wordsets(id,digest,n,m,c) VALUES(?,?,?,?,?)',self.pending)
        self.db.executemany('INSERT INTO count_sql_wordset_words VALUES(?,?,?,?)',self.words)
        self.pending.clear();self.words.clear();self.identities.clear();self.pending_headers.clear()

    def intern(self,words,m,c):
        framed=array('q',chain.from_iterable(words))
        framed.extend((m,c))
        if sys.byteorder!='little':framed.byteswap()
        key=framed.tobytes()
        saved=self.cache.get(key)
        if saved is not None:
            self.cache.move_to_end(key);return saved[0]
        digest=sha256(key).digest()
        found=self.pending_headers.get(digest) or self.headers.get(digest)
        if found is None and not self.complete:
            found=self.db.execute('SELECT id,n,m,c FROM count_sql_wordsets WHERE digest=?',(digest,)).fetchone()
        if found:
            ws=found[0]
            actual=self.identities.get(ws)
            if actual is None:actual=tuple(tuple(r) for r in self.db.execute('SELECT position,value FROM count_sql_wordset_words WHERE wordset=? ORDER BY ordinal',(ws,)))
            if actual!=tuple(words) or tuple(found[1:])!=(len(words),m,c):raise ValueError('统计词序列身份校验失败')
        elif self.bulk:
            ws=self.next_id;self.next_id+=1
            self.pending.append((ws,digest,len(words),m,c));self.identities[ws]=tuple(words)
            self.pending_headers[digest]=(ws,len(words),m,c)
            self.words.extend((ws,i,pos,value) for i,(pos,value) in enumerate(words))
            if len(self.headers)<self.header_items:self.headers[digest]=(ws,len(words),m,c)
            else:self.complete=False
            if len(self.words)>=self.batch_nodes or len(self.pending)>=self.batch_nodes:self.flush()
        else:
            if self.before_flush:self.before_flush()
            ws=self.db.execute('INSERT INTO count_sql_wordsets(digest,n,m,c) VALUES(?,?,?,?)',(digest,len(words),m,c)).lastrowid
            self.db.executemany('INSERT INTO count_sql_wordset_words VALUES(?,?,?,?)',((ws,i,pos,value) for i,(pos,value) in enumerate(words)))
        cost=256+len(key)
        if cost<=self.cache_bytes and self.cache_items>0:
            while self.cache and (self.bytes+cost>self.cache_bytes or len(self.cache)>=self.cache_items):
                _,(_,old)=self.cache.popitem(last=False);self.bytes-=old
            self.cache[key]=(ws,cost);self.bytes+=cost
        return ws


def clear(db,condition,args=()):
    db.execute('INSERT OR IGNORE INTO count_sql_garbage_wordsets SELECT wordset FROM statistics_fact_wordsets WHERE '+condition,args)
    db.execute('DELETE FROM statistics_fact_wordsets WHERE '+condition,args)


def fast(db,kind,frames):
    """Consume complete owner frames and publish only those eligible for counts."""
    db.execute('CREATE TEMP TABLE IF NOT EXISTS statistics_fast_wordsets(owner INTEGER PRIMARY KEY,wordset INTEGER,n INTEGER,m INTEGER,c INTEGER)')
    db.execute('DELETE FROM temp.statistics_fast_wordsets')
    owners={r[0]:r[1] for r in db.execute('SELECT n,id FROM temp.statistics_fast_owners')}
    store=Store(db,bulk=len(owners)>400,before_flush=frames.flush);pending=[];refs=[];sizes=[];seen=set();invalid=[]
    def flush():
        frames.flush()
        store.flush()
        db.executemany('INSERT INTO temp.statistics_fast_wordsets VALUES(?,?,?,?,?)',pending)
        db.executemany('INSERT INTO statistics_fact_wordsets VALUES(?,?,?)',refs)
        db.executemany('INSERT INTO temp.statistics_fast_sizes VALUES(?,?,0)',sizes)
        pending.clear();refs.clear();sizes.clear()
    for owner,raw,words,m,c in frames:
        long_tasks.checkpoint();seen.add(owner)
        if words is None:invalid.append(owner);continue
        ws=store.intern(words,m,c)
        pending.append((owner,ws,len(words),m,c));refs.append((kind,owners[owner],ws))
        sizes.append((owner,raw))
        if len(pending)>=400:flush()
    empty=None
    for owner in owners.keys()-seen:
        if empty is None:empty=store.intern([],0,0)
        pending.append((owner,empty,0,0,0));refs.append((kind,owners[owner],empty))
        sizes.append((owner,0))
        if len(pending)>=400:flush()
    flush()
    store.flush()
    db.executemany('DELETE FROM temp.statistics_fast_owners WHERE n=?',((owner,) for owner in invalid))


def selected_forms(db):
    """Count each selected immutable sequence once, without a second disk copy."""
    db.execute('''CREATE TEMP TABLE IF NOT EXISTS count_sql_set_forms(
      wordset INTEGER,value INTEGER,n INTEGER,PRIMARY KEY(wordset,value)) WITHOUT ROWID''')
    db.execute('DELETE FROM temp.count_sql_set_forms')
    db.execute('''INSERT INTO temp.count_sql_set_forms SELECT w.wordset,w.value,count(*)
      FROM (SELECT DISTINCT s.wordset FROM temp.count_sql_selected_versions v
        CROSS JOIN count_sql_version_wordsets s ON s.version=v.version) selected
      CROSS JOIN count_sql_wordset_words w ON w.wordset=selected.wordset GROUP BY w.wordset,w.value''')


def initial_forms(db,profile,generation,case):
    """Aggregate shared sequences with owner weights, retaining exact grains."""
    db.execute('CREATE TEMP TABLE IF NOT EXISTS count_sql_form_texts(id INTEGER PRIMARY KEY,text_id TEXT UNIQUE)')
    db.execute('DELETE FROM temp.count_sql_form_texts')
    db.execute('''INSERT INTO temp.count_sql_form_texts(text_id) SELECT DISTINCT v.text_id FROM count_sql_members m
      CROSS JOIN count_sql_versions v ON v.id=m.version WHERE m.profile=? AND m.finish IS NULL AND v.text_id IS NOT NULL''',(profile,))
    for sql in (
      'CREATE TEMP TABLE IF NOT EXISTS count_sql_set_members(wordset INTEGER,language TEXT,text INTEGER,n INTEGER,PRIMARY KEY(wordset,language,text)) WITHOUT ROWID',
      'CREATE TEMP TABLE IF NOT EXISTS count_sql_set_keys(wordset INTEGER,language TEXT,item INTEGER,n INTEGER,PRIMARY KEY(wordset,language,item)) WITHOUT ROWID',
      'CREATE TEMP TABLE IF NOT EXISTS count_sql_form_aggregate(item INTEGER,text INTEGER,n INTEGER,sentences INTEGER,PRIMARY KEY(item,text)) WITHOUT ROWID',
      'CREATE TEMP TABLE IF NOT EXISTS count_sql_form_contributions(item INTEGER,version INTEGER,text INTEGER,n INTEGER,PRIMARY KEY(item,version)) WITHOUT ROWID'):
        db.execute(sql)
    for table in ('count_sql_set_members','count_sql_set_keys','count_sql_form_aggregate','count_sql_form_contributions'):
        db.execute('DELETE FROM temp.'+table)
    db.execute('''INSERT INTO temp.count_sql_set_members SELECT s.wordset,v.language,COALESCE(t.id,0),count(*)
      FROM count_sql_members m CROSS JOIN count_sql_versions v ON v.id=m.version
      CROSS JOIN count_sql_version_wordsets s ON s.version=v.id
      LEFT JOIN temp.count_sql_form_texts t ON t.text_id=v.text_id
      WHERE m.profile=? AND m.finish IS NULL GROUP BY s.wordset,v.language,t.id''',(profile,))
    form='w.form' if case else 'w.fold'
    if case:
        # One sequence has exactly one canonical value per normalized form.
        # Keep that grain and aggregate weights directly, without first writing
        # another (wordset,form) relation of hundreds of thousands of rows.
        db.execute('''INSERT INTO temp.count_sql_form_aggregate SELECT k.id,m.text,sum(f.n*m.n),sum(m.n)
          FROM temp.count_sql_set_members m CROSS JOIN temp.count_sql_set_forms f ON f.wordset=m.wordset
          CROSS JOIN count_sql_word_values w ON w.id=f.value CROSS JOIN count_sql_keys k
          ON k.family='forms' AND k.language=m.language AND k.form=w.form AND k.morpheme='' AND k.role=''
          GROUP BY k.id,m.text''')
    else:
        # Case folding can merge several forms inside one owner. Combine them
        # before multiplying owner counts so sentence incidence stays exact.
        db.execute('''INSERT INTO temp.count_sql_set_keys SELECT s.wordset,s.language,k.id,sum(f.n)
          FROM (SELECT DISTINCT wordset,language FROM temp.count_sql_set_members) s
          CROSS JOIN temp.count_sql_set_forms f ON f.wordset=s.wordset CROSS JOIN count_sql_word_values w ON w.id=f.value
          CROSS JOIN count_sql_keys k ON k.family='forms' AND k.language=s.language AND k.form='''+form+''' AND k.morpheme='' AND k.role=''
          GROUP BY s.wordset,s.language,k.id''')
        db.execute('''INSERT INTO temp.count_sql_form_aggregate SELECT k.item,m.text,sum(k.n*m.n),sum(m.n)
          FROM temp.count_sql_set_members m CROSS JOIN temp.count_sql_set_keys k
          ON k.wordset=m.wordset AND k.language=m.language GROUP BY k.item,m.text''')
    # Prior typed versions and structurally complex source facts keep their
    # original rows. They contribute through the same per-version grain.
    db.execute('''INSERT INTO temp.count_sql_form_contributions SELECT k.id,v.id,COALESCE(t.id,0),count(*)
      FROM count_sql_members s CROSS JOIN count_sql_versions v ON v.id=s.version
      LEFT JOIN temp.count_sql_form_texts t ON t.text_id=v.text_id
      CROSS JOIN count_sql_words w ON w.version=v.id CROSS JOIN count_sql_keys k
      ON k.family='forms' AND k.language=v.language AND k.form='''+form+''' AND k.morpheme='' AND k.role=''
      WHERE s.profile=? AND s.finish IS NULL GROUP BY k.id,v.id''',(profile,))
    db.execute('''INSERT INTO temp.count_sql_form_aggregate SELECT item,text,sum(n),count(*)
      FROM temp.count_sql_form_contributions WHERE 1 GROUP BY item,text
      ON CONFLICT(item,text) DO UPDATE SET n=n+excluded.n,sentences=sentences+excluded.sentences''')
    db.execute('''INSERT INTO count_sql_items SELECT ?,a.item,?,NULL,sum(a.n),sum(a.n),sum(a.sentences),sum(a.text<>0),0,k.form,''
      FROM temp.count_sql_form_aggregate a CROSS JOIN count_sql_keys k ON k.id=a.item GROUP BY a.item''',(profile,generation))
    db.execute('''INSERT INTO count_sql_text_items SELECT ?,a.item,COALESCE(t.text_id,'@independent'),a.sentences
      FROM temp.count_sql_form_aggregate a LEFT JOIN temp.count_sql_form_texts t ON t.id=a.text''',(profile,))
