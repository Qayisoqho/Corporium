"""Native, bounded inputs used only by automatic annotation.

The private form directory contains scalar lookup keys, never dictionary JSON.
Candidate rules remain in sentence_dictionary; an ordinary page expands only
the definitions named by its forms or existing associations.
"""
from contextlib import ExitStack
from contextvars import ContextVar
from functools import wraps
from hashlib import sha256
import sqlite3
import struct

from corporium import derived_state
from corporium import dictionary_rows
from corporium import homonyms
from corporium import native_projection
from corporium import read_views
from corporium import record_sources

CURRENT = ContextVar('annotation_native_inputs', default=None)
CANDIDATES = read_views.Cache(24 * 1024**2)


def digest(value):
    """Typed, length-delimited ephemeral identities, without a JSON roundtrip."""
    result = sha256()
    def add(item):
        if isinstance(item, dict):
            result.update(b'd'+struct.pack('>Q',len(item)))
            for key in sorted(item):add(key);add(item[key])
        elif isinstance(item,(list,tuple)):
            result.update(b'l'+struct.pack('>Q',len(item)))
            for child in item:add(child)
        else:
            raw = item if isinstance(item,bytes) else str(item).encode('utf-8')
            result.update(type(item).__name__.encode()+b':'+struct.pack('>Q',len(raw))+raw)
    add(value)
    return result.hexdigest()


class Session:
    def __init__(self,db):
        self.db=db;self.stack=ExitStack();self.catalogs={};self.histories={}


def operation(function):
    @wraps(function)
    def run(db,*args,**kwargs):
        prior=CURRENT.get()
        if prior is not None and prior.db is db:return function(db,*args,**kwargs)
        session=Session(db);token=CURRENT.set(session)
        try:
            with session.stack:return function(db,*args,**kwargs)
        finally:CURRENT.reset(token)
    return run


def form_directory(source,cache,stamp):
    from corporium.sentence_dictionary import canon,completion_form_key
    cache.execute('CREATE TABLE IF NOT EXISTS completion_form_state(id INTEGER PRIMARY KEY,epoch INTEGER)')
    cache.execute('''CREATE TABLE IF NOT EXISTS completion_forms(
      kind TEXT,target TEXT,ordinal INTEGER,lid TEXT,exact TEXT,relaxed TEXT,
      PRIMARY KEY(kind,target,ordinal)) WITHOUT ROWID''')
    cache.execute('CREATE INDEX IF NOT EXISTS completion_form_exact ON completion_forms(lid,exact,target)')
    cache.execute('CREATE INDEX IF NOT EXISTS completion_form_relaxed ON completion_forms(lid,relaxed,target)')
    previous=cache.execute('SELECT epoch FROM completion_form_state WHERE id=1').fetchone()
    changes=derived_state.changes(source,previous[0]) if previous and stamp else [('all','',0)]
    full=previous is None or any(kind=='all' for kind,_,_ in changes)
    wanted={owner for kind,owner,_ in changes if kind in ('target','target-meta')}
    if full:cache.execute('DELETE FROM completion_forms')
    elif wanted:cache.executemany('DELETE FROM completion_forms WHERE target=?',((owner,) for owner in wanted))
    if full or wanted:
        from corporium import long_tasks
        for kind,table,field in (('lexeme','lexemes','headword'),('morpheme','morphemes','form')):
            if full:
                cursor=source.execute(f'SELECT id,language_id,{field} form FROM {table} ORDER BY id')
                def batches():
                    while rows:=cursor.fetchmany(400):yield rows
            else:
                def batches():
                    ids=sorted(wanted)
                    for start in range(0,len(ids),400):
                        batch=ids[start:start+400]
                        yield source.execute(f'SELECT id,language_id,{field} form FROM {table} WHERE id IN ('+','.join('?' for _ in batch)+') ORDER BY id',batch).fetchall()
            for rows in batches():
                if not rows:continue
                long_tasks.checkpoint(None,'正在准备标注候选…')
                ids=[row['id'] for row in rows];languages={row['id']:row['language_id'] for row in rows}
                values=[(kind,row['id'],0,row['language_id'],canon(row['form']),completion_form_key(row['form'])) for row in rows]
                # Every matched paradigm realization references a registered variant.
                # Narrowing by its form is safe; the existing semantic rules still
                # decide which usage/sense/form combinations are actually eligible.
                variants=source.execute('''SELECT v.target_id,v.slot ordinal,f.value form
                    FROM dictionary_value_rows a JOIN dictionary_value_rows v
                      ON v.target_kind=a.target_kind AND v.target_id=a.target_id AND v.parent=a.node
                    JOIN dictionary_value_rows f ON f.target_kind=v.target_kind AND f.target_id=v.target_id
                      AND f.parent=v.node AND f.slot='form' AND f.value_type='text'
                    WHERE a.target_kind=? AND a.parent=0 AND a.slot='variants' AND a.target_id IN ('''+','.join('?' for _ in ids)+')',(kind,*ids))
                values.extend((kind,row['target_id'],int(row['ordinal'])+1,languages[row['target_id']],canon(row['form']),completion_form_key(row['form'])) for row in variants)
                cache.executemany('INSERT OR REPLACE INTO completion_forms VALUES(?,?,?,?,?,?)',values)
    cache.execute('INSERT OR REPLACE INTO completion_form_state VALUES(1,?)',(stamp[1] if stamp else 0,))


class Targets(dict):
    def __init__(self,catalog):super().__init__();self.catalog=catalog
    def get(self,key,default=None):
        if key not in self:self.catalog.load([key])
        return super().get(key,default)


class Forms(dict):
    def __init__(self,catalog,column):super().__init__();self.catalog=catalog;self.column=column
    def get(self,key,default=None):
        if key not in self:
            self.catalog.lookup(key,self.column)
        return super().get(key,default)


class Catalog:
    def __init__(self,db,lid,tags):
        self.db=db;self.lid=lid;self.tags=tags;self.targets=Targets(self)
        self.exact=Forms(self,'exact');self.relaxed=Forms(self,'relaxed');self.loaded=set();self.values={}
        self.directory=None;self.stamp=None
        from corporium import replacement_preview
        self.identity=replacement_preview.snapshot(db)
        self.tag_identity=digest(tags)

    def __iter__(self):return iter((self.tags,self.targets,self.exact,self.relaxed))

    def trim(self):
        # Keep whole-scope work bounded by its current sentence chunk. The
        # directory and bounded shared candidates survive a local eviction.
        if len(self.loaded)>512 or len(self.exact)>1024 or len(self.relaxed)>1024:
            self.loaded.clear();self.targets.clear();self.values.clear()
            self.exact.clear();self.relaxed.clear()

    def open(self):
        if self.directory is not None:return
        session=CURRENT.get()
        if session is None:raise RuntimeError('Annotation directory requires an operation scope')
        cache,stamp=session.stack.enter_context(derived_state.store(self.db,'annotation-forms-v1'))
        if cache is None:
            cache=sqlite3.connect(':memory:');cache.row_factory=sqlite3.Row
            session.stack.callback(cache.close)
        form_directory(self.db,cache,stamp)
        self.directory,self.stamp=cache,stamp

    def load(self,ids):
        ids=sorted(set(ids)-self.loaded)
        if not ids:return
        from corporium import sentence_dictionary as completion
        from corporium import paradigms
        from corporium import lexicon
        lookup={name.casefold():t['id'] for t in self.tags.values() for name in [t['symbol'],*t['aliases']]}
        for start in range(0,len(ids),200):
            batch=ids[start:start+200]
            records=dictionary_rows.targets(self.db,batch,prepare=False)
            records={key:value for key,value in records.items() if value['language_id']==self.lid}
            homonyms.decorate_many(self.db,[x for x in records.values() if x['target_kind']=='lexeme'])
            for xid,x in records.items():
                key=(self.identity,self.lid,self.tag_identity,xid,x['revision']) if self.identity and self.stamp else None
                values=CANDIDATES.get(key) if key else None
                if values is None:
                    values=[]
                    for usage,sense,form in paradigms.matching_candidates(x['body'],x['headword'],lambda gloss,features:lexicon.auto_gloss_key(gloss,lookup,features)):
                        c=completion.candidate(x,usage,sense,form,self.tags)
                        if c:values.append(c)
                    CANDIDATES.put(key,values,512+8*len(repr(values)))
                self.values[xid]=values
            self.targets.update(records);self.loaded.update(batch)

    def lookup(self,key,column):
        from corporium.sentence_dictionary import canon,completion_form_key
        self.open()
        ids=[row[0] for row in self.directory.execute('SELECT DISTINCT target FROM completion_forms WHERE lid=? AND '+column+'=? ORDER BY target',(self.lid,key))]
        self.load(ids)
        normalize=canon if column=='exact' else completion_form_key
        index=self.exact if column=='exact' else self.relaxed
        index[key]=[c for xid in ids for c in self.values.get(xid,()) if normalize(c['matched_form'])==key]


def catalog(db,lid,tags):
    session=CURRENT.get()
    if session is None:return None
    if lid not in session.catalogs:session.catalogs[lid]=Catalog(db,lid,tags)
    return session.catalogs[lid]


def links(db,details):
    """Fetch only association facts; no source sentence reconstruction per unit."""
    from corporium import association_rows
    if not record_sources.native(db) or not association_rows.enabled(db):return
    corpus=[d for d in details if d['kind']=='corpus']
    for start in range(0,len(corpus),100):
        batch=corpus[start:start+100];by_id={d['id']:d for d in batch}
        if not batch:continue
        marks=','.join('?' for _ in batch);ids=list(by_id);values={}
        for d in batch:d['_completion_links']={}
        for row in db.execute('''SELECT l.*,u.entry_id,'confirmed' status,r.reason review_reason,c.body component
          FROM corpus_units u JOIN lexical_links l ON l.unit_id=u.id
          LEFT JOIN lexical_reviews r ON r.id=l.id LEFT JOIN component_links c ON c.id=l.id
          WHERE u.entry_id IN ('''+marks+')',ids):
            item=dict(row);owner=item.pop('entry_id');component=item.pop('component')
            item['review_reason']=item['review_reason'] or ''
            import json
            item['component_ref']=json.loads(component) if component else None
            item['features']=[]
            if not item.get('analysis_present'):item['form_id']=None
            by_id[owner]['_completion_links'][item['unit_id']]=item;values[item['id']]=item
        # Feature rows are small and ordered; read them directly, not through
        # morphology_analyses' JSON compatibility view.
        for row in db.execute('''SELECT f.link_id,f.tag_id FROM corpus_units u JOIN lexical_links l ON l.unit_id=u.id
          JOIN lexical_link_features f ON f.link_id=l.id WHERE u.entry_id IN ('''+marks+') ORDER BY f.link_id,f.position',ids):
            if values[row['link_id']].get('analysis_present'):values[row['link_id']]['features'].append(row['tag_id'])
        from corporium import component_links
        targets=dictionary_rows.targets(db,list({v['lexeme_id'] for v in values.values() if v['component_ref']}),prepare=False)
        for item in values.values():
            if item['component_ref']:
                item['component_review']=component_links.review(targets[item['lexeme_id']]['body'],item['component_ref'])


def bind_corpus(db,d,index,key,target,lid):
    """Annotation's already-checked sentence, with live typed link/target guards.

    Keep the established selection/feature validator and the same link writes;
    avoid the display-oriented unit_info JSON/body reconstruction on this path.
    Other callers (including automatic association) keep their original writer.
    """
    from corporium import association_rows
    if d['kind']!='corpus' or not record_sources.native(db) or not association_rows.enabled(db):return False
    from corporium import segmentation, lexicon, morphology
    import uuid
    unit=segmentation.link_unit(d['body']['words'][index],dict(key=key))
    row=db.execute('SELECT u.*,e.revision entry_revision FROM corpus_units u JOIN entries e ON e.id=u.entry_id WHERE u.id=?',(unit.get('unit_id'),)).fetchone()
    if not row or not row['active'] or row['entry_id']!=d['id']:raise ValueError('语素已变化，请重新选择')
    if row['entry_revision']!=d['revision']:raise ValueError('例句已修改，请重新打开形态分析')
    if d['body']['words'][index].get('unit_type') in ('phonological_boundary','punctuation'):raise ValueError('标点或音系边界不能关联词典')
    old=dict(db.execute('SELECT * FROM lexical_links WHERE unit_id=?',(row['id'],)).fetchone() or {})
    x=dictionary_rows.targets(db,[target['lexeme_id']],prepare=False).get(target['lexeme_id'])
    if not x or x['language_id']!=d['language_id'] or x['revision']!=target['lexeme_revision']:raise ValueError('词条已修改或语言不一致，请重新选择')
    usage,sense=lexicon.selection(x['body'],target['usage_id'] or None,target['sense_id'] or None)
    previous=morphology.analysis(db,old['id']) if old else dict(features=[])
    values=dict(form_id=target.get('form_id'),features=previous.get('features',[]),usage_id=target['usage_id'],sense_id=target['sense_id'])
    preserved=previous if old.get('lexeme_id')==x['id'] else {'component_ref':None}
    identity=old.get('id') or str(uuid.uuid4())
    db.execute('''INSERT INTO lexical_links(id,unit_id,lexeme_id,usage_id,sense_id,notes,language_id,revision)
      VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET lexeme_id=excluded.lexeme_id,usage_id=excluded.usage_id,
      sense_id=excluded.sense_id,notes=excluded.notes,revision=excluded.revision''',
      (identity,row['id'],x['id'],usage['id'] if usage else None,sense['id'] if sense else None,old.get('notes',''),lid,old.get('revision',0)+1))
    morphology.set_analysis(db,identity,{**preserved,**values},x)
    db.execute('DELETE FROM lexical_reviews WHERE id=?',(identity,))
    return True
