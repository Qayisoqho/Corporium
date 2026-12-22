"""Transactional source changes and restartable, disposable SQLite projections.

Only the clock/change map lives in the project. Derived stores are local SQLite
sidecars: their commit cannot change a source transaction or an undo record.
Every store is bound to a project identity, file incarnation and trusted trigger
definition. A completed generation refers to the reader's exact source snapshot.
"""
from contextlib import closing,contextmanager
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sqlite3
from threading import RLock
import uuid

from corporium import record_sources

VERSION=3
TABLES=('derived_pending_changes','derived_changes','derived_change_state')
PREFIX='derived_change_watch_'
ACTIVE=Counter()
ACTIVE_LOCK=RLock()

FLUSH_SQL=('UPDATE derived_change_state SET epoch=epoch+1 WHERE id=1 AND EXISTS(SELECT 1 FROM derived_pending_changes);'
    'INSERT INTO derived_changes SELECT p.kind,p.id,c.epoch FROM derived_pending_changes p CROSS JOIN derived_change_state c '
    'WHERE c.id=1 ON CONFLICT(kind,id) DO UPDATE SET epoch=excluded.epoch;'
    'DELETE FROM derived_pending_changes;')


def flush(db):
    """Make a controlled write batch visible before any derived consumer reads."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='derived_pending_changes'").fetchone() and db.execute('SELECT 1 FROM derived_pending_changes LIMIT 1').fetchone():
        record_sources.schema_sql(db,FLUSH_SQL)


def drop(db):
    for name, in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name GLOB ?",(PREFIX+'*',)).fetchall():
        db.execute('DROP TRIGGER "'+name.replace('"','""')+'"')
    for name in TABLES:db.execute('DROP TABLE IF EXISTS '+name)


def definitions(db):
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    batched={'derived_pending_changes','read_view_association_batch'}<=tables
    active='EXISTS(SELECT 1 FROM read_view_association_batch WHERE id=1)' if batched else '0'
    specifications={
        'entries':("SELECT 'corpus' kind,{r}.id id",('id','text_id','position','revision')),
        'dictionary_examples':("SELECT 'independent' kind,{r}.id id",('id','language_id','revision')),
        'sentence_text_rows':('SELECT {r}.kind kind,{r}.owner_id id',None),
        'sentence_word_rows':('SELECT {r}.kind kind,{r}.owner_id id',None),
        'corpus_units':("SELECT 'corpus' kind,{r}.entry_id id",('id','entry_id','kind','parent_id','position','form','gloss','active')),
        'lexical_links':("SELECT 'corpus' kind,entry_id id FROM corpus_units WHERE id={r}.unit_id",None),
        'independent_links':("SELECT 'independent' kind,{r}.example_id id",None),
        'independent_word_overrides':("SELECT 'independent' kind,{r}.example_id id",None),
        'independent_frozen_values':("SELECT 'independent' kind,{r}.owner_id id",None),
        'gloss_bindings':('SELECT {r}.owner_kind kind,{r}.owner_id id',None),
        'gloss_meanings':("SELECT 'target' kind,{r}.target_id id",None),
        'lexemes':("SELECT 'target' kind,{r}.id id",None),
        'morphemes':("SELECT 'target' kind,{r}.id id",None),
        'dictionary_value_rows':("SELECT 'target' kind,{r}.target_id id",None),
        'morpheme_components':("SELECT 'target' kind,{r}.lexeme_id id",None),
        'annotation_cells':('SELECT {r}.owner_kind kind,{r}.record_id id',None),
        'annotation_layers':("SELECT 'layer' kind,{r}.id id",None),
        'grammar_tags':("SELECT 'tags' kind,{r}.language_id id",None),
        'languages':("SELECT 'language' kind,{r}.id id",None),
        'texts':("SELECT 'text' kind,{r}.id id",None),
    }
    for table in ('component_links','lexical_reviews','lexical_link_features'):
        column='link_id' if table=='lexical_link_features' else 'id'
        specifications[table]=(f"SELECT 'corpus' kind,u.entry_id id FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id WHERE l.id={{r}}.{column}",None)
    result={}
    for table,(query,fields) in specifications.items():
        if table not in tables:continue
        columns=[r[1] for r in db.execute('PRAGMA table_info('+table+')')]
        fields=tuple(c for c in (fields or columns) if c in columns)
        for event in ('INSERT','UPDATE','DELETE'):
            when=''
            if event=='UPDATE':
                changed=' OR '.join('OLD.'+c+' IS NOT NEW.'+c for c in fields)
                if table in record_sources.TABLES or table=='texts':changed+=' OR OLD.rowid IS NOT NEW.rowid'
                if table in record_sources.TABLES:
                    changed+=' OR '+record_sources.change_sql(db,table)
                when=' WHEN '+changed
            body='UPDATE derived_change_state SET epoch=epoch+1 WHERE id=1;'
            pending_body=''
            for ref in (('OLD','NEW') if event=='UPDATE' else ('OLD',) if event=='DELETE' else ('NEW',)):
                select=query.format(r=ref)
                if table=='languages' and event=='UPDATE':
                    select=("SELECT CASE WHEN OLD.id IS NEW.id AND "
                        "json_remove(OLD.metadata,'$.glossary','$.grammar_ignored_candidates') IS "
                        "json_remove(NEW.metadata,'$.glossary','$.grammar_ignored_candidates') "
                        "THEN 'policy' ELSE 'language' END kind,"+ref+".id id")
                if table in ('entries','dictionary_examples') and event=='UPDATE':
                    kind='corpus' if table=='entries' else 'independent'
                    fields=('id','text_id','position') if table=='entries' else ('id','language_id')
                    semantic=' OR '.join('OLD.'+field+' IS NOT NEW.'+field for field in fields)
                    semantic+=' OR OLD.rowid IS NOT NEW.rowid'
                    semantic+=' OR '+record_sources.change_sql(db,table,record_sources.STATISTICS)
                    select="SELECT CASE WHEN "+semantic+" THEN '"+kind+"' ELSE '"+kind+"-meta' END kind,"+ref+'.id id'
                if table=='sentence_text_rows' and event=='UPDATE':
                    semantic=' OR '.join('OLD.'+field+' IS NOT NEW.'+field for field in ('kind','owner_id','language_id','grammaticality','extra'))
                    select="SELECT CASE WHEN "+semantic+" THEN "+ref+".kind ELSE "+ref+".kind||'-meta' END kind,"+ref+'.owner_id id'
                if table in ('lexemes','morphemes') and event=='UPDATE':
                    fields=('id','language_id')
                    semantic=' OR '.join('OLD.'+field+' IS NOT NEW.'+field for field in fields)
                    semantic+=' OR '+record_sources.change_sql(db,table,record_sources.STRUCTURE if table=='lexemes' else record_sources.STATISTICS)
                    select="SELECT CASE WHEN "+semantic+" THEN 'target' ELSE 'target-meta' END kind,"+ref+'.id id'
                if table=='dictionary_value_rows':
                    source="CASE "+ref+".target_kind WHEN 'lexeme' THEN 'lexemes' ELSE 'morphemes' END"
                    flag="CASE "+ref+".target_kind WHEN 'lexeme' THEN "+str(record_sources.STRUCTURE)+' ELSE '+str(record_sources.STATISTICS)+' END'
                    select=("SELECT CASE WHEN EXISTS(SELECT 1 FROM record_source_writes w WHERE w.source=("+source+") AND w.owner_id="+ref+".target_id) "
                        "AND NOT EXISTS(SELECT 1 FROM record_source_writes w WHERE w.source=("+source+") AND w.owner_id="+ref+".target_id AND w.flags & ("+flag+")<>0) "
                        "THEN 'target-meta' ELSE 'target' END kind,"+ref+'.target_id id')
                if batched:
                    pending_body+='''INSERT INTO derived_pending_changes SELECT s.kind,s.id FROM ('''+select+''') s
                      WHERE s.id IS NOT NULL AND NOT EXISTS(
                        SELECT 1 FROM derived_pending_changes p WHERE p.kind=s.kind AND p.id=s.id);'''
                body+='''INSERT INTO derived_changes SELECT s.kind,s.id,c.epoch FROM ('''+select+''') s
                    CROSS JOIN derived_change_state c WHERE c.id=1 AND s.id IS NOT NULL
                    AND NOT EXISTS(SELECT 1 FROM derived_changes d WHERE d.kind=s.kind AND d.id=s.id);'''
                body+='''UPDATE derived_changes SET epoch=(SELECT epoch FROM derived_change_state WHERE id=1)
                    WHERE (kind,id) IN ('''+select+''')
                    AND epoch<>(SELECT epoch FROM derived_change_state WHERE id=1);'''
            name=PREFIX+table+'_'+event.lower()
            if batched:
                condition='('+when.removeprefix(' WHEN ')+') AND ' if when else ''
                result[name]=f'CREATE TRIGGER {name} AFTER {event} ON {table} WHEN {condition}NOT {active} BEGIN {body} END'
                name+='_batch'
                result[name]=f'CREATE TRIGGER {name} AFTER {event} ON {table} WHEN {condition}{active} BEGIN {pending_body} END'
            else:result[name]=f'CREATE TRIGGER {name} AFTER {event} ON {table}{when} BEGIN {body} END'
    if batched:
        name=PREFIX+'association_flush'
        result[name]='CREATE TRIGGER '+name+' AFTER DELETE ON read_view_association_batch BEGIN '+FLUSH_SQL+' END'
    return result


def signature(rows):
    return sha256('\n'.join(name+'\n'+sql for name,sql in sorted(tuple(row) for row in rows)).encode()).hexdigest()


def initialize(db):
    if not record_sources.native(db):return
    record_sources.schema_sql(db,'''CREATE TABLE IF NOT EXISTS derived_change_state(
      id INTEGER PRIMARY KEY CHECK(id=1),version INTEGER,identity TEXT,epoch INTEGER,signature TEXT);
      CREATE TABLE IF NOT EXISTS derived_changes(kind TEXT,id TEXT,epoch INTEGER NOT NULL,
        PRIMARY KEY(kind,id)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS derived_pending_changes(kind TEXT,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS derived_changes_epoch ON derived_changes(epoch,kind,id);''')
    if 'floor' not in {r[1] for r in db.execute('PRAGMA table_info(derived_change_state)')}:
        db.execute('ALTER TABLE derived_change_state ADD COLUMN floor INTEGER NOT NULL DEFAULT 0')
    state=db.execute('SELECT version FROM derived_change_state WHERE id=1').fetchone()
    if state is None:
        db.execute('INSERT INTO derived_change_state(id,version,identity,epoch,signature) VALUES(1,?,?,0,\'\')',(VERSION,uuid.uuid4().hex))
    expected=definitions(db);changed=state is None or state[0]!=VERSION
    previous=dict(db.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' AND name GLOB ?",(PREFIX+'*',)))
    for name,sql in previous.items():
        if expected.get(name)!=sql:db.execute('DROP TRIGGER "'+name+'"');changed=True
    for name,sql in expected.items():
        if previous.get(name)!=sql:db.execute(sql);changed=True
    if changed:
        db.execute('UPDATE derived_change_state SET version=?,epoch=epoch+1,signature=? WHERE id=1',
                   (VERSION,signature(expected.items())))
        db.execute("INSERT INTO derived_changes VALUES('all','',(SELECT epoch FROM derived_change_state WHERE id=1)) ON CONFLICT(kind,id) DO UPDATE SET epoch=excluded.epoch")


def stamp(db):
    if not record_sources.native(db):return None
    try:
        flush(db)
        state=db.execute('SELECT version,identity,epoch,signature FROM derived_change_state WHERE id=1').fetchone()
        if state is None or state[0]!=VERSION:return None
        actual=signature(db.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' AND name GLOB ?",(PREFIX+'*',)))
        if actual!=state[3]:return None
        path=next((r[2] for r in db.execute('PRAGMA database_list') if r[1]=='main'),'')
        if not path:return None
        info=Path(path).stat()
        return state[1],state[2],state[3],info.st_dev,info.st_ino
    except (sqlite3.Error,OSError):return None


def changes(db,after):
    flush(db)
    state=db.execute('SELECT epoch,floor FROM derived_change_state WHERE id=1').fetchone()
    if state is not None and after<state[1]:return [('all','',state[0])]
    return [(r[0],r[1],r[2]) for r in db.execute('SELECT kind,id,epoch FROM derived_changes WHERE epoch>? ORDER BY epoch,kind,id',(after,))]


def compact(db,*,limit=250000):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='derived_change_state'").fetchone():return
    count=db.execute('SELECT count(*) FROM derived_changes').fetchone()[0]
    if count<=limit:return
    floor=db.execute('SELECT epoch FROM derived_changes ORDER BY epoch DESC LIMIT 1 OFFSET ?',(max(1,limit//2),)).fetchone()[0]
    db.execute('UPDATE derived_change_state SET floor=max(floor,?) WHERE id=1',(floor,))
    db.execute('DELETE FROM derived_changes WHERE epoch<?',(floor,))


def trim(folder,*,limit=8):
    try:files=list(folder.glob('*.sqlite3'))
    except OSError:return
    if len(files)<=limit:return
    with ACTIVE_LOCK:protected=set(ACTIVE)
    try:
        from corporium import auto_preview_store
        with auto_preview_store.LOCK:
            protected.update(str(item[2]['matches'].path) for item in auto_preview_store.CACHE.values()
                if isinstance(item[2].get('matches'),auto_preview_store.Matches))
    except (ImportError,AttributeError):pass
    try:ordered=sorted(files,key=lambda p:p.stat().st_mtime_ns)
    except OSError:return
    for path in ordered:
        if len(files)<=limit:break
        if str(path) in protected:continue
        try:
            with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=0)) as cache:
                owner=cache.execute('SELECT format,identity,namespace,source FROM cache_owner WHERE id=1').fetchone()
            if owner is None or owner[0]!='corporium-derived-v1':continue
            expected=sha256((owner[3]+'\0'+owner[1]+'\0'+owner[2]).encode()).hexdigest()+'.sqlite3'
            if path.name!=expected or path.resolve().parent!=folder.resolve():continue
            path.unlink()
            for suffix in ('-wal','-shm'):Path(str(path)+suffix).unlink(missing_ok=True)
            files.remove(path)
        except (sqlite3.Error,OSError):continue


@contextmanager
def store(db,namespace):
    """The returned store is never a project/undo authority or a portable file."""
    token=stamp(db)
    if token is None:
        yield None,None
        return
    path=Path(next(r[2] for r in db.execute('PRAGMA database_list') if r[1]=='main')).resolve()
    # A sidecar must never outlive an uncommitted/rolled-back source image.
    # Derived index writes in this reader are harmless, but authority changes
    # advance the transactional clock and differ from this committed observer.
    try:
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=0)) as observer:
            committed=observer.execute('SELECT identity,epoch,signature FROM derived_change_state WHERE id=1').fetchone()
        if committed is None or tuple(committed)!=(token[0],token[1],token[2]):
            yield None,None
            return
    except sqlite3.Error:
        yield None,None
        return
    folder=path.parent/'.corporium-cache';folder.mkdir(exist_ok=True)
    filename=sha256((str(path)+'\0'+token[0]+'\0'+namespace).encode()).hexdigest()+'.sqlite3'
    cache=sqlite3.connect((folder/filename).as_uri()+'?mode=rwc',uri=True,timeout=30)
    with ACTIVE_LOCK:ACTIVE[str(folder/filename)]+=1
    cache.row_factory=sqlite3.Row
    try:
        cache.execute('PRAGMA journal_mode=WAL')
        cache.execute('PRAGMA synchronous=NORMAL')
        cache.execute('PRAGMA foreign_keys=ON')
        cache.execute('PRAGMA cache_size=-32768')
        cache.execute('CREATE TABLE IF NOT EXISTS source_identity(id INTEGER PRIMARY KEY,identity TEXT,signature TEXT,device TEXT,inode TEXT)')
        identity=(token[0],token[2],str(token[3]),str(token[4]))
        previous=cache.execute('SELECT identity,signature,device,inode FROM source_identity WHERE id=1').fetchone()
        if previous is not None and tuple(previous)!=identity:
            for kind,name in cache.execute("SELECT type,name FROM sqlite_master WHERE type IN ('view','trigger')").fetchall():
                cache.execute('DROP '+kind.upper()+' "'+name.replace('"','""')+'"')
            for name, in cache.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
                cache.execute('DROP TABLE "'+name.replace('"','""')+'"')
            cache.execute('CREATE TABLE source_identity(id INTEGER PRIMARY KEY,identity TEXT,signature TEXT,device TEXT,inode TEXT)')
        cache.execute('INSERT OR REPLACE INTO source_identity VALUES(1,?,?,?,?)',identity)
        cache.execute('CREATE TABLE IF NOT EXISTS cache_owner(id INTEGER PRIMARY KEY,format TEXT,identity TEXT,namespace TEXT,source TEXT)')
        cache.execute('INSERT OR REPLACE INTO cache_owner VALUES(1,?,?,?,?)',('corporium-derived-v1',token[0],namespace,str(path)))
        yield cache,token
        cache.commit()
    except BaseException:
        cache.rollback()
        raise
    finally:
        cache.close()
        with ACTIVE_LOCK:
            ACTIVE[str(folder/filename)]-=1
            if not ACTIVE[str(folder/filename)]:del ACTIVE[str(folder/filename)]
        trim(folder)
