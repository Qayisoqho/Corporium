"""Typed immutable catalogs and set expansion for ordinary strict reviews.

The attached source is a committed, verified native projection. Catalogs belong
to one unpublished review generation; no row points into mutable native keys.
"""
from collections import Counter
from pathlib import Path

from corporium import auto_match_index as native
from corporium import auto_preview_store
from corporium import derived_state
from corporium import long_tasks
from corporium.auto_link_update import STALE

EXTRA=('owner_value','source_value','candidate_value','word_position','match_position','match_ordinal')
CANDIDATE=(*native.TARGET_FIELDS,'lexeme_revision')
LABELS=('form','gloss','display_form','match_gloss','lid')


def initialize(db):
    from corporium import record_sources
    record_sources.schema_sql(db,'''
      CREATE TABLE IF NOT EXISTS auto_value_owners(n INTEGER PRIMARY KEY,generation INTEGER,kind TEXT,id TEXT,
        revision INTEGER,position INTEGER,title TEXT,text_sort TEXT,UNIQUE(generation,kind,id));
      CREATE TABLE IF NOT EXISTS auto_value_sources(n INTEGER PRIMARY KEY,generation INTEGER,key_id INTEGER,
        form TEXT,gloss TEXT,display_form TEXT,match_gloss TEXT,lid TEXT,UNIQUE(generation,key_id));
    ''')
    fields=','.join(name+(' INTEGER' if name in ('homonym_number','lexeme_revision') else ' TEXT') for name in CANDIDATE)
    db.execute('CREATE TABLE IF NOT EXISTS auto_value_candidates(n INTEGER PRIMARY KEY,generation INTEGER,key_id INTEGER,'+
               fields+',UNIQUE(generation,key_id))')
    db.execute('CREATE TABLE IF NOT EXISTS auto_garbage_generations(generation INTEGER PRIMARY KEY)')
    for table in ('owners','sources','candidates'):
        db.execute('CREATE INDEX IF NOT EXISTS auto_value_'+table+'_generation ON auto_value_'+table+'(generation,n)')


def attach(db,cache,token):
    """Only the controlled cache-only preparation stage may enable this path."""
    path=Path(next(r[2] for r in db.execute('PRAGMA database_list') if r[1]=='main')).resolve()
    cache.execute('ATTACH DATABASE ? AS auto_source',(path.as_uri()+'?mode=ro',))
    actual=cache.execute('SELECT identity,epoch,signature FROM auto_source.derived_change_state WHERE id=1').fetchone()
    if actual is None or tuple(actual)!=tuple(token[:3]):raise ValueError(STALE)
    if derived_state.stamp(db)!=token:raise ValueError(STALE)
    cache.execute('PRAGMA auto_source.cache_size=-393216')
    cache.execute('PRAGMA temp.cache_size=-131072')
    cache.execute('PRAGMA cache_size=-131072')


def stage(sink,db,lid,text_id,chosen,selected,numbering):
    """Expand eligible exact appearances, returning the linked-owner counts.

    Nonordinary independent references and every multipart catalog retain the
    complete matcher. Source order is published together with fallback rows.
    """
    if not getattr(sink,'attached',False):return None
    if db.execute('SELECT 1 FROM auto_match_multipart LIMIT 1').fetchone():return None
    keys=[(key,items[0][0]) for key,items in chosen.items() if len(items[0])==1 and not items[1]]
    if not keys:return None
    cache=sink.writer;generation=sink.generation
    db.execute('CREATE TEMP TABLE IF NOT EXISTS auto_review_bulk_keys(id INTEGER PRIMARY KEY)')
    db.execute('DELETE FROM temp.auto_review_bulk_keys')
    db.executemany('INSERT INTO temp.auto_review_bulk_keys VALUES(?)',((key,) for key,_ in keys))
    cache.execute('CREATE TEMP TABLE IF NOT EXISTS auto_review_selected(kind TEXT,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID')
    cache.execute('DELETE FROM temp.auto_review_selected')
    if selected:
        cache.executemany('INSERT INTO temp.auto_review_selected VALUES(?,?)',
                          (tuple(r) for r in db.execute('SELECT kind,id FROM temp.auto_match_selected_owners')))
    fields=','.join(CANDIDATE)
    cache.executemany('INSERT INTO auto_value_candidates(generation,key_id,'+fields+') VALUES('+','.join('?' for _ in range(2+len(CANDIDATE)))+')',
                      ((generation,key,*(candidate[name] for name in CANDIDATE)) for key,candidate in keys))
    cache.execute('INSERT INTO auto_value_sources(generation,key_id,'+','.join(LABELS)+') SELECT ?,k.id,'+
                  ','.join('k.'+name for name in LABELS)+''' FROM auto_value_candidates c
                  CROSS JOIN auto_source.auto_match_keys k ON k.id=c.key_id WHERE c.generation=?''',(generation,generation))
    if text_id!='@independent':
        restriction=" AND EXISTS(SELECT 1 FROM temp.auto_review_selected q WHERE q.kind='corpus' AND q.id=e.id)" if selected else ''
        args=[generation,lid]
        if text_id:restriction+=' AND t.id=?';args.append(text_id)
        cache.execute('''INSERT INTO auto_value_owners(generation,kind,id,revision,position,title,text_sort)
          SELECT ?,'corpus',e.id,e.revision,e.position,t.title,t.id FROM auto_source.texts t
          CROSS JOIN auto_source.entries e ON e.text_id=t.id WHERE t.language_id=?'''+restriction,args)
    if text_id in ('','@independent'):
        numbering.prepare('auto_match_selected_owners' if selected else None)
        cache.executemany('INSERT INTO auto_value_owners(generation,kind,id,revision,position,title,text_sort) VALUES(?,?,?,?,?,?,?)',
                          ((generation,'independent',r['id'],r['revision'],r['position'],'独立例句库','')
                           for r in db.execute('SELECT id,revision,position FROM temp.auto_match_example_order')))
    cache.execute('''CREATE TEMP TABLE auto_review_appearances(owner INTEGER,source INTEGER,candidate INTEGER,
      unit TEXT,revision INTEGER,kind TEXT,position INTEGER,ordinal INTEGER,linked INTEGER)''')
    if text_id!='@independent':
        cache.execute('''INSERT INTO temp.auto_review_appearances SELECT h.n,s.n,c.n,o.unit,u.revision,u.kind,
          o.position,o.ordinal,EXISTS(SELECT 1 FROM auto_source.lexical_links l WHERE l.unit_id=o.unit)
            OR EXISTS(SELECT 1 FROM auto_source.lexical_links l WHERE l.unit_id=o.shadow)
          FROM auto_value_owners h CROSS JOIN auto_source.auto_match_owners a ON a.kind=0 AND a.owner_id=h.id
          CROSS JOIN auto_source.auto_match_occurrences o ON o.kind=0 AND o.owner=a.id
          CROSS JOIN auto_value_candidates c ON c.generation=? AND c.key_id=o.key_id
          CROSS JOIN auto_value_sources s ON s.generation=? AND s.key_id=o.key_id
          CROSS JOIN auto_source.corpus_units u ON u.id=o.unit WHERE h.generation=? AND h.kind='corpus' ''',
                      (generation,generation,generation))
    if text_id in ('','@independent'):
        # The original detached predicate covers stale, manual, structural and
        # inherited references. Reuse it verbatim in the attached schema.
        from corporium import independent_annotations
        detached=independent_annotations.detached_sql(db,'l')
        # detached_sql only qualifies the link itself in native projects.
        if any(name in detached for name in ('SELECT','select')):
            # An older storage flavor needs its original reference reader.
            independent=False
        else:
            independent=True
            cache.execute('''INSERT INTO temp.auto_review_appearances SELECT h.n,s.n,c.n,
              'independent:'||h.id||':'||o.position||':@word',h.revision,'word',o.position,o.ordinal,
              EXISTS(SELECT 1 FROM auto_source.independent_links l WHERE l.example_id=h.id AND l.word_position=o.position
                AND (l.unit_key=o.unit OR k.alias<>'' AND instr(char(31)||k.alias||char(31),char(31)||l.unit_key||char(31)))
                AND NOT COALESCE('''+detached+''',0))
              FROM auto_value_owners h CROSS JOIN auto_source.auto_match_owners a ON a.kind=1 AND a.owner_id=h.id
              CROSS JOIN auto_source.auto_match_occurrences o ON o.kind=1 AND o.owner=a.id AND o.unit='@word'
              CROSS JOIN auto_source.auto_match_keys k ON k.id=o.key_id
              CROSS JOIN auto_value_candidates c ON c.generation=? AND c.key_id=o.key_id
              CROSS JOIN auto_value_sources s ON s.generation=? AND s.key_id=o.key_id
              WHERE h.generation=? AND h.kind='independent' ''',(generation,generation,generation))
    else:independent=False
    source=auto_preview_store.SOURCE
    fields=('n','present','unit_id','unit_revision','kind',*EXTRA)
    common=sum(1<<source.index(name) for name in source if name!='owner_kind')
    independent_mask=common+(1<<source.index('owner_kind'))
    cache.execute('INSERT INTO match_rows('+','.join(fields)+''') SELECT ?+row_number() OVER()-1,
      CASE h.kind WHEN 'independent' THEN ? ELSE ? END,r.unit,r.revision,r.kind,r.owner,r.source,r.candidate,
      CASE WHEN h.kind='independent' THEN r.position END,r.position,r.ordinal
      FROM temp.auto_review_appearances r CROSS JOIN auto_value_owners h ON h.n=r.owner WHERE NOT r.linked''',
                  (sink.count,independent_mask,common))
    sink.count=cache.execute('SELECT COALESCE(max(n)+1,0) FROM match_rows').fetchone()[0]
    linked=Counter({(r[0],r[1]):r[2] for r in cache.execute('''SELECT h.kind,h.id,count(*) FROM temp.auto_review_appearances r
      JOIN auto_value_owners h ON h.n=r.owner WHERE r.linked GROUP BY h.kind,h.id''')})
    cache.execute('DROP TABLE temp.auto_review_appearances')
    sink.bulk=True
    return linked,independent


def decode(db,rows,templates,generic):
    ordinary=[r for r in rows if r['candidate_value'] is not None]
    if not ordinary:return generic(db,rows,templates)
    def catalog(table,column,fields):
        ids={r[column] for r in ordinary}
        return {r['n']:{name:r[name] for name in fields} for r in db.execute('SELECT * FROM '+table+
                ' WHERE n IN ('+','.join('?' for _ in ids)+')',tuple(ids))}
    owners=catalog('auto_value_owners','owner_value',('kind','id','revision','position','title'))
    sources=catalog('auto_value_sources','source_value',LABELS)
    candidates=catalog('auto_value_candidates','candidate_value',CANDIDATE)
    fallback=iter(generic(db,[r for r in rows if r['candidate_value'] is None],templates));result=[]
    for row in rows:
        if row['candidate_value'] is None:result.append(next(fallback));continue
        owner=owners[row['owner_value']];source=sources[row['source_value']]
        value=dict(entry_id=owner['id'],entry_revision=owner['revision'],kind=row['kind'],form=source['form'],gloss=source['gloss'],
                   title=owner['title'],sentence_position=owner['position'],unit_id=row['unit_id'],unit_revision=row['unit_revision'],
                   effective_language_id=source['lid'],display_form=source['display_form'],display_gloss=source['match_gloss'])
        if owner['kind']=='independent':
            value['owner_kind']='independent'
            value['segmentation_ref']=dict(word=row['word_position'],key='@word',form=source['form'],gloss=source['gloss'],
                unit_form=source['form'],unit_gloss=source['gloss'],fragments=[])
        value.update(candidates[row['candidate_value']]);result.append(value)
    return result
