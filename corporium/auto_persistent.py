"""Durable typed owner reviews and bounded, snapshot-pinned live review tokens.

Matching uses the existing semantic matcher with a changed-owner/key projection.
The persisted negative key postings also find new matches and new ambiguities.
Each active review pins an immutable result generation; later updates cannot
alter the rows being applied by an already reviewed transaction.
"""
from collections import Counter,OrderedDict
from contextlib import closing,contextmanager
from hashlib import sha256
from pathlib import Path
import sqlite3
import time
from threading import RLock

from corporium import auto_match_index
from corporium import auto_match_sources
from corporium import auto_preview_store
from corporium import auto_review_compact
from corporium import derived_state
from corporium import grammar
from corporium import long_tasks
from corporium import native_projection
from corporium import record_sources
from corporium import replacement_preview

VERSION=6
PENDING=set()
PENDING_LOCK=RLock()


def initialize(cache):
    fields=','.join(name+(' INTEGER' if name in ('entry_revision','unit_revision','sentence_position') else ' TEXT') for name in auto_preview_store.SOURCE)
    cache.execute('CREATE TABLE IF NOT EXISTS match_rows(n INTEGER PRIMARY KEY,present INTEGER,extra INTEGER,'+fields+','+
                  ','.join(name+' INTEGER' for name in auto_review_compact.EXTRA)+')')
    auto_review_compact.initialize(cache)
    native_projection.initialize(cache,'extra_values')
    record_sources.schema_sql(cache,'''
      CREATE TABLE IF NOT EXISTS coverage(n INTEGER,position INTEGER,member TEXT,PRIMARY KEY(n,position)) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS coverage_member ON coverage(member,n);
      CREATE INDEX IF NOT EXISTS matches_extra ON match_rows(extra,n) WHERE extra IS NOT NULL;
      CREATE INDEX IF NOT EXISTS matches_owner ON match_rows(entry_id,n) WHERE entry_id IS NOT NULL;
      CREATE TABLE IF NOT EXISTS auto_state(id INTEGER PRIMARY KEY,epoch INTEGER,policy TEXT,generation INTEGER);
      CREATE TABLE IF NOT EXISTS auto_owners(kind TEXT,id TEXT,text_sort TEXT,position INTEGER,title TEXT,linked INTEGER,
        start INTEGER,finish INTEGER,PRIMARY KEY(kind,id,start)) WITHOUT ROWID;
      CREATE UNIQUE INDEX IF NOT EXISTS auto_owner_current ON auto_owners(kind,id) WHERE finish IS NULL;
      CREATE INDEX IF NOT EXISTS auto_owner_order ON auto_owners(CASE kind WHEN 'corpus' THEN 0 ELSE 1 END,text_sort,position,id) WHERE finish IS NULL;
      CREATE TABLE IF NOT EXISTS auto_dependency_owners(n INTEGER PRIMARY KEY,kind TEXT NOT NULL,id TEXT NOT NULL,UNIQUE(kind,id));
      CREATE TABLE IF NOT EXISTS auto_order_rows(n INTEGER PRIMARY KEY,category TEXT,phase INTEGER,owner_key INTEGER,sequence INTEGER,start INTEGER,finish INTEGER);
      CREATE INDEX IF NOT EXISTS auto_sort_owner ON auto_order_rows(owner_key,n) WHERE finish IS NULL;
      CREATE INDEX IF NOT EXISTS auto_sort_category ON auto_order_rows(category,phase,owner_key,sequence,n);
      CREATE INDEX IF NOT EXISTS auto_sort_expired ON auto_order_rows(finish,n) WHERE finish IS NOT NULL;
      CREATE INDEX IF NOT EXISTS auto_sort_generation ON auto_order_rows(start,n);
      CREATE VIEW IF NOT EXISTS auto_sort AS SELECT r.n,r.category,r.phase,o.kind,o.id owner,r.sequence,r.start,r.finish
        FROM auto_order_rows r JOIN auto_dependency_owners o ON o.n=r.owner_key;
      CREATE TRIGGER IF NOT EXISTS auto_sort_insert INSTEAD OF INSERT ON auto_sort BEGIN
        INSERT OR IGNORE INTO auto_dependency_owners(kind,id) VALUES(NEW.kind,NEW.owner);
        INSERT INTO auto_order_rows SELECT NEW.n,NEW.category,NEW.phase,o.n,NEW.sequence,NEW.start,NEW.finish
          FROM auto_dependency_owners o WHERE o.kind=NEW.kind AND o.id=NEW.owner;
      END;
      CREATE TRIGGER IF NOT EXISTS auto_sort_update INSTEAD OF UPDATE ON auto_sort BEGIN
        INSERT OR IGNORE INTO auto_dependency_owners(kind,id) VALUES(NEW.kind,NEW.owner);
        UPDATE auto_order_rows SET n=NEW.n,category=NEW.category,phase=NEW.phase,sequence=NEW.sequence,
          owner_key=(SELECT n FROM auto_dependency_owners WHERE kind=NEW.kind AND id=NEW.owner),
          start=NEW.start,finish=NEW.finish WHERE n=OLD.n;
      END;
      CREATE TRIGGER IF NOT EXISTS auto_sort_delete INSTEAD OF DELETE ON auto_sort BEGIN
        DELETE FROM auto_order_rows WHERE n=OLD.n;
      END;
      CREATE INDEX IF NOT EXISTS auto_owner_expired ON auto_owners(finish,kind,id,start) WHERE finish IS NOT NULL;
      CREATE TABLE IF NOT EXISTS auto_retention(id INTEGER PRIMARY KEY,floor INTEGER);
      INSERT OR IGNORE INTO auto_retention VALUES(1,0);
      CREATE TABLE IF NOT EXISTS auto_garbage_templates(owner INTEGER PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS auto_source_rows(key_id INTEGER,owner INTEGER,PRIMARY KEY(key_id,owner)) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS auto_source_owner ON auto_source_rows(owner,key_id);
      CREATE VIEW IF NOT EXISTS auto_source_keys AS SELECT r.key_id,o.kind,o.id owner FROM auto_source_rows r
        JOIN auto_dependency_owners o ON o.n=r.owner;
      CREATE TABLE IF NOT EXISTS auto_keys(id INTEGER PRIMARY KEY,lid TEXT,normal TEXT,gloss BLOB,original TEXT);
      CREATE INDEX IF NOT EXISTS auto_keys_normal ON auto_keys(lid,normal,gloss,id);
      CREATE TABLE IF NOT EXISTS auto_targets(target TEXT,lid TEXT,normal TEXT,gloss BLOB,
        PRIMARY KEY(target,lid,normal,gloss)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS auto_part_targets(target TEXT,lid TEXT,form TEXT,
        PRIMARY KEY(target,lid,form)) WITHOUT ROWID;
    ''')
    columns={'entry_id':'v.id','entry_revision':'v.revision','title':'v.title','sentence_position':'v.position',
             'form':'k.form','gloss':'k.gloss','display_form':'k.display_form','display_gloss':'k.match_gloss','effective_language_id':'k.lid'}
    fields=[]
    for name in auto_preview_store.SOURCE:
        value=('COALESCE('+columns[name]+',m.'+name+')' if name in columns else
               "CASE WHEN v.kind='independent' THEN v.kind WHEN v.n IS NULL THEN m.owner_kind END" if name=='owner_kind' else 'm.'+name)
        fields.append(value+' '+name)
    cache.execute('''CREATE VIEW IF NOT EXISTS matches AS SELECT m.n,m.present,m.extra,'''+','.join(fields)+','+
                  ','.join('m.'+name for name in auto_review_compact.EXTRA)+''' FROM match_rows m
                  LEFT JOIN auto_value_owners v ON v.n=m.owner_value LEFT JOIN auto_value_sources k ON k.n=m.source_value
                  JOIN auto_sort s ON s.n=m.n WHERE s.category='matches' AND s.finish IS NULL''')


class Builder(auto_preview_store.Matches):
    def __init__(self,cache):
        self.writer=cache
        self.templates=OrderedDict();self.template_bytes=0;self.pending=[];self.parts=[]
        self.count=cache.execute('SELECT COALESCE(max(n)+1,0) FROM match_rows').fetchone()[0]
        self.next_template=cache.execute('SELECT COALESCE(max(owner)+1,0) FROM extra_values').fetchone()[0]
        self.multipart=False;self.independent=False
        self.candidates=OrderedDict();self.candidate_bytes=0;self.next_candidate=0
        self.references=OrderedDict();self.reference_bytes=0
    def __del__(self):pass
    def flush(self):
        if not self.pending:return
        columns=('n','present','extra',*auto_preview_store.SOURCE)
        self.writer.executemany('INSERT INTO match_rows('+','.join(columns)+') VALUES('+','.join('?' for _ in columns)+')',self.pending)
        self.writer.executemany('INSERT INTO coverage VALUES(?,?,?)',self.parts)
        self.pending.clear();self.parts.clear()


@contextmanager
def bootstrap_indexes(cache):
    """Sort read indexes once for a genuinely empty review, retaining constraints."""
    if cache.execute('SELECT 1 FROM match_rows LIMIT 1').fetchone() or cache.execute('SELECT 1 FROM auto_source_keys LIMIT 1').fetchone():
        yield;return
    names=('matches_extra','matches_owner','auto_sort_owner','auto_sort_category','auto_sort_current',
           'auto_sort_expired','auto_sort_generation','auto_owner_order','auto_owner_expired','auto_source_owner')
    indexes=list(cache.execute('SELECT name,sql FROM sqlite_master WHERE type=\'index\' AND name IN ('+','.join('?' for _ in names)+')',names))
    for name,_ in indexes:cache.execute('DROP INDEX '+name)
    yield
    for _,sql in indexes:
        long_tasks.checkpoint();cache.execute(sql)


class DirectMatches(Builder):
    """Unpublished strict rows in the final transaction; conflicts can remove them."""
    def __init__(self,cache):
        super().__init__(cache)
        self.start=self.count
        self.attached=False;self.bulk=False;self.order_pending=[]

    @staticmethod
    def decode(db,rows,templates):
        return auto_review_compact.decode(db,rows,templates,auto_preview_store.Matches.decode)

    def stage(self,db,lid,text_id,chosen,selected,numbering):
        return auto_review_compact.stage(self,db,lid,text_id,chosen,selected,numbering)

    def append_ordered(self,row,candidate,position,ordinal):
        n=self.count
        self.append(row,candidate)
        self.order_pending.append((position,ordinal,n))
        if not self.pending:self.flush()

    def flush(self):
        super().flush()
        if self.order_pending:
            self.writer.executemany('UPDATE match_rows SET match_position=?,match_ordinal=? WHERE n=?',self.order_pending)
            self.order_pending.clear()

    def pop_competing(self,units,coverage):
        self.flush();db=self.writer
        for name in ('units','parts'):
            db.execute('CREATE TEMP TABLE auto_direct_'+name+'(value TEXT PRIMARY KEY) WITHOUT ROWID')
        db.executemany('INSERT INTO temp.auto_direct_units VALUES(?)',((x,) for x in units))
        db.executemany('INSERT INTO temp.auto_direct_parts VALUES(?)',((x,) for x in coverage))
        db.execute('CREATE TEMP TABLE auto_direct_competing(n INTEGER PRIMARY KEY)')
        db.execute('''INSERT INTO temp.auto_direct_competing SELECT n FROM match_rows
          WHERE n>=? AND unit_id IN (SELECT value FROM temp.auto_direct_units)''',(self.start,))
        db.execute('''INSERT OR IGNORE INTO temp.auto_direct_competing SELECT c.n FROM temp.auto_direct_parts p
          JOIN coverage c ON c.member=p.value WHERE c.n>=?''',(self.start,))
        cursor=db.execute('SELECT m.* FROM temp.auto_direct_competing c JOIN match_rows m ON m.n=c.n ORDER BY m.n');templates={}
        while rows:=cursor.fetchmany(400):yield from self.decode(db,rows,templates)
        db.execute('DELETE FROM coverage WHERE n IN (SELECT n FROM temp.auto_direct_competing)')
        db.execute('DELETE FROM match_rows WHERE n IN (SELECT n FROM temp.auto_direct_competing)')
        for name in ('units','parts','competing'):db.execute('DROP TABLE temp.auto_direct_'+name)

    def publish(self,generation):
        self.flush()
        if not self.bulk:
            self.writer.execute('''INSERT INTO auto_order_rows SELECT m.n,'matches',0,d.n,m.n,?,NULL
              FROM match_rows m CROSS JOIN auto_owners o ON o.kind=COALESCE(m.owner_kind,'corpus') AND o.id=m.entry_id
              CROSS JOIN auto_dependency_owners d ON d.kind=o.kind AND d.id=o.id
              WHERE m.n>=? AND o.finish IS NULL''',(generation,self.start))
            self._remove_orphans()
            return
        # Validation and order are set operations. n preserves each owner's
        # original match order even when competing rows left gaps in it.
        limits=self.writer.execute('''SELECT min(match_position),max(match_position),min(match_ordinal),max(match_ordinal),
          count(*)=count(match_position) AND count(*)=count(match_ordinal)
            AND min(typeof(match_position)='integer' AND typeof(match_ordinal)='integer')
          FROM match_rows WHERE n>=?''',(self.start,)).fetchone()
        safe=(self.bulk and limits[4] and limits[0] is not None and limits[0]>=0 and limits[2]>=0
              and limits[1]<=(2**63-2-limits[3])//(limits[3]+1))
        sequence='m.match_position*'+str(limits[3]+1)+'+m.match_ordinal' if safe else '''row_number() OVER(
          PARTITION BY d.n ORDER BY COALESCE(m.match_position,m.n),COALESCE(m.match_ordinal,0),m.n)-1'''
        if safe:
            self.writer.execute('''CREATE TEMP TABLE auto_review_owner_map(value INTEGER PRIMARY KEY,owner INTEGER)''')
            self.writer.execute('''INSERT INTO temp.auto_review_owner_map SELECT v.n,d.n FROM auto_value_owners v
              JOIN auto_owners o ON o.kind=v.kind AND o.id=v.id AND o.finish IS NULL
              JOIN auto_dependency_owners d ON d.kind=v.kind AND d.id=v.id WHERE v.generation=?''',(generation,))
            self.writer.execute('''INSERT INTO auto_order_rows SELECT m.n,'matches',0,d.owner,'''+sequence+''',?,NULL
              FROM match_rows m CROSS JOIN temp.auto_review_owner_map d ON d.value=m.owner_value WHERE m.n>=?''',(generation,self.start))
            self.writer.execute('DROP TABLE temp.auto_review_owner_map')
            extra=' AND m.owner_value IS NULL'
        else:extra=''
        self.writer.execute('''INSERT INTO auto_order_rows SELECT m.n,'matches',0,d.n,'''+sequence+''',?,NULL
          FROM match_rows m LEFT JOIN auto_value_owners v ON v.n=m.owner_value
          CROSS JOIN auto_owners o ON o.kind=COALESCE(v.kind,m.owner_kind,'corpus') AND o.id=COALESCE(v.id,m.entry_id)
          CROSS JOIN auto_dependency_owners d ON d.kind=o.kind AND d.id=o.id
          WHERE m.n>=? AND o.finish IS NULL'''+extra,(generation,self.start))
        self._remove_orphans()

    def _remove_orphans(self):
        self.writer.execute('DELETE FROM coverage WHERE n>=? AND n NOT IN (SELECT n FROM auto_order_rows)',(self.start,))
        self.writer.execute('DELETE FROM match_rows WHERE n>=? AND n NOT IN (SELECT n FROM auto_order_rows)',(self.start,))


class PersistentMatches(auto_preview_store.Matches):
    def __init__(self,path,generation):
        self.path=Path(path);self.writer=None;self.lock=RLock()
        self.generation=generation
        with self.connection() as reader:
            active,args=self.active(reader,'s')
            self.count=reader.execute("SELECT count(*) FROM auto_sort s WHERE s.category='matches' AND "+active,args).fetchone()[0]
            self.independent=reader.execute("SELECT 1 FROM auto_sort s WHERE s.category='matches' AND s.kind='independent' AND "+active+' LIMIT 1',args).fetchone() is not None
        self.multipart=False
    def __del__(self):pass
    @contextmanager
    def connection(self):
        from corporium import auto_link_update
        try:
            with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True)) as connection:
                connection.row_factory=sqlite3.Row;connection.execute('BEGIN')
                floor=connection.execute('SELECT floor FROM auto_retention WHERE id=1').fetchone()
                if floor is None or self.generation<floor[0]:raise ValueError(auto_link_update.STALE)
                yield connection
        except sqlite3.OperationalError as error:
            raise ValueError(auto_link_update.STALE) from error
    def active(self,reader,alias):
        state=reader.execute('SELECT generation FROM auto_state WHERE id=1').fetchone()
        if state is not None and state[0]==self.generation:return alias+'.finish IS NULL',[]
        return alias+'.start<=? AND ('+alias+'.finish IS NULL OR '+alias+'.finish>?)',[self.generation,self.generation]
    def seal(self):pass
    def _offset_rows(self,reader,offset,limit):
        # Skip ordered narrow identities before fetching wide/compact bodies.
        # MATERIALIZED keeps the OFFSET inside this bounded page, including
        # current owner metadata used by both the renderer and cursor.
        return reader.execute('''WITH page AS MATERIALIZED(
          SELECT s.n,o.position current_position,o.title current_title,
            s.phase cursor_phase,CASE o.kind WHEN 'corpus' THEN 0 ELSE 1 END cursor_kind,
            o.text_sort cursor_text,o.id cursor_owner,s.sequence cursor_sequence
          FROM auto_owners o INDEXED BY auto_owner_order
          CROSS JOIN auto_dependency_owners d ON d.kind=o.kind AND d.id=o.id
          CROSS JOIN auto_order_rows s ON s.owner_key=d.n
          WHERE o.finish IS NULL AND s.finish IS NULL AND s.category='matches' AND s.phase=0
          ORDER BY CASE o.kind WHEN 'corpus' THEN 0 ELSE 1 END,o.text_sort,o.position,o.id,s.sequence,s.n
          LIMIT ? OFFSET ?)
          SELECT m.*,p.current_position,p.current_title,p.cursor_phase,p.cursor_kind,p.cursor_text,p.cursor_owner,p.cursor_sequence
          FROM page p CROSS JOIN match_rows m ON m.n=p.n
          ORDER BY p.cursor_kind,p.cursor_text,p.current_position,p.cursor_owner,p.cursor_sequence,p.n''',(limit,offset))
    def _rows(self,reader,category,offset=0,limit=None,after=None):
        if category=='matches' and after is None and limit is not None and offset>=self.count:
            # Retention is still validated by connection(); a known empty page
            # needs no scan of all preceding matches.
            limit=0;offset=0
        sactive,sargs=self.active(reader,'s');oactive,oargs=self.active(reader,'o')
        if category=='matches' and sactive=='s.finish IS NULL' and self.count>auto_preview_store.PAGE:
            # All strict rows have phase zero. Drive their current owners in
            # display order, then seek that owner's rows; LIMIT can stop after
            # the visible page instead of sorting every match in the language.
            if after is not None and after[0]==0 and limit is not None:
                from corporium import auto_review_seek
                return auto_review_seek.rows(reader,after,limit)
            if after is None and offset>0 and limit:
                return self._offset_rows(reader,offset,limit)
            query='''SELECT m.*,o.position current_position,o.title current_title,
              s.phase cursor_phase,CASE o.kind WHEN 'corpus' THEN 0 ELSE 1 END cursor_kind,
              o.text_sort cursor_text,o.id cursor_owner,s.sequence cursor_sequence
              FROM auto_owners o INDEXED BY auto_owner_order CROSS JOIN auto_sort s
                ON s.kind=o.kind AND s.owner=o.id AND s.category='matches'
              CROSS JOIN match_rows m ON m.n=s.n WHERE o.finish IS NULL AND s.finish IS NULL AND s.phase=0
              '''
            args=[]
            if after is not None:
                query+=''' AND (CASE o.kind WHEN 'corpus' THEN 0 ELSE 1 END,o.text_sort,o.position,o.id)>=(?,?,?,?)'''
                args.extend(after[1:5])
            ordering="CASE o.kind WHEN 'corpus' THEN 0 ELSE 1 END,o.text_sort,o.position,o.id,s.sequence,s.n"
        else:
            query='''SELECT m.*,o.position current_position,o.title current_title,
              s.phase cursor_phase,CASE o.kind WHEN 'corpus' THEN 0 ELSE 1 END cursor_kind,
              o.text_sort cursor_text,o.id cursor_owner,s.sequence cursor_sequence FROM auto_sort s
              JOIN match_rows m ON m.n=s.n JOIN auto_owners o ON o.kind=s.kind AND o.id=s.owner
              WHERE s.category=? AND '''+sactive+' AND '+oactive
            args=[category,*sargs,*oargs]
            ordering="s.phase,CASE s.kind WHEN 'corpus' THEN 0 ELSE 1 END,o.text_sort,o.position,s.owner,s.sequence,s.n"
        if after is not None:
            query+=" AND (s.phase,CASE s.kind WHEN 'corpus' THEN 0 ELSE 1 END,o.text_sort,o.position,s.owner,s.sequence,s.n)>(?,?,?,?,?,?,?)"
            args.extend(after)
        query+=' ORDER BY '+ordering
        if limit is not None:
            query+=' LIMIT ?';args.append(limit)
            if after is None:query+=' OFFSET ?';args.append(offset)
        return reader.execute(query,args)
    def _decode(self,reader,rows,templates):
        values=auto_review_compact.decode(reader,rows,templates,auto_preview_store.Matches.decode)
        for row,value in zip(rows,values):
            if 'sentence_position' in value:value['sentence_position']=row['current_position']
            if 'title' in value:value['title']=row['current_title']
        return values
    def __iter__(self):
        with self.lock,self.connection() as reader:
            cursor=self._rows(reader,'matches');templates={}
            while rows:=cursor.fetchmany(400):yield from self._decode(reader,rows,templates)
    def page(self,offset=0):
        with self.lock,self.connection() as reader:return self._decode(reader,self._rows(reader,'matches',offset,auto_preview_store.PAGE).fetchall(),{})
    def key_page(self,category='matches',offset=0,after=None):
        if after is not None and (not isinstance(after,list) or len(after)!=7):raise ValueError('分页位置无效，请重新预览')
        with self.lock,self.connection() as reader:
            rows=self._rows(reader,category,offset,auto_preview_store.PAGE,after).fetchall()
            key=[rows[-1][name] for name in ('cursor_phase','cursor_kind','cursor_text','current_position','cursor_owner','cursor_sequence','n')] if rows else None
            return self._decode(reader,rows,{}),key
    def category(self,name):
        with self.lock,self.connection() as reader:
            cursor=self._rows(reader,name);values=[];templates={}
            while rows:=cursor.fetchmany(400):values.extend(self._decode(reader,rows,templates))
            return values
    def overlapping(self):
        with self.lock,self.connection() as reader:
            active,args=self.active(reader,'s')
            return reader.execute("SELECT 1 FROM coverage c JOIN auto_sort s ON s.n=c.n WHERE s.category='matches' AND "+active+' GROUP BY c.member HAVING count(DISTINCT c.n)>1 LIMIT 1',args).fetchone() is not None
    def affected_visible(self,visible):
        if not visible:return []
        with self.lock,self.connection() as reader:
            active,args=self.active(reader,'s')
            affected={r[0] for r in reader.execute("SELECT DISTINCT s.owner FROM auto_sort s WHERE s.category='matches' AND "+active+' AND s.owner IN ('+','.join('?' for _ in visible)+')',[*args,*visible])}
        return [owner for owner in visible if owner in affected]
    def already_linked(self):
        with self.connection() as reader:
            active,args=self.active(reader,'o')
            return reader.execute('SELECT COALESCE(sum(linked),0) FROM auto_owners o WHERE '+active,args).fetchone()[0]


def _normal(value,options):
    _,symbols,position=options
    if not symbols:return value
    return value.strip(symbols) if position=='edges' else value.translate(str.maketrans('','',symbols))


def _index(db,lid,options):
    tags=grammar.listing(db);tag_names={t['id']:t['symbol'] for t in tags};lookups={}
    for tag in tags:
        for name in (tag['symbol'],*tag['aliases']):lookups.setdefault(tag['language_id'],{})[name.casefold()]=tag['id']
    auto_match_index.prepare(db,lid,options[0],tags,lookups,tag_names,auto_match_sources.word_cache(db,_pinned=True))
    return sha256(repr([(t['id'],t['language_id'],t['symbol'],t['aliases']) for t in tags]).encode()).hexdigest()


class _CommittedIndex:
    """One connection's just-committed native preparation, never stored."""
    def __init__(self,db,lid,options,token,policy):
        self.db=db;self.lid=lid;self.options=tuple(options);self.token=token
        self.policy=policy;self.changes=db.total_changes

    def valid(self,db,lid,options,token):
        return (self.db is db and self.lid==lid and self.options==tuple(options)
                and self.token==token and self.changes==db.total_changes)


def prepare_committed(db,lid,options):
    """Fresh official read workers may commit only their disposable index stage.

    General callers, nested edits and undo writers never acquire this authority.
    A changed source between stages is handled by the normal pinned fallback.
    """
    from corporium import journal
    if db.total_changes or journal.action.get() or not record_sources.native(db):return False
    token=derived_state.stamp(db)
    if token is None or replacement_preview.snapshot(db) is None:return False
    if not db.in_transaction:db.execute('BEGIN')
    db.execute('SAVEPOINT auto_committed_index')
    try:policy=_index(db,lid,options)
    except BaseException as error:
        if db.in_transaction:
            db.execute('ROLLBACK TO auto_committed_index');db.execute('RELEASE auto_committed_index')
        if isinstance(error,sqlite3.OperationalError) and str(error) in ('attempt to write a readonly database','database is locked'):
            return False
        raise
    db.execute('RELEASE auto_committed_index')
    if derived_state.stamp(db)!=token:
        from corporium import auto_link_update
        raise ValueError(auto_link_update.STALE)
    long_tasks.checkpoint();db.commit();db.execute('BEGIN')
    return _CommittedIndex(db,lid,options,token,policy) if derived_state.stamp(db)==token else False


def _source_owners(db,lid,text_id,owners=None,numbering=None):
    if owners is not None:
        db.execute('CREATE TEMP TABLE IF NOT EXISTS auto_durable_owners(kind TEXT,id TEXT,n INTEGER,PRIMARY KEY(kind,id)) WITHOUT ROWID')
        db.execute('DELETE FROM temp.auto_durable_owners')
        db.executemany('INSERT INTO temp.auto_durable_owners(kind,id) VALUES(?,?)',owners)
    if text_id!='@independent':
        source='temp.auto_durable_owners a CROSS JOIN entries e ON e.id=a.id JOIN texts t ON t.id=e.text_id' if owners is not None else 'texts t JOIN entries e ON e.text_id=t.id'
        where=" AND a.kind='corpus'" if owners is not None else ''
        args=[lid]
        if text_id:where+=' AND t.id=?';args.append(text_id)
        yield from db.execute("SELECT 'corpus',e.id,t.id,e.position,t.title FROM "+source+' WHERE t.language_id=?'+where,args)
    if text_id in ('','@independent'):
        if numbering is None:
            from corporium.auto_example_order import Numbering
            numbering=Numbering(db,lid)
        numbering.prepare('auto_durable_owners' if owners is not None else None)
        yield from db.execute("SELECT 'independent',id,'',position,'独立例句库' FROM temp.auto_match_example_order")


def _signatures(db,targets,options):
    for target in targets:
        for row in db.execute('SELECT DISTINCT lid,form_key,gloss_key FROM auto_match_targets WHERE lexeme_id=?',(target,)):
            yield target,row['lid'],_normal(row['form_key'],options),row['gloss_key']


def _parts(db,targets):
    if not db.execute('SELECT 1 FROM auto_match_multipart LIMIT 1').fetchone():return
    from corporium import dictionary_rows, multipart_forms
    from corporium.lexicon import auto_definitions
    tags=grammar.listing(db);names={tag['id']:tag['symbol'] for tag in tags};lookups={}
    for tag in tags:
        for name in (tag['symbol'],*tag['aliases']):lookups.setdefault(tag['language_id'],{})[name.casefold()]=tag['id']
    selected=[target for target in targets if db.execute('SELECT 1 FROM auto_match_multipart WHERE id=? LIMIT 1',(target,)).fetchone()]
    for start in range(0,len(selected),200):
        for target in dictionary_rows.targets(db,selected[start:start+200],prepare=False).values():
            for _,parts,_ in auto_definitions(target,lookups.get(target['language_id'],{}),names):
                if parts:yield target['id'],target['language_id'],multipart_forms.key(parts[0]['text'])


def _key_owners(db,cache,keys,lid,text_id):
    owners=set()
    for key in keys:
        owners.update((r[0],r[1]) for r in cache.execute('SELECT kind,owner FROM auto_source_keys WHERE key_id=?',(key,)))
        for r in db.execute('SELECT DISTINCT a.kind,a.owner_id FROM auto_match_occurrences o JOIN auto_match_owners a ON a.id=o.owner WHERE o.key_id=?',(key,)):
            owners.add(('independent' if r[0] else 'corpus',r[1]))
    return owners


def _affected(db,cache,events,lid,options,policy_changed):
    owners={(kind.removesuffix('-meta'),owner) for kind,owner,_ in events if kind in ('corpus','independent','corpus-meta','independent-meta')}
    if any(kind=='all' for kind,_,_ in events):return None
    targets={owner for kind,owner,_ in events if kind in ('target','target-meta')}
    for target in tuple(targets):targets.update(r[0] for r in db.execute('SELECT lexeme_id FROM morpheme_components WHERE morpheme_id=?',(target,)))
    if policy_changed:
        targets.update(r[0] for r in cache.execute('SELECT DISTINCT target FROM auto_targets'))
        targets.update(r[0] for r in db.execute('SELECT DISTINCT lexeme_id FROM auto_match_targets'))
    signatures=set(tuple(r) for target in targets for r in cache.execute('SELECT lid,normal,gloss FROM auto_targets WHERE target=?',(target,)))
    signatures.update(row[1:] for row in _signatures(db,targets,options))
    keys=set()
    for language,normal,gloss in signatures:
        keys.update(r[0] for r in cache.execute('SELECT id FROM auto_keys WHERE lid=? AND normal=? AND gloss=?',(language,normal,gloss)))
        symbols,position=options[1:]
        column='form_key' if not symbols else ('edge_key' if position=='edges' else 'all_key') if symbols=='-=.' else None
        if column:
            keys.update(r[0] for r in db.execute('SELECT id FROM auto_match_keys WHERE lid=? AND '+column+'=? AND gloss_key=?',(language,normal,gloss)))
        else:
            for row in db.execute('SELECT id,form_key FROM auto_match_keys WHERE lid=? AND gloss_key=?',(language,gloss)):
                if _normal(row['form_key'],options)==normal:keys.add(row['id'])
    firsts={(r[0],r[1]) for target in targets for r in cache.execute('SELECT lid,form FROM auto_part_targets WHERE target=?',(target,))}
    firsts.update(row[1:] for row in _parts(db,targets))
    for language,form in firsts:
        keys.update(r[0] for r in db.execute('SELECT id FROM auto_match_keys WHERE lid=? AND form_key=?',(language,form)))
        # Old source IDs may have been retired by the native index update.
        keys.update(r[0] for r in cache.execute('SELECT id FROM auto_keys WHERE lid=? AND original=?',(language,form)))
    if policy_changed:
        for row in db.execute('SELECT id,lid,form_key,gloss_key FROM auto_match_keys'):
            old=cache.execute('SELECT lid,normal,gloss FROM auto_keys WHERE id=?',(row['id'],)).fetchone()
            if old is None or tuple(old)!=(row['lid'],_normal(row['form_key'],options),row['gloss_key']):keys.add(row['id'])
    owners.update(_key_owners(db,cache,keys,lid,options[0]))
    for kind,owner,_ in events:
        if kind=='language':return None
        if kind=='text':
            owners.update(('corpus',r[0]) for r in db.execute('SELECT id FROM entries WHERE text_id=?',(owner,)))
            owners.update((r[0],r[1]) for r in cache.execute('SELECT kind,id FROM auto_owners WHERE text_sort=? AND finish IS NULL',(owner,)))
    return owners


def _write(db,cache,lid,options,owners,raw,generation,numbering=None):
    full=owners is None
    direct=raw.get('matches')
    bulk=isinstance(direct,DirectMatches) and direct.bulk
    if full:
        cache.execute('UPDATE auto_order_rows SET finish=? WHERE finish IS NULL',(generation,))
        cache.execute('UPDATE auto_owners SET finish=? WHERE finish IS NULL',(generation,))
        for table in ('auto_source_rows','auto_keys','auto_targets','auto_part_targets'):cache.execute('DELETE FROM '+table)
        metadata=None if bulk else list(_source_owners(db,lid,options[0],numbering=numbering))
        if metadata is not None:owners={(r[0],r[1]) for r in metadata}
    else:
        metadata=list(_source_owners(db,lid,options[0],owners,numbering))
        # A word edit does not renumber the library. Only inserted/deleted or
        # reordered independent owners require revising following headers.
        new_numbers={r[1]:r[3] for r in metadata if r[0]=='independent'}
        old_numbers={owner:(cache.execute("SELECT position FROM auto_owners WHERE kind='independent' AND id=? AND finish IS NULL",(owner,)).fetchone() or (None,))[0]
                     for kind,owner in owners if kind=='independent'}
        renumber=any(old_numbers[owner]!=new_numbers.get(owner) for owner in old_numbers)
        cache.execute('CREATE TEMP TABLE IF NOT EXISTS auto_updated(kind TEXT,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID')
        cache.execute('DELETE FROM temp.auto_updated');cache.executemany('INSERT INTO temp.auto_updated VALUES(?,?)',owners)
        old_keys={r[0] for r in cache.execute('''SELECT DISTINCT r.key_id FROM temp.auto_updated u
          CROSS JOIN auto_dependency_owners o ON o.kind=u.kind AND o.id=u.id CROSS JOIN auto_source_rows r ON r.owner=o.n''')}
        cache.execute('''UPDATE auto_order_rows SET finish=? WHERE finish IS NULL AND owner_key IN (
          SELECT o.n FROM temp.auto_updated u JOIN auto_dependency_owners o ON o.kind=u.kind AND o.id=u.id)''',(generation,))
        cache.execute('UPDATE auto_owners SET finish=? WHERE finish IS NULL AND (kind,id) IN (SELECT kind,id FROM temp.auto_updated)',(generation,))
        cache.execute('DELETE FROM auto_source_rows WHERE owner IN (SELECT o.n FROM temp.auto_updated u JOIN auto_dependency_owners o ON o.kind=u.kind AND o.id=u.id)')
    linked=raw['_owner_linked']
    if metadata is None:
        cache.execute('CREATE TEMP TABLE auto_review_linked(kind TEXT,id TEXT,n INTEGER,PRIMARY KEY(kind,id)) WITHOUT ROWID')
        cache.executemany('INSERT INTO temp.auto_review_linked VALUES(?,?,?)',((*key,n) for key,n in linked.items()))
        cache.execute('''INSERT INTO auto_owners SELECT h.kind,h.id,h.text_sort,h.position,h.title,COALESCE(l.n,0),?,NULL
          FROM auto_value_owners h LEFT JOIN temp.auto_review_linked l ON l.kind=h.kind AND l.id=h.id WHERE h.generation=?''',(generation,generation))
        cache.execute('DROP TABLE temp.auto_review_linked')
    else:
        cache.executemany('INSERT INTO auto_owners VALUES(?,?,?,?,?,?,?,NULL)',((*tuple(row),linked.get((row[0],row[1]),0),generation) for row in metadata))
    # Rank/display metadata is narrow and independent of the semantic matches.
    # Deleting an independent example changes following visible numbers.
    if not full and renumber:
        cache.execute('CREATE TEMP TABLE IF NOT EXISTS auto_library_numbers(id TEXT PRIMARY KEY,position INTEGER) WITHOUT ROWID')
        cache.execute('DELETE FROM temp.auto_library_numbers')
        cache.executemany('INSERT INTO temp.auto_library_numbers VALUES(?,?)',
            (tuple(r) for r in db.execute('SELECT id,row_number() OVER(ORDER BY rowid) FROM dictionary_examples WHERE language_id=?',(lid,))))
        # Close only the headers whose visible number changes; prior reviews
        # retain the number they actually displayed.
        cache.execute("UPDATE auto_owners SET finish=? WHERE kind='independent' AND finish IS NULL AND start<? AND EXISTS(SELECT 1 FROM temp.auto_library_numbers n WHERE n.id=auto_owners.id AND n.position<>auto_owners.position)",(generation,generation))
        cache.execute("INSERT INTO auto_owners SELECT o.kind,o.id,o.text_sort,n.position,o.title,o.linked,?,NULL FROM auto_owners o JOIN temp.auto_library_numbers n ON n.id=o.id WHERE o.kind='independent' AND o.finish=? AND NOT EXISTS(SELECT 1 FROM auto_owners a WHERE a.kind=o.kind AND a.id=o.id AND a.finish IS NULL)",(generation,generation))
    if metadata is None:
        cache.execute('''INSERT OR IGNORE INTO auto_dependency_owners(kind,id) SELECT kind,id FROM auto_value_owners WHERE generation=?''',(generation,))
    else:cache.executemany('INSERT OR IGNORE INTO auto_dependency_owners(kind,id) VALUES(?,?)',((r[0],r[1]) for r in metadata))
    if isinstance(direct,DirectMatches):direct.publish(generation)
    else:direct=None
    builder=Builder(cache);sequences=Counter();pending=[]
    current_owners=({(r[0],r[1]) for r in metadata} if metadata is not None else
                    {tuple(r) for r in cache.execute('SELECT kind,id FROM auto_value_owners WHERE generation=?',(generation,))}
                    if any(raw.get(name) for name in ('ambiguous','suggestions','multipart_warnings')) else set())
    for category in ('matches','ambiguous','suggestions','multipart_warnings'):
        if category=='matches' and direct is not None:continue
        for row in long_tasks.steps(raw.get(category,())):
            kind=row.get('owner_kind',row.get('multipart_group',{}).get('kind',row.get('kind') if row.get('kind') in ('corpus','independent') else 'corpus'))
            owner=row.get('entry_id',row.get('id'))
            if (kind,owner) not in current_owners:continue
            phase=row.pop('_durable_phase',3 if row.get('multipart_group') else 0)
            sequence=sequences[category,phase,kind,owner];sequences[category,phase,kind,owner]+=1
            n=builder.count;builder.append(row)
            pending.append((n,category,phase,kind,owner,sequence,generation,None))
            if len(pending)>=400:
                builder.flush();cache.executemany('INSERT INTO auto_sort VALUES(?,?,?,?,?,?,?,?)',pending);pending.clear()
    builder.flush()
    if pending:cache.executemany('INSERT INTO auto_sort VALUES(?,?,?,?,?,?,?,?)',pending)
    if direct is not None and direct.bulk:
        # The attached native image is immutable for this operation. Preserve
        # all negative postings, including keys with no current candidate.
        cache.create_function('auto_review_normal',1,lambda value:_normal(value,options),deterministic=True)
        cache.execute('''INSERT OR REPLACE INTO auto_keys SELECT k.id,k.lid,auto_review_normal(k.form_key),k.gloss_key,k.form_key
          FROM (SELECT DISTINCT r.key_id FROM auto_value_owners h
            CROSS JOIN auto_source.auto_match_owners a ON a.kind=CASE h.kind WHEN 'corpus' THEN 0 ELSE 1 END AND a.owner_id=h.id
            CROSS JOIN auto_source.auto_match_occurrences r ON r.kind=a.kind AND r.owner=a.id WHERE h.generation=?) q
          CROSS JOIN auto_source.auto_match_keys k ON k.id=q.key_id''',(generation,))
        cache.execute('''INSERT OR IGNORE INTO auto_source_rows SELECT r.key_id,d.n FROM auto_value_owners h
          CROSS JOIN auto_dependency_owners d ON d.kind=h.kind AND d.id=h.id
          CROSS JOIN auto_source.auto_match_owners a ON a.kind=CASE h.kind WHEN 'corpus' THEN 0 ELSE 1 END AND a.owner_id=h.id
          CROSS JOIN auto_source.auto_match_occurrences r ON r.kind=a.kind AND r.owner=a.id WHERE h.generation=?''',(generation,))
        cache.execute('INSERT OR IGNORE INTO auto_garbage_generations VALUES(?)',(generation,))
        if not full:
            cache.executemany('DELETE FROM auto_keys WHERE id=? AND NOT EXISTS(SELECT 1 FROM auto_source_keys WHERE key_id=auto_keys.id)',((key,) for key in old_keys))
        return owners
    mapping=('SELECT kind,id,n FROM auto_dependency_owners' if full else
             '''SELECT o.kind,o.id,o.n FROM temp.auto_updated u CROSS JOIN auto_dependency_owners o ON o.kind=u.kind AND o.id=u.id
                WHERE EXISTS(SELECT 1 FROM auto_owners h WHERE h.kind=o.kind AND h.id=o.id AND h.finish IS NULL)''')
    db.execute('CREATE TEMP TABLE IF NOT EXISTS auto_durable_owners(kind TEXT,id TEXT,n INTEGER,PRIMARY KEY(kind,id)) WITHOUT ROWID')
    db.execute('DELETE FROM temp.auto_durable_owners');db.executemany('INSERT INTO temp.auto_durable_owners VALUES(?,?,?)',(tuple(r) for r in cache.execute(mapping)))
    keys=db.execute('''WITH selected_keys AS MATERIALIZED (SELECT DISTINCT o.key_id FROM temp.auto_durable_owners s
      CROSS JOIN auto_match_owners a ON a.kind=CASE s.kind WHEN 'corpus' THEN 0 ELSE 1 END AND a.owner_id=s.id
      CROSS JOIN auto_match_occurrences o ON o.kind=a.kind AND o.owner=a.id)
      SELECT k.id,k.lid,k.form_key,k.gloss_key FROM selected_keys s CROSS JOIN auto_match_keys k ON k.id=s.key_id''')
    cache.executemany('INSERT OR REPLACE INTO auto_keys VALUES(?,?,?,?,?)',((r['id'],r['lid'],_normal(r['form_key'],options),r['gloss_key'],r['form_key']) for r in keys))
    postings=db.execute('''SELECT DISTINCT o.key_id,s.n FROM temp.auto_durable_owners s
      CROSS JOIN auto_match_owners a ON a.kind=CASE s.kind WHEN 'corpus' THEN 0 ELSE 1 END AND a.owner_id=s.id
      CROSS JOIN auto_match_occurrences o ON o.kind=a.kind AND o.owner=a.id ORDER BY o.key_id,s.n''')
    cache.executemany('INSERT OR IGNORE INTO auto_source_rows VALUES(?,?)',(tuple(r) for r in postings))
    if not full:
        cache.executemany('DELETE FROM auto_keys WHERE id=? AND NOT EXISTS(SELECT 1 FROM auto_source_keys WHERE key_id=auto_keys.id)',((key,) for key in old_keys))
    return owners


def plan(db,lid,options,*,prepare_index,committed=False):
    if not db.in_transaction:db.execute('BEGIN')
    if not prepare_index or not record_sources.native(db) or derived_state.stamp(db) is None:return None
    namespace='auto-'+str(VERSION)+'-'+lid+'-'+sha256(repr(options).encode()).hexdigest()
    with derived_state.store(db,namespace) as (cache,token):
        if cache is None:return None
        job=long_tasks.CURRENT.get()
        if job is not None:cache.set_progress_handler(lambda:int(job['cancel'].is_set()),5000)
        # Prove the committed source before disposable index writes can spill
        # the DELETE-journal pager and exclude the independent observer.
        if isinstance(committed,_CommittedIndex) and committed.valid(db,lid,options,token):
            # Re-preparing here mutates TEMP peer tables even with no dirty
            # source. total_changes includes those rows and would wrongly
            # disable the committed bulk lane. Reuse only this connection's
            # unchanged, verified preparation; arbitrary/nested callers retain
            # the original preparation and no-commit fallback below.
            policy=committed.policy;committed=True
        else:
            explicit=committed is True
            changes=db.total_changes
            try:policy=_index(db,lid,options)
            except sqlite3.OperationalError as error:
                if str(error) in ('attempt to write a readonly database','database is locked'):return None
                raise
            committed=explicit and changes==db.total_changes
        if derived_state.stamp(db)!=token or replacement_preview.snapshot(db) is None:return None
        initialize(cache)
        if committed:auto_review_compact.attach(db,cache,token)
        previous=cache.execute('SELECT epoch,policy,generation FROM auto_state WHERE id=1').fetchone()
        if previous is not None and previous['epoch']>token[1]:return None
        events=derived_state.changes(db,previous['epoch']) if previous is not None else []
        owners=None if previous is None else _affected(db,cache,events,lid,options,previous['policy']!=policy)
        targets={owner for kind,owner,_ in events if kind in ('target','target-meta')}
        for target in tuple(targets):targets.update(r[0] for r in db.execute('SELECT lexeme_id FROM morpheme_components WHERE morpheme_id=?',(target,)))
        generation=previous['generation'] if previous is not None else 0
        if owners is None or owners:
            generation+=1
            from corporium import lexicon
            from corporium.auto_example_order import Numbering
            numbering=Numbering(db,lid)
            with bootstrap_indexes(cache):
                sink=DirectMatches(cache);sink.generation=generation
                sink.attached=committed
                raw=lexicon.auto_link_plan(db,lid,*options,review=False,prepare_index=True,_owners=owners,_collect_owners=True,_persistent=False,
                                          _sink=sink,_numbering=numbering)
                _write(db,cache,lid,options,owners,raw,generation,numbering)
        full_targets=previous is None or any(kind=='all' for kind,_,_ in events) or previous['policy']!=policy
        if previous is None or any(kind=='all' for kind,_,_ in events):
            targets={r[0] for r in db.execute('SELECT DISTINCT lexeme_id FROM auto_match_targets')}
        if previous is not None and previous['policy']!=policy:
            targets.update(r[0] for r in cache.execute('SELECT DISTINCT target FROM auto_targets'))
            targets.update(r[0] for r in db.execute('SELECT DISTINCT lexeme_id FROM auto_match_targets'))
        if full_targets:
            if owners is not None:
                cache.execute('DELETE FROM auto_targets');cache.execute('DELETE FROM auto_part_targets')
        else:
            cache.executemany('DELETE FROM auto_targets WHERE target=?',((target,) for target in targets))
            cache.executemany('DELETE FROM auto_part_targets WHERE target=?',((target,) for target in targets))
        if committed and full_targets:
            cache.create_function('auto_review_normal',1,lambda value:_normal(value,options),deterministic=True)
            cache.execute('''INSERT OR IGNORE INTO auto_targets SELECT lexeme_id,lid,auto_review_normal(form_key),gloss_key
              FROM auto_source.auto_match_targets''')
        else:cache.executemany('INSERT OR IGNORE INTO auto_targets VALUES(?,?,?,?)',_signatures(db,targets,options))
        cache.executemany('INSERT OR IGNORE INTO auto_part_targets VALUES(?,?,?)',_parts(db,targets))
        cache.execute('INSERT INTO auto_state VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET epoch=excluded.epoch,policy=excluded.policy,generation=excluded.generation',(token[1],policy,generation))
        _reclaim(cache)
        long_tasks.checkpoint()
        cache.commit()
        path=next(r[2] for r in cache.execute('PRAGMA database_list') if r[1]=='main')
        matches=PersistentMatches(path,generation)
        from corporium.auto_review_pages import Category
        def category(name):
            rows=Category(matches,name)
            return rows if len(rows)>auto_preview_store.PAGE else list(rows)
        result=dict(language_id=lid,text_id=options[0],matches=matches,
            ambiguous=category('ambiguous'),suggestions=category('suggestions'),
            already_linked=matches.already_linked(),
            ignore_symbols=options[1],ignore_position=options[2])
        warnings=category('multipart_warnings')
        if warnings:result['multipart_warnings']=warnings
        lazy=any(isinstance(result.get(name),Category) for name in ('ambiguous','suggestions','multipart_warnings'))
        if len(matches)<auto_preview_store.THRESHOLD and not lazy:
            # Keep the existing small-review contract and its cheap partial
            # continuation. Durable rows still serve the next restart/read.
            from corporium import lexicon
            result['matches']=list(matches)
            lexicon.sign_auto_plan(result)
            if not replacement_preview.store(db,'auto-match',lid,result,None,options):return None
            return result
        if not auto_preview_store.remember(db,lid,result,options):return None
        return result


def _reclaim(cache,*,budget_ms=6):
    """Retire obsolete review rows in short transactions, never source data."""
    state=cache.execute('SELECT generation FROM auto_state WHERE id=1').fetchone()
    if state is None:return False
    floor=max(0,state[0]-1)
    cache.execute('UPDATE auto_retention SET floor=max(floor,?) WHERE id=1',(floor,))
    start=time.monotonic()
    while True:
        rows=cache.execute('SELECT s.n,s.start,m.extra FROM auto_order_rows s JOIN match_rows m ON m.n=s.n WHERE s.finish<=? LIMIT 128',(floor,)).fetchall()
        if rows:
            cache.executemany('INSERT OR IGNORE INTO auto_garbage_templates VALUES(?)',((r['extra'],) for r in rows if r['extra'] is not None))
            cache.executemany('INSERT OR IGNORE INTO auto_garbage_generations VALUES(?)',((r['start'],) for r in rows))
            for table in ('coverage','auto_order_rows','match_rows'):
                cache.executemany('DELETE FROM '+table+' WHERE n=?',((r['n'],) for r in rows))
        else:
            owners=cache.execute('SELECT kind,id,start FROM auto_owners WHERE finish<=? LIMIT 128',(floor,)).fetchall()
            if owners:
                cache.executemany('DELETE FROM auto_owners WHERE kind=? AND id=? AND start=?',(tuple(r) for r in owners))
                # Expired sort rows are drained before headers. Any remaining
                # sort row therefore still has a retained header, including a
                # new header after library renumbering. No broad sort scan or
                # extra per-result owner index is needed for registry cleanup.
                cache.executemany('''DELETE FROM auto_dependency_owners WHERE kind=? AND id=?
                  AND NOT EXISTS(SELECT 1 FROM auto_owners h WHERE h.kind=auto_dependency_owners.kind AND h.id=auto_dependency_owners.id)
                  AND NOT EXISTS(SELECT 1 FROM auto_source_rows r WHERE r.owner=auto_dependency_owners.n)''',
                                  ((r['kind'],r['id']) for r in owners))
            else:
                template=cache.execute('SELECT owner FROM auto_garbage_templates LIMIT 1').fetchone()
                if template is None:
                    generation=cache.execute('SELECT generation FROM auto_garbage_generations LIMIT 1').fetchone()
                    if generation is None:break
                    generation=generation[0]
                    if cache.execute('SELECT 1 FROM auto_order_rows WHERE start=? LIMIT 1',(generation,)).fetchone():
                        cache.execute('DELETE FROM auto_garbage_generations WHERE generation=?',(generation,))
                    else:
                        removed=0
                        for table in ('auto_value_owners','auto_value_sources','auto_value_candidates'):
                            removed+=cache.execute('DELETE FROM '+table+' WHERE n IN (SELECT n FROM '+table+' WHERE generation=? LIMIT 128)',(generation,)).rowcount
                        if not removed:cache.execute('DELETE FROM auto_garbage_generations WHERE generation=?',(generation,))
                    if (time.monotonic()-start)*1000>=budget_ms:break
                    continue
                owner=template[0]
                if cache.execute('SELECT 1 FROM match_rows WHERE extra=? LIMIT 1',(owner,)).fetchone():
                    cache.execute('DELETE FROM auto_garbage_templates WHERE owner=?',(owner,))
                else:
                    nodes=cache.execute('SELECT node FROM extra_values WHERE owner=? LIMIT 128',(owner,)).fetchall()
                    if nodes:cache.executemany('DELETE FROM extra_values WHERE owner=? AND node=?',((owner,r[0]) for r in nodes))
                    else:cache.execute('DELETE FROM auto_garbage_templates WHERE owner=?',(owner,))
        if (time.monotonic()-start)*1000>=budget_ms:break
    pending=bool(cache.execute('SELECT 1 FROM auto_sort WHERE finish<=? LIMIT 1',(floor,)).fetchone() or
        cache.execute('SELECT 1 FROM auto_owners WHERE finish<=? LIMIT 1',(floor,)).fetchone() or
        cache.execute('SELECT 1 FROM auto_garbage_templates LIMIT 1').fetchone() or
        cache.execute('SELECT 1 FROM auto_garbage_generations LIMIT 1').fetchone())
    path=next(r[2] for r in cache.execute('PRAGMA database_list') if r[1]=='main')
    with PENDING_LOCK:
        if pending:PENDING.add(path)
        else:PENDING.discard(path)
    return pending


def maintain():
    with PENDING_LOCK:paths=list(PENDING)
    for path in paths[:1]:
        try:
            with closing(sqlite3.connect(Path(path).as_uri()+'?mode=rw',uri=True,timeout=0)) as cache:
                cache.row_factory=sqlite3.Row
                _reclaim(cache);cache.commit()
        except (sqlite3.Error,OSError):
            if not Path(path).exists():
                with PENDING_LOCK:PENDING.discard(path)
