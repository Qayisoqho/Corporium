"""Durable owner facts, pattern verdicts and complete incremental audit pages."""
from collections import Counter,OrderedDict,defaultdict
from hashlib import sha256
import json
import sqlite3

from corporium import derived_state
from corporium import grammar_reference
from corporium import long_tasks
from corporium import native_projection
from corporium import record_sources

# V11 could persist false pending findings after omitting reduplication IDs.
# V13 distinguishes pending gloss positions from incompatible boundaries.
VERSION=13
DETAIL=('issue','message','word','word_number','form','gloss','token','canonical','body')
BASE=('kind','id','language_id','owner_language','title','title_default','text_id','position','lexeme_id')
LABEL_MASK=sum(1<<DETAIL.index(name) for name in ('issue','message','word','word_number','form','gloss','token'))
OWNER_PATTERNS='''SELECT o.language_id language,c.pattern,count(*) n FROM temp.audit_updated u
  CROSS JOIN audit_owners o ON o.kind=u.kind AND o.id=u.id
  CROSS JOIN audit_word_rows w ON w.owner_key=o.owner_key
  CROSS JOIN audit_contents c ON c.id=w.content GROUP BY o.language_id,c.pattern'''
USAGE_OWNERS='''SELECT o.owner_key FROM audit_verdicts v
  CROSS JOIN audit_contents c ON c.pattern=v.pattern
  CROSS JOIN audit_word_rows w ON w.content=c.id
  CROSS JOIN audit_owners o ON o.owner_key=w.owner_key AND o.language_id=v.language
  WHERE v.mode=? AND v.tag=? AND v.issue='usage' GROUP BY o.owner_key'''


def initialize(cache,*,indexes=True):
    record_sources.schema_sql(cache,'''
      CREATE TABLE IF NOT EXISTS audit_state(id INTEGER PRIMARY KEY,epoch INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS audit_owners(kind TEXT,id TEXT,language_id TEXT,owner_language TEXT,title TEXT,
        title_default INTEGER,text_id TEXT,position INTEGER,lexeme_id TEXT,kind_order INTEGER,text_order INTEGER,
        source_order INTEGER,owner_key INTEGER PRIMARY KEY,word_prefix INTEGER NOT NULL DEFAULT 0,UNIQUE(kind,id));
      CREATE TABLE IF NOT EXISTS audit_patterns(id INTEGER PRIMARY KEY,digest TEXT UNIQUE);
      CREATE TABLE IF NOT EXISTS audit_garbage_patterns(pattern INTEGER PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS audit_labels(pattern INTEGER,ordinal INTEGER,label TEXT,PRIMARY KEY(pattern,ordinal)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS audit_contents(id INTEGER PRIMARY KEY,form TEXT,gloss TEXT,pattern INTEGER,
        lexical INTEGER NOT NULL DEFAULT 0,review INTEGER NOT NULL DEFAULT 0,boundary INTEGER NOT NULL DEFAULT 0,
        UNIQUE(form,gloss,pattern,lexical,review,boundary));
      CREATE TABLE IF NOT EXISTS audit_garbage_contents(content INTEGER PRIMARY KEY);
      CREATE VIEW IF NOT EXISTS audit_words AS SELECT o.kind,o.id owner,w.event,w.word,w.number,c.form,c.gloss,c.pattern
        FROM audit_word_rows w JOIN audit_owners o ON o.owner_key=w.owner_key JOIN audit_contents c ON c.id=w.content;
      CREATE TABLE IF NOT EXISTS audit_pattern_totals(language TEXT,pattern INTEGER,n INTEGER,
        PRIMARY KEY(language,pattern)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS audit_modes(mode INTEGER PRIMARY KEY,signature TEXT);
      CREATE TABLE IF NOT EXISTS audit_mode_dirty(mode INTEGER,kind TEXT,owner TEXT,PRIMARY KEY(mode,kind,owner)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS audit_policy_patterns(mode INTEGER,language TEXT,pattern INTEGER,
        PRIMARY KEY(mode,language,pattern)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS audit_verdicts(mode INTEGER,language TEXT,pattern INTEGER,ordinal INTEGER,
        issue TEXT,message TEXT,token TEXT,canonical TEXT,tag TEXT,PRIMARY KEY(mode,language,pattern,ordinal)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS audit_findings(mode INTEGER,kind TEXT,owner TEXT,event INTEGER,ordinal INTEGER,
        phase INTEGER,sequence INTEGER,present INTEGER,bools INTEGER,issue TEXT,message TEXT,word INTEGER,word_number INTEGER,
        form TEXT,gloss TEXT,token TEXT,canonical TEXT,body INTEGER,
        PRIMARY KEY(mode,kind,owner,event,ordinal)) WITHOUT ROWID;
    ''')
    from corporium import grammar_direct
    grammar_direct.initialize(cache,indexes=False)
    if indexes:ensure_indexes(cache)


def ensure_indexes(cache):
    from corporium import grammar_direct
    grammar_direct.ensure_indexes(cache)
    record_sources.schema_sql(cache,'''
      CREATE INDEX IF NOT EXISTS audit_content_pattern ON audit_contents(pattern,id);
      CREATE INDEX IF NOT EXISTS audit_verdict_tag ON audit_verdicts(mode,tag,language,pattern);
      CREATE INDEX IF NOT EXISTS audit_finding_type ON audit_findings(mode,issue,phase,sequence,kind,owner,event,ordinal);
      CREATE INDEX IF NOT EXISTS audit_finding_candidate ON audit_findings(mode,token,kind,owner,event,ordinal) WHERE token IS NOT NULL;
    ''')


def affected(db,cache,events):
    owners={(kind.removesuffix('-meta'),owner) for kind,owner,_ in events if kind in ('corpus','independent','corpus-meta','independent-meta')}
    targets={owner for kind,owner,_ in events if kind in ('target','target-meta')}
    for target in list(targets):targets.update(r[0] for r in db.execute('SELECT lexeme_id FROM morpheme_components WHERE morpheme_id=?',(target,)))
    for target in targets:
        owners.update(('corpus',r[0]) for r in db.execute('SELECT DISTINCT u.entry_id FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id WHERE l.lexeme_id=?',(target,)))
        owners.update(('independent',r[0]) for r in db.execute('SELECT DISTINCT example_id FROM independent_links WHERE lexeme_id=?',(target,)))
    for kind,owner,_ in events:
        if kind=='all':return None
        if kind=='text':
            owners.update(('corpus',r[0]) for r in db.execute('SELECT id FROM entries WHERE text_id=?',(owner,)))
            owners.update((r[0],r[1]) for r in cache.execute('SELECT kind,id FROM audit_owners WHERE text_id=?',(owner,)))
        elif kind=='language':
            owners.update((r[0],r[1]) for r in cache.execute('SELECT kind,id FROM audit_owners WHERE language_id=? OR owner_language=?',(owner,owner)))
            owners.update(('corpus',r[0]) for r in db.execute('SELECT e.id FROM texts t JOIN entries e ON e.text_id=t.id WHERE t.language_id=?',(owner,)))
            owners.update(('independent',r[0]) for r in db.execute('SELECT id FROM dictionary_examples WHERE language_id=?',(owner,)))
        elif kind=='layer':
            owners.update((r[0],r[1]) for r in db.execute('SELECT DISTINCT owner_kind,record_id FROM annotation_cells WHERE layer_id=?',(owner,)))
            # Deleted layer rows may no longer have children. Their owners are
            # also retained by the previous complete structural findings.
            owners.update((r[0],r[1]) for r in cache.execute("SELECT DISTINCT kind,owner FROM audit_findings WHERE mode=-1 AND issue='annotation'"))
    return owners


def _updated(cache,owners):
    cache.execute('CREATE TEMP TABLE IF NOT EXISTS audit_updated(kind TEXT,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID')
    cache.execute('DELETE FROM temp.audit_updated')
    cache.executemany('INSERT OR IGNORE INTO temp.audit_updated VALUES(?,?)',owners)


def _write_facts(db,cache,facts,owners=None):
    full=owners is None
    if full:
        cache.execute('INSERT OR IGNORE INTO audit_garbage_patterns SELECT id FROM audit_patterns')
        for name in ('audit_word_rows','audit_owners','audit_contents','audit_garbage_contents','audit_pattern_totals','audit_findings','audit_mode_dirty'):
            cache.execute('DELETE FROM '+name)
    else:_updated(cache,owners)
    if not full:
        prior=list(cache.execute(OWNER_PATTERNS))
        cache.executemany('INSERT OR IGNORE INTO audit_garbage_patterns VALUES(?)',((r['pattern'],) for r in prior))
        cache.executemany('UPDATE audit_pattern_totals SET n=n-? WHERE language=? AND pattern=?',((r['n'],r['language'],r['pattern']) for r in prior))
        cache.execute('DELETE FROM audit_pattern_totals WHERE n=0')
        from corporium import grammar_direct
        grammar_direct.forget(cache)
        for name,column in (('audit_owners','id'),('audit_findings','owner')):
            cache.execute('DELETE FROM '+name+' WHERE (kind,'+column+') IN (SELECT kind,id FROM temp.audit_updated)')
    modes=[r[0] for r in cache.execute('SELECT mode FROM audit_modes')]
    bases=facts['bases'];orders=facts['orders']
    if full and facts.get('_native_bulk') is not None:
        from corporium import grammar_direct
        grammar_direct.publish_headers(facts['_native_bulk'],cache)
    def owner_rows():
        for base in bases:
            order=orders[base['kind'],base['id']]
            yield (*[base.get(key) for key in BASE],order[0],order[1],order[3])
    cache.executemany('INSERT INTO audit_owners('+','.join((*BASE,'kind_order','text_order','source_order'))+') VALUES('+','.join('?' for _ in range(12))+')',
        owner_rows())
    for mode in modes:
        cache.execute('INSERT OR IGNORE INTO audit_mode_dirty SELECT ?,kind,'+('id FROM audit_owners' if full else 'id FROM temp.audit_updated'),(mode,))
    patterns=OrderedDict();words=[];findings=[];sequences=Counter()
    cache.execute('CREATE TEMP TABLE IF NOT EXISTS audit_stage_words(owner_key INTEGER,event INTEGER,word INTEGER,number INTEGER,form TEXT,gloss TEXT,pattern INTEGER)')
    cache.execute('DELETE FROM temp.audit_stage_words')
    if full:
        cache.execute('CREATE TEMP TABLE IF NOT EXISTS audit_stage_findings AS SELECT * FROM audit_findings WHERE 0')
        cache.execute('DELETE FROM temp.audit_stage_findings')
    if full and facts.get('_native_bulk') is not None:
        # Native owners are mapped directly by the narrow source feed. Only
        # complete fallback word events need a Python owner-key directory.
        _updated(cache,{(bases[event[1]]['kind'],bases[event[1]]['id']) for event in facts['events'] if event[0]==0})
    owner_keys={(r['kind'],r['id']):r['owner_key'] for r in cache.execute('SELECT kind,id,owner_key FROM audit_owners' if full and facts.get('_native_bulk') is None else 'SELECT o.kind,o.id,o.owner_key FROM temp.audit_updated u JOIN audit_owners o ON o.kind=u.kind AND o.id=u.id')}
    def pattern(labels):
        identity=tuple(labels)
        saved=patterns.get(identity)
        if saved is not None:patterns.move_to_end(identity);return saved
        digest=sha256(repr(identity).encode()).hexdigest()
        row=cache.execute('SELECT id FROM audit_patterns WHERE digest=?',(digest,)).fetchone()
        if row is None:
            value=cache.execute('INSERT INTO audit_patterns(digest) VALUES(?)',(digest,)).lastrowid
            cache.executemany('INSERT INTO audit_labels VALUES(?,?,?)',((value,i,label) for i,label in enumerate(labels)))
        else:
            value=row[0]
            if tuple(r[0] for r in cache.execute('SELECT label FROM audit_labels WHERE pattern=? ORDER BY ordinal',(value,)))!=identity:
                raise ValueError('标注模式身份校验失败')
        patterns[identity]=value
        while len(patterns)>4096:patterns.popitem(last=False)
        return value
    def flush():
        if words:
            cache.executemany('INSERT INTO temp.audit_stage_words VALUES(?,?,?,?,?,?,?)',words)
            words.clear()
        if findings:
            cache.executemany('INSERT INTO '+('temp.audit_stage_findings' if full else 'audit_findings')+' VALUES('+','.join('?' for _ in range(18))+')',findings)
            findings.clear()
    for event in long_tasks.steps(facts['events']):
        if event[0]==0:
            _,bi,position,number,form,gloss,labels=event;base=bases[bi];kind,owner=base['kind'],base['id']
            n=sequences[kind,owner];sequences[kind,owner]+=1
            pid=pattern(labels)
            words.append((owner_keys[kind,owner],n,position,number,form,gloss,pid))
        else:
            detail=event[1];kind,owner=detail['kind'],detail['id'];n=sequences[kind,owner];sequences[kind,owner]+=1
            present=sum(1<<i for i,key in enumerate(DETAIL) if key in detail)
            bools=sum(1<<i for i,key in enumerate(DETAIL) if isinstance(detail.get(key),bool))
            findings.append((-1,kind,owner,n,0,event[2] if len(event)>2 else 0,event[3] if len(event)>3 else 0,present,bools,*(detail.get(key) for key in DETAIL)))
        if len(words)+len(findings)>=400:flush()
    flush()
    if full and facts.get('_native_bulk') is not None:
        grammar_direct.publish_prefix(facts['_native_bulk'],cache)
    cache.execute('INSERT OR IGNORE INTO audit_contents(form,gloss,pattern) SELECT DISTINCT form,gloss,pattern FROM temp.audit_stage_words')
    cache.execute('''INSERT INTO audit_word_rows SELECT w.owner_key,w.event,w.word,w.number,c.id
      FROM temp.audit_stage_words w JOIN audit_contents c ON (c.form,c.gloss,c.pattern)=(w.form,w.gloss,w.pattern)
        AND c.lexical=0 AND c.review=0 AND c.boundary=0
      ORDER BY w.owner_key,w.event''')
    cache.execute('DELETE FROM temp.audit_stage_words')
    if full and facts.get('_native_bulk') is not None:
        facts['_native_bulk'].write(cache)
    elif full:cache.execute('INSERT INTO audit_findings SELECT * FROM temp.audit_stage_findings')
    if full:cache.execute('DELETE FROM temp.audit_stage_findings')
    if full:
        languages=cache.execute('SELECT DISTINCT language_id FROM audit_owners LIMIT 2').fetchall()
        if len(languages)==1:
            # A full build has just recreated every position through its owner
            # relation. With one effective language, count the narrow content
            # index before resolving patterns, rather than resolving both owner
            # and pattern for every occurrence. This index is required below
            # for policy/usage anyway; build it once and reuse the ordered feed.
            from corporium import grammar_direct
            grammar_direct.ensure_indexes(cache)
            cache.execute('''INSERT INTO audit_pattern_totals SELECT ?,c.pattern,sum(w.n) FROM
              (SELECT content,count(*) n FROM audit_word_rows GROUP BY content) w
              CROSS JOIN audit_contents c ON c.id=w.content GROUP BY c.pattern''',tuple(languages[0]))
        else:
            cache.execute('''INSERT INTO audit_pattern_totals SELECT o.language_id,c.pattern,count(*)
              FROM audit_word_rows w CROSS JOIN audit_owners o ON o.owner_key=w.owner_key
              CROSS JOIN audit_contents c ON c.id=w.content GROUP BY o.language_id,c.pattern''')
    else:
        cache.execute('INSERT INTO audit_pattern_totals '+OWNER_PATTERNS+' ON CONFLICT(language,pattern) DO UPDATE SET n=n+excluded.n')
    # Current native links are the complete target-to-owner relation, including
    # missing targets. Link deletion/move/replacement queues OLD and NEW owners
    # transactionally; queue gaps force a full rebuild. Do not duplicate it.



def _policy(db,cache,q,mode):
    from corporium import grammar
    lid=q.get('language','all');tags=grammar.listing(db,lid);lookup=grammar.index(tags)
    ignored={(r['id'],s) for r in db.execute('SELECT id,metadata FROM languages') for s in grammar.ignored_values(json.loads(r['metadata'])) if lid=='all' or r['id']==lid}
    identity=[grammar_reference.VERSION,[(t['id'],t['language_id'],t['symbol'],t['aliases']) for t in tags],sorted(ignored)]
    digest=sha256(repr(native_projection.freeze(identity)).encode()).hexdigest()
    prior=cache.execute('SELECT signature FROM audit_modes WHERE mode=?',(mode,)).fetchone()
    changed=prior is None or prior[0]!=digest
    if changed:
        cache.execute('DELETE FROM audit_verdicts WHERE mode=?',(mode,))
        cache.execute('DELETE FROM audit_policy_patterns WHERE mode=?',(mode,))
    missing=cache.execute('''SELECT t.language,t.pattern FROM audit_pattern_totals t WHERE NOT EXISTS(
      SELECT 1 FROM audit_policy_patterns p WHERE p.mode=? AND p.language=t.language AND p.pattern=t.pattern)''',(mode,)).fetchall()
    pending=[]
    for r in long_tasks.steps(missing):
        language,pattern=r;ordinal=0
        labels=[v[0] for v in cache.execute('SELECT label FROM audit_labels WHERE pattern=? ORDER BY ordinal',(pattern,))]
        for label in labels:
            seen=set()
            for token in grammar.tokens(label,language,lookup,bool(mode),candidates=True):
                if (language,token.casefold()) not in lookup and (language,token) in ignored:continue
                tag=lookup.get((language,token.casefold()));identity=tag['id'] if tag else token.casefold()
                if identity in seen:continue
                seen.add(identity)
                if tag:
                    pending.append((mode,language,pattern,ordinal,'usage','标签用例',token,tag['symbol'],tag['id']));ordinal+=1
                    if token!=tag['symbol']:
                        pending.append((mode,language,pattern,ordinal,'alias','使用别名或大小写变体；不一定是错误',token,tag['symbol'],tag['id']));ordinal+=1
                else:
                    pending.append((mode,language,pattern,ordinal,'unknown','未登记的标签候选，请人工确认',token,None,None));ordinal+=1
        cache.execute('INSERT INTO audit_policy_patterns VALUES(?,?,?)',(mode,language,pattern))
        if len(pending)>=400:
            cache.executemany('INSERT INTO audit_verdicts VALUES(?,?,?,?,?,?,?,?,?)',pending);pending.clear()
    if pending:cache.executemany('INSERT INTO audit_verdicts VALUES(?,?,?,?,?,?,?,?,?)',pending)
    cache.execute('INSERT INTO audit_modes VALUES(?,?) ON CONFLICT(mode) DO UPDATE SET signature=excluded.signature',(mode,digest))
    if changed:cache.execute('DELETE FROM audit_findings WHERE mode=?',(mode,))
    else:cache.execute('DELETE FROM audit_findings WHERE mode=? AND (kind,owner) IN (SELECT kind,owner FROM audit_mode_dirty WHERE mode=?)',(mode,mode))
    drive='audit_words w' if changed else 'audit_mode_dirty d CROSS JOIN audit_words w ON w.kind=d.kind AND w.owner=d.owner'
    condition='' if changed else ' AND d.mode=?'
    args=[mode,mode]+([] if changed else [mode])
    from corporium import grammar_direct
    grammar_direct.number_policy(cache,mode,changed)
    cache.execute('''INSERT INTO audit_findings SELECT ?,w.kind,w.owner,w.event,v.ordinal,0,0,
      '''+str(LABEL_MASK)+'''+CASE WHEN v.canonical IS NOT NULL THEN '''+str(1<<DETAIL.index('canonical'))+''' ELSE 0 END,0,
      v.issue,v.message,w.word,w.number,w.form,w.gloss,v.token,v.canonical,NULL
      FROM '''+drive+''' JOIN audit_owners o ON o.kind=w.kind AND o.id=w.owner
      JOIN audit_verdicts v ON v.mode=? AND v.language=o.language_id AND v.pattern=w.pattern
      WHERE v.issue<>'usage' '''+condition,args)
    cache.execute('DELETE FROM audit_mode_dirty WHERE mode=?',(mode,))
    return tags,ignored


def _summary(cache,mode,tags,ignored):
    uses=dict(cache.execute('''SELECT v.tag,sum(t.n) FROM audit_pattern_totals t JOIN audit_verdicts v
      ON v.mode=? AND v.language=t.language AND v.pattern=t.pattern WHERE v.issue='usage' GROUP BY v.tag''',(mode,)))
    unknown=[dict(language_id=r['language'],symbol=r['token'],uses=r['n'],reference=grammar_reference.find(r['token'])) for r in cache.execute('''
      SELECT v.language,v.token,sum(t.n) n FROM audit_pattern_totals t JOIN audit_verdicts v
      ON v.mode=? AND v.language=t.language AND v.pattern=t.pattern WHERE v.issue='unknown'
      GROUP BY v.language,v.token ORDER BY n DESC,v.language,v.token''',(mode,))]
    return dict(tags=[dict(t,uses=uses.get(t['id'],0)) for t in tags],unknown=unknown,
        ignored=[dict(language_id=language,symbol=symbol) for language,symbol in sorted(ignored)],
        counts=dict(cache.execute('SELECT issue,count(*) FROM audit_findings WHERE mode IN (-1,?) GROUP BY issue',(mode,))),
        sentences=cache.execute('SELECT count(*) FROM audit_owners').fetchone()[0])


def _page(db,cache,q,mode,summary):
    usage=q.get('tag','')
    fields=','.join(DETAIL)
    select='SELECT * FROM audit_findings WHERE mode IN (-1,?)';args=[mode]
    if usage:
        from corporium import grammar_direct
        grammar_direct.number_usage(cache,mode,usage)
        select+=''' UNION ALL SELECT ?,o.kind,o.id,w.event,v.ordinal,0,0,?,?,'usage',v.message,
          w.word,w.number,c.form,c.gloss,v.token,v.canonical,1 FROM audit_verdicts v
          CROSS JOIN audit_contents c ON c.pattern=v.pattern
          CROSS JOIN audit_word_rows w ON w.content=c.id
          CROSS JOIN audit_owners o ON o.owner_key=w.owner_key AND o.language_id=v.language
          WHERE v.mode=? AND v.tag=? AND v.issue='usage' '''
        args.extend((mode,LABEL_MASK+(1<<DETAIL.index('canonical'))+(1<<DETAIL.index('body')),1<<DETAIL.index('body'),mode,usage))
        count=cache.execute('SELECT count(*) FROM ('+USAGE_OWNERS+')',(mode,usage)).fetchone()[0]
        if count:summary['counts']['usage']=count
    query='''SELECT f.*,o.language_id,o.owner_language,o.title,o.title_default,o.text_id,o.position,o.lexeme_id,
      o.kind_order,o.text_order,o.source_order FROM ('''+select+''') f JOIN audit_owners o ON o.kind=f.kind AND o.id=f.owner WHERE 1'''
    if q.get('issue','all')!='all':query+=' AND f.issue=?';args.append(q['issue'])
    if q.get('candidate'):
        query+=' AND f.token=?';args.append(q['candidate'])
        if 'candidate_language' in q:query+=' AND o.language_id=?';args.append(q['candidate_language'])
    if q.get('q'):
        cache.create_function('audit_fold',1,str.casefold,deterministic=True)
        query+=" AND instr(audit_fold(COALESCE(f.message,'')||' '||COALESCE(f.token,'')||' '||COALESCE(f.canonical,'')||' '||COALESCE(o.title,'')||' '||COALESCE(f.form,'')||' '||COALESCE(f.gloss,'')),?)>0"
        args.append(q['q'].casefold())
    if q.get('issue')=='usage':
        query='SELECT * FROM (SELECT *,row_number() OVER(PARTITION BY kind,owner ORDER BY event DESC,ordinal DESC) keep FROM ('+query+')) WHERE keep=1'
    total=cache.execute('SELECT count(*) FROM ('+query+')',args).fetchone()[0]
    pages=max(1,(total+19)//20);page=max(1,min(int(q.get('page',1)),pages))
    ordering='phase,CASE WHEN phase=0 THEN kind_order ELSE 0 END,CASE WHEN phase=0 THEN text_order ELSE sequence END,CASE WHEN phase=0 THEN COALESCE(position,source_order) ELSE 0 END,CASE WHEN phase=0 THEN source_order ELSE 0 END,owner,event,ordinal'
    rows=cache.execute(query+' ORDER BY '+ordering+' LIMIT 20 OFFSET ?',(*args,(page-1)*20)).fetchall()
    items=[]
    for row in rows:
        base={key:(row['owner'] if key=='id' else bool(row[key]) if key=='title_default' else row[key]) for key in BASE}
        base.update({key:bool(row[key]) if row['bools']&(1<<i) else row[key] for i,key in enumerate(DETAIL) if row['present']&(1<<i)})
        items.append(base)
    from corporium import grammar
    return grammar.enrich_audit_page(db,dict(summary,total=total,page=page,pages=pages,items=items))


def audit(db,q):
    from corporium import grammar
    namespace='grammar-'+str(VERSION)+'-'+q.get('language','all')+'-'+q.get('source','all')
    with derived_state.store(db,namespace) as (cache,token):
        if cache is None:return None
        job=long_tasks.CURRENT.get()
        if job is not None:
            cache.set_progress_handler(lambda:int(job['cancel'].is_set()),5000)
        reader=None
        try:
            initialize(cache,indexes=False)
            previous=cache.execute('SELECT epoch FROM audit_state WHERE id=1').fetchone()
            if previous is not None and previous[0]>token[1]:return None
            if previous is None:owners=None
            else:owners=affected(db,cache,derived_state.changes(db,previous[0])) if previous[0]!=token[1] else set()
            if owners is None or owners:
                if owners is None:
                    # This connection is operation-local and closes at publication;
                    # bound the FILE-backed staging pager instead of tiny defaults.
                    cache.execute('PRAGMA temp.cache_size=-131072')
                    cache.execute('PRAGMA cache_size=-131072')
                    from corporium import word_values
                    reader=False
                    if record_sources.native(db) and word_values.enabled(db):
                        from corporium.grammar_native import Cold
                        try:reader=Cold(db,q,cache=cache,token=token)
                        except sqlite3.OperationalError as error:
                            # A readable project can have a writable sidecar
                            # while its authority cannot receive a new index.
                            if getattr(error,'sqlite_errorcode',0)&255==sqlite3.SQLITE_READONLY:return None
                            raise
                else:reader=False
                facts=grammar.collect_audit_facts(db,q,owners,_native_reader=reader)
                _write_facts(db,cache,facts,owners)
            ensure_indexes(cache)
            cache.execute('INSERT INTO audit_state VALUES(1,?) ON CONFLICT(id) DO UPDATE SET epoch=excluded.epoch',(token[1],))
            mode=int(q.get('lower')=='true')
            tags,ignored=_policy(db,cache,q,mode)
            summary=_summary(cache,mode,tags,ignored)
            result=_page(db,cache,q,mode,summary)
            _reclaim(cache)
            long_tasks.checkpoint()
            return result
        finally:
            cache.set_progress_handler(None,0)
            if reader:reader.close()


def _reclaim(cache):
    # Queue only replaced patterns: an unchanged audit never scans all current
    # words looking for garbage, and no valid/negative pattern is dropped.
    for content, in cache.execute('SELECT content FROM audit_garbage_contents LIMIT 128').fetchall():
        if not cache.execute('SELECT 1 FROM audit_word_rows WHERE content=? LIMIT 1',(content,)).fetchone():
            cache.execute('INSERT OR IGNORE INTO audit_garbage_patterns SELECT pattern FROM audit_contents WHERE id=?',(content,))
            cache.execute('DELETE FROM audit_contents WHERE id=?',(content,))
        cache.execute('DELETE FROM audit_garbage_contents WHERE content=?',(content,))
    for pattern, in cache.execute('SELECT pattern FROM audit_garbage_patterns LIMIT 128').fetchall():
        if not cache.execute('SELECT 1 FROM audit_contents WHERE pattern=? LIMIT 1',(pattern,)).fetchone():
            cache.execute('DELETE FROM audit_contents WHERE pattern=? AND NOT EXISTS(SELECT 1 FROM audit_word_rows w WHERE w.content=audit_contents.id)',(pattern,))
            for table in ('audit_labels','audit_policy_patterns','audit_verdicts'):
                cache.execute('DELETE FROM '+table+' WHERE pattern=?',(pattern,))
            cache.execute('DELETE FROM audit_patterns WHERE id=?',(pattern,))
        cache.execute('DELETE FROM audit_garbage_patterns WHERE pattern=?',(pattern,))
