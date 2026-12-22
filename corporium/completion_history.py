"""Demand-driven whole-word history from native rows, without structure JSON.

Only words with saved inherited bindings are assembled. Equal structures and
associations share one checked representative; per-owner counts allow exclusion
of the destination without repeating the corpus aggregation for every sentence.
"""
from collections import defaultdict
import sqlite3

from corporium import completion_native
from corporium import derived_state
from corporium import native_projection
from corporium import read_views
from corporium import replacement_preview
from corporium import word_values

POOLS=read_views.Cache(48*1024**2)
TEMPLATES=read_views.Cache(24*1024**2,max_items=8192)


def available(db):
    from corporium import record_sources, independent_annotations, association_rows
    return record_sources.native(db) and word_values.enabled(db) and independent_annotations.enabled(db) and association_rows.enabled(db)


class History:
    def __init__(self,source):
        self.source=source;self.directory=None
        self.snapshot=replacement_preview.snapshot(source);self.pools=read_views.Cache(48*1024**2);self.committed=False

    def open(self):
        if self.directory is not None:return
        session=completion_native.CURRENT.get()
        cache,stamp=session.stack.enter_context(derived_state.store(self.source,'annotation-history-forms-v1'))
        if cache is None:
            cache=sqlite3.connect(':memory:');cache.row_factory=sqlite3.Row
            session.stack.callback(cache.close)
        cache.execute('CREATE TABLE IF NOT EXISTS forms(form TEXT PRIMARY KEY,normalized TEXT) WITHOUT ROWID')
        cache.execute('CREATE INDEX IF NOT EXISTS forms_normalized ON forms(normalized,form)')
        cache.execute('CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY,epoch INTEGER)')
        previous=cache.execute('SELECT epoch FROM state WHERE id=1').fetchone()
        changes=derived_state.changes(self.source,previous[0]) if previous and stamp else [('all','',0)]
        full=previous is None or any(kind=='all' for kind,_,_ in changes)
        owners={(kind.removesuffix('-meta'),owner) for kind,owner,_ in changes if kind.removesuffix('-meta') in ('corpus','independent')}
        from corporium import word_analysis_memory as memory
        def add(cursor):
            from corporium import long_tasks
            while rows:=cursor.fetchmany(1000):
                long_tasks.checkpoint(None,'正在准备历史标注形式…')
                cache.executemany('INSERT OR IGNORE INTO forms VALUES(?,?)',((row[0],memory.form_key(row[0])) for row in rows if row[0]))
        if full:
            cache.execute('DELETE FROM forms')
            add(self.source.execute('SELECT DISTINCT form FROM sentence_word_rows UNION SELECT DISTINCT form FROM independent_word_overrides'))
        elif owners:
            # Old spellings may stay in this small vocabulary: actual occurrences
            # are always read live. This avoids false negatives after undo/moves.
            for kind in ('corpus','independent'):
                ids=sorted(owner for k,owner in owners if k==kind)
                for start in range(0,len(ids),400):
                    batch=ids[start:start+400];marks=','.join('?' for _ in batch)
                    add(self.source.execute('SELECT DISTINCT form FROM sentence_word_rows WHERE kind=? AND owner_id IN ('+marks+')',(kind,*batch)))
                    if kind=='independent':add(self.source.execute('SELECT DISTINCT form FROM independent_word_overrides WHERE example_id IN ('+marks+')',batch))
        cache.execute('INSERT OR REPLACE INTO state VALUES(1,?)',(stamp[1] if stamp else 0,))
        self.directory=cache
        self.committed=stamp is not None

    def pool(self,lid,key):
        local=(lid,key)
        cached=self.pools.get(local)
        if cached is not None:return cached
        self.open()
        identity=(self.snapshot,lid,key) if self.snapshot and self.committed else None
        saved=POOLS.get(identity) if identity else None
        if saved is None:
            self.open()
            forms=[row[0] for row in self.directory.execute('SELECT form FROM forms WHERE normalized=? ORDER BY form',(key,))]
            saved=self.collect(lid,forms)
            # Account for owner dictionaries as well as shared structure tuples.
            cost=replacement_preview.size(saved,POOLS.limit)
            POOLS.put(identity,saved,cost)
        else:cost=replacement_preview.size(saved,self.pools.limit)
        self.pools.put(local,saved,cost)
        return saved

    def collect(self,lid,forms):
        if not forms:return []
        db=self.source;groups={};reader=word_values.Values(db);structures={}
        db.execute('CREATE TEMP TABLE IF NOT EXISTS completion_history_words(kind TEXT,owner TEXT,position INTEGER,word TEXT,PRIMARY KEY(kind,owner,position)) WITHOUT ROWID')
        from corporium import long_tasks
        for kind in ('corpus','independent'):
            # An empty binding category cannot contribute reusable history,
            # regardless of how many occurrences its source vocabulary has.
            if not db.execute('SELECT 1 FROM gloss_bindings WHERE owner_kind=? LIMIT 1',(kind,)).fetchone():continue
            for start in range(0,len(forms),300):
                batch=forms[start:start+300];marks=','.join('?' for _ in batch)
                # Use the existing NOCASE form index; filter exact directory
                # spellings after fetching, without defeating SQLite's index choice.
                base=''' FROM sentence_word_rows w JOIN sentence_text_rows s ON s.kind=w.kind AND s.owner_id=w.owner_id
                  JOIN word_value_profiles p ON p.id=w.extra
                  LEFT JOIN entries e ON w.kind='corpus' AND e.id=w.owner_id LEFT JOIN texts t ON t.id=e.text_id
                  LEFT JOIN dictionary_examples x ON w.kind='independent' AND x.id=w.owner_id
                  LEFT JOIN independent_word_overrides o ON w.kind='independent' AND o.example_id=w.owner_id AND o.position=w.position
                  LEFT JOIN corpus_units u ON w.kind='corpus' AND u.entry_id=w.owner_id AND u.kind='word' AND u.active=1 AND u.position=w.position
                  WHERE w.kind=? AND COALESCE(NULLIF(s.language_id,''),t.language_id,x.language_id)=?
                  AND NOT EXISTS(SELECT 1 FROM code_spans c WHERE c.owner_kind=w.kind AND c.record_id=w.owner_id)
                  AND EXISTS(SELECT 1 FROM gloss_bindings b WHERE b.owner_kind=w.kind AND b.owner_id=w.owner_id
                    AND b.word_id=CASE WHEN w.kind='corpus' THEN u.id ELSE COALESCE(o.annotation_id,p.annotation_id) END)
                  AND NOT EXISTS(SELECT 1 FROM gloss_bindings b WHERE b.owner_kind=w.kind AND b.owner_id=w.owner_id
                    AND b.word_id=CASE WHEN w.kind='corpus' THEN u.id ELSE COALESCE(o.annotation_id,p.annotation_id) END AND b.mode<>'inherit')'''
                fields="SELECT w.owner_id,w.position,w.form,w.gloss,p.source_id,u.id corpus_word,COALESCE(o.annotation_id,p.annotation_id) independent_word,o.id override_id,o.form override_form,o.gloss override_gloss"
                condition=' AND w.form COLLATE NOCASE IN ('+marks+') AND o.id IS NULL'
                # Reject unbound occurrences before fetching sentence headers,
                # language owners and extended properties. Common bare forms
                # can occur tens of thousands of times yet have no reusable
                # analysis. Materialization keeps SQLite from reordering that
                # cheap indexed existence test behind the wide joins below.
                # CROSS JOIN first resolves the exact word; letting SQLite
                # start with bindings repeats every sibling's identity lookup.
                if kind=='corpus':
                    bound='''SELECT 1 FROM corpus_units cu CROSS JOIN gloss_bindings gb
                      ON gb.owner_kind='corpus' AND gb.owner_id=w.owner_id AND gb.word_id=cu.id
                      WHERE cu.entry_id=w.owner_id AND cu.active=1 AND cu.kind='word' AND cu.position=w.position'''
                else:
                    bound='''SELECT 1 FROM word_value_profiles wp CROSS JOIN gloss_bindings gb
                      ON gb.owner_kind='independent' AND gb.owner_id=w.owner_id AND gb.word_id=wp.annotation_id
                      WHERE wp.id=w.extra'''
                early='''WITH eligible AS MATERIALIZED (SELECT w.* FROM sentence_word_rows w INDEXED BY sentence_word_form
                  WHERE w.kind=? AND w.form COLLATE NOCASE IN ('''+marks+') AND EXISTS('+bound+')) '
                query=early+fields+base.replace('FROM sentence_word_rows w JOIN','FROM eligible w JOIN',1)+condition
                args=[kind,*batch,kind,lid,*batch]
                if kind=='independent':
                    override=base.replace('FROM sentence_word_rows w JOIN sentence_text_rows',
                        "FROM independent_word_overrides o CROSS JOIN sentence_word_rows w ON w.kind='independent' AND w.owner_id=o.example_id AND w.position=o.position JOIN sentence_text_rows",1)
                    override=override.replace("LEFT JOIN independent_word_overrides o ON w.kind='independent' AND o.example_id=w.owner_id AND o.position=w.position",'')
                    query+=' UNION ALL '+fields+override+' AND o.form IN ('+marks+')'
                    args.extend([kind,lid,*batch])
                query+=' ORDER BY 1,2'
                cursor=db.execute(query,args)
                while rows:=cursor.fetchmany(400):
                    rows=[r for r in rows if (r['override_form'] if r['override_id'] else r['form']) in batch]
                    if not rows:continue
                    long_tasks.checkpoint(None,'正在汇总历史标注…')
                    db.execute('DELETE FROM temp.completion_history_words')
                    db.executemany('INSERT INTO temp.completion_history_words VALUES(?,?,?,?)',((kind,r['owner_id'],r['position'],r['corpus_word'] if kind=='corpus' else r['independent_word']) for r in rows))
                    bindings=defaultdict(list);links=defaultdict(list)
                    for r in db.execute('''SELECT w.owner,w.position,b.unit_key,b.meaning_id,b.mode,b.override_text,b.pattern
                      FROM temp.completion_history_words w JOIN gloss_bindings b
                      ON b.owner_kind=w.kind AND b.owner_id=w.owner AND b.word_id=w.word ORDER BY w.owner,w.position,b.unit_key'''):
                        bindings[r['owner'],r['position']].append(tuple(r)[2:])
                    if kind=='corpus':
                        features=defaultdict(list)
                        for r in db.execute('''SELECT f.link_id,f.tag_id FROM temp.completion_history_words w
                          JOIN corpus_units u ON u.id=w.word OR u.parent_id=w.word
                          JOIN lexical_links l ON l.unit_id=u.id JOIN lexical_link_features f ON f.link_id=l.id
                          WHERE u.active=1 ORDER BY f.link_id,f.position'''):features[r[0]].append(r[1])
                        for r in db.execute('''SELECT w.owner,w.position,l.lexeme_id,l.usage_id,l.sense_id,
                          CASE WHEN l.analysis_present THEN l.form_id END form_id,l.id,l.analysis_present,s.body,c.body,r.reason
                          FROM temp.completion_history_words w JOIN corpus_units u ON u.id=w.word OR u.parent_id=w.word
                          JOIN lexical_links l ON l.unit_id=u.id LEFT JOIN unit_segments s ON s.id=u.id
                          LEFT JOIN component_links c ON c.id=l.id LEFT JOIN lexical_reviews r ON r.id=l.id
                          WHERE u.active=1 ORDER BY w.owner,w.position,u.kind,u.position,l.id'''):
                            values=tuple(r)
                            links[r[0],r[1]].append((*values[2:6],tuple(features[r[6]]) if r[7] else None,*values[8:]))
                    else:
                        # features/component_ref are existing legacy extension
                        # values. Do not generate a new JSON association document.
                        for r in db.execute('''SELECT w.owner,w.position,t.lexeme_id,t.usage_id,t.sense_id,t.form_id,
                          t.payload->'$.features',t.payload->'$.component_ref',t.ref_form,t.ref_gloss,t.ref_unit_form,
                          t.ref_unit_gloss,t.ref_snapshot,t.unit_key,t.ref_detached
                          FROM temp.completion_history_words w JOIN independent_links t
                          ON t.example_id=w.owner AND t.word_position=w.position ORDER BY w.owner,w.position,t.position'''):
                            links[r[0],r[1]].append(tuple(r)[2:])
                    for row in rows:
                        owner,position=row['owner_id'],row['position'];at=(owner,position)
                        if not links[at]:continue
                        sid=row['source_id']
                        if sid not in structures:
                            extra=reader.value(sid)
                            structures[sid]={key:extra[key] for key in ('morph_groups','infix_confirmation','redup_id') if key in extra}
                        structure=structures[sid]
                        form,gloss=row['form'],row['gloss']
                        if row['override_id']:
                            # Rare overridden/complex sources retain their complete
                            # typed reader and original representative validation.
                            from corporium import independent_annotations
                            raw=dict(db.execute('SELECT * FROM independent_word_overrides WHERE id=?',(row['override_id'],)).fetchone())
                            word=independent_annotations.read_overrides(db,[raw])[row['override_id']][1]
                            form,gloss=word['form'],word['gloss'];structure={k:word[k] for k in ('morph_groups','infix_confirmation','redup_id') if k in word}
                        if structure.get('redup_id'):
                            from corporium import record_sources
                            body=record_sources.read(db,'entries' if kind=='corpus' else 'dictionary_examples',owner)
                            structure={**structure,'reduplications':[r for r in body.get('reduplications',[]) if any(r[n]['word_id']==structure['redup_id'] for n in ('source','base'))]}
                        identity=(form,gloss,native_projection.freeze(structure),tuple(bindings[at]),tuple(links[at]))
                        group=groups.setdefault(identity,dict(form=form,count=0,owners={},first=[]))
                        group['count']+=1;owner_key=(kind,owner)
                        group['owners'][owner_key]=group['owners'].get(owner_key,0)+1
                        # Two distinct owners suffice for a representative after
                        # excluding one whole destination, regardless of word count.
                        if len(group['first'])<2 and all((r['kind'],r['owner_id'])!=owner_key for r in group['first']):
                            group['first'].append(dict(kind=kind,owner_id=owner,position=position))
                    if len(structures)>4096:structures.clear()
        db.execute('DELETE FROM temp.completion_history_words')
        return list(groups.values())


def groups(db,destination,wanted,boundaries):
    from corporium import word_analysis_memory as memory
    session=completion_native.CURRENT.get()
    if session is None or not available(db):return None
    if 'native' not in session.histories or session.histories['native'].snapshot!=replacement_preview.snapshot(db):
        session.histories['native']=History(db)
    history=session.histories['native']
    out={};exclude=(destination['kind'],destination['id'])
    for key in sorted(wanted):
        for group in history.pool(destination['language_id'],key):
            if memory.form_key(group['form'],boundaries) not in wanted[key]:continue
            count=group['count']-group['owners'].get(exclude,0)
            row=next((row for row in group['first'] if (row['kind'],row['owner_id'])!=exclude),None)
            if count and row:
                cache_key=(history.snapshot,destination['language_id'],row['kind'],row['owner_id'],row['position']) if history.committed else None
                out[len(out)]=dict(row=row,count=count,cache_key=cache_key,sources=[dict(kind=row['kind'],id=row['owner_id'],word=row['position'])])
    return out


def validation_inputs(db,groups,targets):
    """Batch complete representative sources without weakening their validator."""
    if not groups:return
    if completion_native.CURRENT.get() is None or not available(db):
        for group in groups.values():yield group,None
        return
    from corporium import annotations, dictionary_rows, homonyms, languages, lexicon, long_tasks
    language_catalog={r['id']:dict(r) for r in db.execute('SELECT * FROM languages')}
    values=list(groups.values())
    for start in range(0,len(values),50):
        long_tasks.checkpoint(None,'正在核对历史标注候选…')
        batch=values[start:start+50];details={}
        for kind in ('corpus','independent'):
            ids=list(dict.fromkeys(g['row']['owner_id'] for g in batch if g['row']['kind']==kind))
            if not ids:continue
            found=annotations.get_many(db,kind,ids)
            if kind=='corpus':
                bodies=[]
                for rid,d in found.items():
                    languages.annotate(d['body'],d['owner_language'],language_catalog)
                    d['body']={**d['body'],'id':rid};bodies.append(d['body'])
                lexicon.enrich(db,bodies)
            else:annotations.enrich_many(db,kind,{rid:d['body'] for rid,d in found.items()})
            completion_native.links(db,list(found.values()))
            details.update({(kind,rid):d for rid,d in found.items()})
        ids={link['lexeme_id'] for d in details.values() for link in
             (d.get('_completion_links',{}).values() if d['kind']=='corpus' else d['body'].get('targets',[]))}
        targets.clear();targets.update(dictionary_rows.targets(db,list(ids),prepare=False))
        homonyms.decorate_many(db,[x for x in targets.values() if x['target_kind']=='lexeme'])
        for group in batch:
            row=group['row'];d=details.get((row['kind'],row['owner_id']))
            if d is not None:yield group,d
