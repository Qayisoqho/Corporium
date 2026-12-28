"""Set-based native audit capture and owner-local occurrence storage.

The attached authority is read-only and pinned to the caller's committed source
identity. Only distinct semantic recipes cross into Python; ordinary occurrences
stay in SQLite through numbering, publication and pattern aggregation.
"""
from pathlib import Path

from corporium import derived_state
from corporium import long_tasks
from corporium import record_sources


def initialize(cache, *, indexes=True):
    cache.execute('''CREATE TABLE IF NOT EXISTS audit_word_rows(owner_key INTEGER,event INTEGER,
      word INTEGER,number INTEGER,content INTEGER,PRIMARY KEY(owner_key,word)) WITHOUT ROWID''')
    if indexes:ensure_indexes(cache)


def ensure_indexes(cache):
    cache.execute('CREATE INDEX IF NOT EXISTS audit_word_content ON audit_word_rows(content,owner_key,word)')


def number_words(cache,query,args=()):
    """Number all positions of selected owners, retaining normal prefix words.

    NULL event marks an unnumbered ordinary input; a NULL lexical number alone
    is a valid punctuation fact and must never be used as an invalidation flag.
    """
    cache.execute('DROP TABLE IF EXISTS temp.audit_number_owners')
    cache.execute('CREATE TEMP TABLE audit_number_owners(owner_key INTEGER PRIMARY KEY)')
    cache.execute('INSERT OR IGNORE INTO temp.audit_number_owners '+query,args)
    cache.execute('''DELETE FROM temp.audit_number_owners AS n WHERE NOT EXISTS(
      SELECT 1 FROM audit_word_rows w WHERE w.owner_key=n.owner_key AND w.event IS NULL)''')
    if cache.execute('SELECT 1 FROM temp.audit_number_owners LIMIT 1').fetchone() is None:return
    cache.execute('''CREATE TEMP TABLE audit_numbered(owner_key INTEGER,word INTEGER,event INTEGER,number INTEGER,
      PRIMARY KEY(owner_key,word)) WITHOUT ROWID''')
    cache.execute('''INSERT INTO temp.audit_numbered SELECT w.owner_key,w.word,
      row_number() OVER win-1+sum((c.review<>0)+c.boundary) OVER win+o.word_prefix,
      CASE WHEN c.lexical THEN sum(c.lexical) OVER win END
      FROM temp.audit_number_owners n CROSS JOIN audit_word_rows w ON w.owner_key=n.owner_key
      CROSS JOIN audit_contents c ON c.id=w.content CROSS JOIN audit_owners o ON o.owner_key=w.owner_key
      WINDOW win AS(PARTITION BY w.owner_key ORDER BY w.word ROWS UNBOUNDED PRECEDING)''')
    cache.execute('''UPDATE audit_word_rows AS w SET (event,number)=(SELECT n.event,n.number FROM temp.audit_numbered n
      WHERE n.owner_key=w.owner_key AND n.word=w.word) WHERE owner_key IN (SELECT owner_key FROM temp.audit_number_owners)''')
    cache.execute('DROP TABLE temp.audit_numbered')


def number_policy(cache,mode,changed):
    restriction='' if changed else ''' AND EXISTS(SELECT 1 FROM audit_mode_dirty d
      WHERE d.mode=? AND d.kind=o.kind AND d.owner=o.id)'''
    number_words(cache,'''SELECT w.owner_key FROM audit_verdicts v CROSS JOIN audit_contents c ON c.pattern=v.pattern
      CROSS JOIN audit_word_rows w ON w.content=c.id CROSS JOIN audit_owners o
        ON o.owner_key=w.owner_key AND o.language_id=v.language
      WHERE v.mode=? AND v.issue<>'usage' '''+restriction,(mode,) if changed else (mode,mode))


def number_usage(cache,mode,tag):
    number_words(cache,'''SELECT w.owner_key FROM audit_verdicts v CROSS JOIN audit_contents c ON c.pattern=v.pattern
      CROSS JOIN audit_word_rows w ON w.content=c.id CROSS JOIN audit_owners o
        ON o.owner_key=w.owner_key AND o.language_id=v.language
      WHERE v.mode=? AND v.tag=? AND v.issue='usage' ''',(mode,tag))


def forget(cache):
    cache.execute('''INSERT OR IGNORE INTO audit_garbage_contents SELECT w.content FROM temp.audit_updated u
      CROSS JOIN audit_owners o ON o.kind=u.kind AND o.id=u.id
      CROSS JOIN audit_word_rows w ON w.owner_key=o.owner_key''')
    cache.execute('''DELETE FROM audit_word_rows WHERE owner_key IN (
      SELECT o.owner_key FROM temp.audit_updated u JOIN audit_owners o ON o.kind=u.kind AND o.id=u.id)''')


class Records(dict):
    """Ordinary metadata is read only when an actual relationship needs it."""
    def __init__(self,reader,orders):
        super().__init__();self.reader=reader;self.orders=orders;self.native=set()
    def get(self,key,default=None):
        value=super().get(key)
        if value is not None:return value
        row=self.reader.stage.execute('SELECT * FROM temp.audit_header_rows WHERE kind=? AND id=?',key).fetchone()
        if row is None:return default
        names=('kind','id','language_id','owner_language','title','title_default','text_id','position','lexeme_id')
        value={name:row[name] for name in names};value['title_default']=bool(value['title_default'])
        self[key]=value
        self.native.add(key)
        self.orders[key]=(row['kind_order'],row['text_order'],row['position'] if key[0]=='corpus' else row['source_order'],row['source_order'])
        return value


def headers(reader):
    cache=reader.stage
    cache.execute('''CREATE TEMP TABLE audit_header_rows(kind TEXT,id TEXT,language_id TEXT,owner_language TEXT,title TEXT,
      title_default INTEGER,text_id TEXT,position INTEGER,lexeme_id TEXT,kind_order INTEGER,text_order INTEGER,source_order INTEGER,
      orphaned INTEGER,PRIMARY KEY(kind,id)) WITHOUT ROWID''')
    cache.execute('''INSERT INTO temp.audit_header_rows SELECT 'corpus',e.id,s.language_id,t.language_id,t.title,0,e.text_id,e.position,
      NULL,0,t.rowid,e.rowid,s.orphaned FROM temp.audit_bulk_eligible s CROSS JOIN audit_source.entries e ON s.kind='corpus' AND e.id=s.id
      JOIN audit_source.texts t ON t.id=e.text_id''')
    cache.execute('''INSERT INTO temp.audit_header_rows SELECT 'independent',e.id,s.language_id,e.language_id,
      COALESCE(NULLIF(s.source,''),'独立例句'),s.source IS NULL OR s.source='',NULL,NULL,NULL,1,0,e.rowid,s.orphaned
      FROM temp.audit_bulk_eligible s CROSS JOIN audit_source.dictionary_examples e ON s.kind='independent' AND e.id=s.id
      WHERE typeof(s.source) IN ('null','text') AND NOT EXISTS(SELECT 1 FROM audit_source.independent_links l WHERE l.example_id=s.id)''')
    return cache.execute('SELECT count(*) FROM temp.audit_header_rows').fetchone()[0]


def fallback_rows(reader,kind):
    args=[];language=reader.q.get('language','all')
    if kind=='corpus':
        sql='''SELECT e.id,e.position,e.text_id,t.title,t.language_id,t.rowid text_order,e.rowid source_order
          FROM audit_source.texts t CROSS JOIN audit_source.entries e ON t.id=e.text_id
          JOIN audit_source.sentence_text_rows s ON s.kind='corpus' AND s.owner_id=e.id
          WHERE NOT EXISTS(SELECT 1 FROM temp.audit_header_rows a WHERE a.kind='corpus' AND a.id=e.id)'''
        order='t.rowid,e.position';owner_language='t.language_id'
    else:
        sql='''SELECT e.id,e.language_id,e.rowid source_order FROM audit_source.dictionary_examples e
          JOIN audit_source.sentence_text_rows s ON s.kind='independent' AND s.owner_id=e.id
          WHERE NOT EXISTS(SELECT 1 FROM temp.audit_header_rows a WHERE a.kind='independent' AND a.id=e.id)'''
        order='e.rowid';owner_language='e.language_id'
    if language!='all':sql+=" AND COALESCE(NULLIF(s.language_id,''),"+owner_language+')=?';args.append(language)
    return reader.stage.execute(sql+' ORDER BY '+order,args)


def uncertain(reader,targets):
    cache=reader.stage
    cache.execute('CREATE TEMP TABLE audit_native_uncertain_targets(id TEXT PRIMARY KEY) WITHOUT ROWID')
    cache.executemany('INSERT INTO temp.audit_native_uncertain_targets VALUES(?)',((target,) for target in targets))
    cache.execute('CREATE TEMP TABLE audit_native_uncertain_units(unit INTEGER PRIMARY KEY,sequence INTEGER)')
    cache.execute('''INSERT INTO temp.audit_native_uncertain_units SELECT u.rowid,l.rowid FROM audit_source.lexical_links l
      CROSS JOIN audit_source.corpus_units u ON u.id=l.unit_id
      WHERE l.lexeme_id IN (SELECT id FROM temp.audit_native_uncertain_targets) ORDER BY u.rowid''')
    cache.execute('''CREATE TEMP TABLE audit_native_pending AS SELECT g.id,g.sequence FROM (
      SELECT u.entry_id id,min(n.sequence) sequence FROM temp.audit_native_uncertain_units n
      CROSS JOIN audit_source.corpus_units u ON u.rowid=n.unit GROUP BY u.entry_id) g
      JOIN temp.audit_header_rows h ON h.kind='corpus' AND h.id=g.id''')
    cache.execute('CREATE UNIQUE INDEX temp.audit_native_pending_owner ON audit_native_pending(id)')
    for table in ('audit_native_uncertain_units','audit_native_uncertain_targets'):cache.execute('DROP TABLE temp.'+table)


def publish_headers(reader,cache):
    fields='kind,id,language_id,owner_language,title,title_default,text_id,position,lexeme_id,kind_order,text_order,source_order'
    cache.execute('INSERT INTO audit_owners('+fields+') SELECT '+fields+' FROM temp.audit_header_rows')


def annotation_rows(reader,records):
    cache=reader.stage
    live="""(c.unit_id='@sentence' OR CASE WHEN c.owner_kind='corpus' THEN EXISTS(
      SELECT 1 FROM audit_source.corpus_units u WHERE u.id=c.unit_id AND u.active=1 AND u.kind='word')
      ELSE EXISTS(SELECT 1 FROM audit_source.word_value_profiles p CROSS JOIN audit_source.sentence_word_rows w
        ON w.extra=p.id AND w.kind='independent' AND w.owner_id=c.record_id WHERE p.annotation_id=c.unit_id) END)"""
    cache.execute('''CREATE TEMP TABLE audit_native_annotations AS SELECT h.kind,h.id,c.rowid sequence,c.value
      FROM temp.audit_header_rows h CROSS JOIN audit_source.annotation_cells c ON c.owner_kind=h.kind AND c.record_id=h.id
      JOIN audit_source.annotation_layers l ON l.id=c.layer_id
      WHERE l.language_id IS NOT h.language_id OR NOT '''+live)
    cache.execute('CREATE TEMP TABLE audit_fallback_metadata(kind TEXT,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID')
    cache.executemany('INSERT INTO temp.audit_fallback_metadata VALUES(?,?)',(key for key in records if key not in records.native))
    return cache.execute('''SELECT c.rowid audit_sequence,c.*,l.language_id layer_language,'''+live+''' audit_live
      FROM temp.audit_fallback_metadata h CROSS JOIN audit_source.annotation_cells c ON c.owner_kind=h.kind AND c.record_id=h.id
      JOIN audit_source.annotation_layers l ON l.id=c.layer_id''')


def publish_prefix(reader,cache):
    cache.execute('''UPDATE temp.audit_stage_findings SET event=event+1 WHERE phase>0 AND EXISTS(
      SELECT 1 FROM temp.audit_header_rows h WHERE h.kind=audit_stage_findings.kind AND h.id=audit_stage_findings.owner AND h.orphaned)''')
    cache.execute('''INSERT INTO temp.audit_stage_findings SELECT -1,kind,id,0,0,0,0,3,0,'pending','旧形态分析待核对',
      NULL,NULL,NULL,NULL,NULL,NULL,NULL FROM temp.audit_header_rows WHERE orphaned''')
    if cache.execute("SELECT 1 FROM temp.sqlite_master WHERE name='audit_native_pending'").fetchone():
        cache.execute('''UPDATE temp.audit_stage_findings SET event=event+1 WHERE kind='corpus' AND phase>3
          AND owner IN (SELECT id FROM temp.audit_native_pending)''')
        cache.execute('''CREATE TEMP TABLE audit_native_event_offsets AS SELECT kind,owner,max(event)+1 n
          FROM temp.audit_stage_findings WHERE phase<3 GROUP BY kind,owner''')
        cache.execute('CREATE UNIQUE INDEX temp.audit_native_event_owner ON audit_native_event_offsets(kind,owner)')
        cache.execute('''INSERT INTO temp.audit_stage_findings SELECT -1,'corpus',p.id,COALESCE(e.n,0),
          0,3,p.sequence,3,0,'pending','关联词条的原语素组分已删除',NULL,NULL,NULL,NULL,NULL,NULL,NULL
          FROM temp.audit_native_pending p LEFT JOIN temp.audit_native_event_offsets e ON e.kind='corpus' AND e.owner=p.id''')
        cache.execute('DROP TABLE temp.audit_native_event_offsets')
    cache.execute('''CREATE TEMP TABLE audit_native_event_offsets AS SELECT kind,owner,max(event)+1 n
      FROM temp.audit_stage_findings WHERE phase<5 GROUP BY kind,owner''')
    cache.execute('CREATE UNIQUE INDEX temp.audit_native_event_owner ON audit_native_event_offsets(kind,owner)')
    cache.execute('''INSERT INTO temp.audit_stage_findings SELECT -1,a.kind,a.id,COALESCE(e.n,0)+
      row_number() OVER(PARTITION BY a.kind,a.id ORDER BY a.sequence)-1,0,5,a.sequence,19,0,
      'annotation','附加标注的原词或所属语言已变化',NULL,NULL,a.value,NULL,NULL,NULL,NULL
      FROM temp.audit_native_annotations a LEFT JOIN temp.audit_native_event_offsets e ON e.kind=a.kind AND e.owner=a.id''')
    cache.execute('DROP TABLE temp.audit_native_event_offsets')


def scope(reader, cache, q, token):
    path=Path(next(r[2] for r in reader.db.execute('PRAGMA database_list') if r[1]=='main')).resolve()
    cache.execute('ATTACH DATABASE ? AS audit_source',(path.as_uri()+'?mode=ro',))
    actual=cache.execute('SELECT identity,epoch,signature FROM audit_source.derived_change_state WHERE id=1').fetchone()
    if actual is None or tuple(actual)!=tuple(token[:3]):
        raise ValueError('检查来源已变化，请重新检查')
    cache.execute('PRAGMA audit_source.cache_size=-393216')
    # Owner identities and the full ordinary inputs are captured once. Scope
    # qualification after capture never visits the source word table again.
    cache.execute('''CREATE TEMP TABLE audit_bulk_eligible(n INTEGER PRIMARY KEY,kind TEXT,id TEXT,
      language_id TEXT,source TEXT,orphaned INTEGER,owner_key INTEGER,UNIQUE(kind,id))''')
    source=q.get('source','all');language=q.get('language','all')
    condition="s.kind IN ('corpus','independent')" if source=='all' else 's.kind=?'
    args=[] if source=='all' else [source]
    if language!='all':
        condition+=" AND COALESCE(NULLIF(s.language_id,''),t.language_id,x.language_id)=?";args.append(language)
    cache.execute('''INSERT INTO temp.audit_bulk_eligible(kind,id,language_id,source,orphaned)
      SELECT s.kind,s.owner_id,COALESCE(NULLIF(s.language_id,''),t.language_id,x.language_id),
        CASE WHEN s.kind='independent' THEN s.source END,CASE json_type(s.extra,'$.orphaned_morphology')
        WHEN 'array' THEN json_array_length(s.extra,'$.orphaned_morphology')>0
        WHEN 'object' THEN EXISTS(SELECT 1 FROM json_each(s.extra,'$.orphaned_morphology'))
        WHEN 'text' THEN json_extract(s.extra,'$.orphaned_morphology')<>''
        WHEN 'integer' THEN json_extract(s.extra,'$.orphaned_morphology')<>0
        WHEN 'real' THEN json_extract(s.extra,'$.orphaned_morphology')<>0
        WHEN 'true' THEN 1 ELSE 0 END
      FROM audit_source.sentence_text_rows s
      LEFT JOIN audit_source.entries e ON s.kind='corpus' AND e.id=s.owner_id
      LEFT JOIN audit_source.texts t ON t.id=e.text_id
      LEFT JOIN audit_source.dictionary_examples x ON s.kind='independent' AND x.id=s.owner_id
      WHERE '''+condition+''' AND ((s.kind='corpus' AND t.id IS NOT NULL) OR (s.kind='independent' AND x.id IS NOT NULL))
      AND json_valid(s.extra) AND NOT EXISTS(SELECT 1 FROM json_each(s.extra) e WHERE e.key='reduplications')
      AND NOT EXISTS(SELECT 1 FROM audit_source.gloss_bindings b JOIN audit_source.gloss_meanings m ON m.id=b.meaning_id
        WHERE b.owner_kind=s.kind AND b.owner_id=s.owner_id AND (b.source_binding_revision IS NOT b.revision
          OR b.mode='inherit' AND b.source_meaning_revision IS NOT m.revision))
      AND (s.kind<>'independent' OR NOT EXISTS(SELECT 1 FROM audit_source.independent_word_overrides v WHERE v.example_id=s.owner_id))''',args)
    cache.execute('''CREATE TEMP TABLE audit_bulk_words(input_owner INTEGER,position INTEGER,form TEXT,gloss TEXT,
      root INTEGER,present INTEGER,punctuation,punctuation_form,PRIMARY KEY(input_owner,position)) WITHOUT ROWID''')
    cache.execute('''INSERT INTO temp.audit_bulk_words SELECT s.n,w.position,w.form,w.gloss,
      p.source_id root,p.present&48 present,p.punctuation,p.punctuation_form
      FROM temp.audit_bulk_eligible s CROSS JOIN audit_source.sentence_word_rows w
        ON w.kind=s.kind AND w.owner_id=s.id LEFT JOIN audit_source.word_value_profiles p ON p.id=w.extra''')
    cache.execute('''DELETE FROM temp.audit_bulk_eligible WHERE n IN (
      SELECT input_owner FROM temp.audit_bulk_words GROUP BY input_owner
      HAVING max(instr(form,'~'))>0 OR min(position)<>0 OR max(position)+1<>count(*))''')
    cache.execute('''CREATE TEMP TABLE audit_bulk_selected(kind TEXT,id TEXT,owner_key INTEGER,
      PRIMARY KEY(kind,id)) WITHOUT ROWID''')
    cache.execute('INSERT INTO temp.audit_bulk_selected(kind,id) SELECT kind,id FROM temp.audit_bulk_eligible')
    reader.stage=cache
    reader.q=dict(q)


def write(reader,cache):
    from hashlib import sha256
    from collections import OrderedDict
    from corporium import grammar
    from corporium import grammar_native
    from corporium import word_values

    cache.execute('''CREATE TEMP TABLE audit_native_recipes(id INTEGER PRIMARY KEY,form TEXT,gloss TEXT,root INTEGER,
      present INTEGER,punctuation,punctuation_form,lexical INTEGER,review INTEGER,boundary INTEGER,pattern INTEGER,content INTEGER)''')
    cache.execute('''INSERT INTO temp.audit_native_recipes(form,gloss,root,present,punctuation,punctuation_form)
      SELECT DISTINCT w.form,w.gloss,w.root,w.present,w.punctuation,w.punctuation_form
      FROM temp.audit_bulk_words w JOIN temp.audit_bulk_eligible s ON s.n=w.input_owner''')
    if cache.execute('SELECT 1 FROM temp.audit_native_recipes WHERE present IS NULL LIMIT 1').fetchone():
        raise ValueError('词格的属性记录已不存在')
    analysis=grammar.AuditAnalysisCache();values=word_values.Values(reader.db);patterns=OrderedDict();pending=[];pattern_bytes=0
    for row in long_tasks.steps(cache.execute('SELECT id,form,gloss,root,present,punctuation,punctuation_form FROM temp.audit_native_recipes')):
        rid,form,gloss,root,present,punctuation,punctuation_form=row
        fields=values.audit_columns(present,(None,None,None,None,punctuation,punctuation_form),root)
        fact=grammar_native.word_fact(dict(fields,form=form,gloss=gloss),analysis)
        if fact is None:pending.append((None,0,0,None,rid))
        else:
            lexical,review,boundary,labels=fact
            pid=patterns.get(labels)
            if pid is None:
                digest=sha256(repr(labels).encode()).hexdigest()
                old=cache.execute('SELECT id FROM audit_patterns WHERE digest=?',(digest,)).fetchone()
                if old:
                    pid=old[0]
                    if tuple(r[0] for r in cache.execute('SELECT label FROM audit_labels WHERE pattern=? ORDER BY ordinal',(pid,)))!=labels:
                        raise ValueError('标注模式身份校验失败')
                else:
                    pid=cache.execute('INSERT INTO audit_patterns(digest) VALUES(?)',(digest,)).lastrowid
                    cache.executemany('INSERT INTO audit_labels VALUES(?,?,?)',((pid,i,label) for i,label in enumerate(labels)))
                cost=128+4*len(repr(labels))
                if cost<=8*1024**2:
                    if len(patterns)>=4096 or pattern_bytes+cost>8*1024**2:patterns.clear();pattern_bytes=0
                    patterns[labels]=pid;pattern_bytes+=cost
            pending.append((int(lexical),int(review),int(boundary),pid,rid))
        if len(pending)>=1000:
            cache.executemany('UPDATE temp.audit_native_recipes SET lexical=?,review=?,boundary=?,pattern=? WHERE id=?',pending);pending.clear()
    if pending:cache.executemany('UPDATE temp.audit_native_recipes SET lexical=?,review=?,boundary=?,pattern=? WHERE id=?',pending)
    cache.execute('CREATE INDEX temp.audit_native_recipe_key ON audit_native_recipes(form,gloss,root,present,punctuation,punctuation_form)')
    cache.execute('''INSERT OR IGNORE INTO audit_contents(form,gloss,pattern,lexical,review,boundary)
      SELECT DISTINCT form,gloss,pattern,lexical,review,boundary FROM temp.audit_native_recipes WHERE lexical IS NOT NULL''')
    cache.execute('''UPDATE temp.audit_native_recipes AS r SET content=(SELECT c.id FROM audit_contents c
      WHERE c.form=r.form AND c.gloss=r.gloss AND c.pattern=r.pattern AND c.lexical=r.lexical
        AND c.review=r.review AND c.boundary=r.boundary) WHERE lexical IS NOT NULL''')
    cache.execute('''UPDATE temp.audit_bulk_eligible AS s SET owner_key=(SELECT o.owner_key FROM audit_owners o WHERE o.kind=s.kind AND o.id=s.id)''')
    cache.execute('''INSERT INTO audit_word_rows(owner_key,word,content) SELECT s.owner_key,w.position+1,r.content
      FROM temp.audit_bulk_words w CROSS JOIN temp.audit_bulk_eligible s ON s.n=w.input_owner
      CROSS JOIN temp.audit_native_recipes r ON r.form=w.form AND r.gloss=w.gloss AND r.root=w.root
        AND r.present=w.present AND r.punctuation IS w.punctuation AND r.punctuation_form IS w.punctuation_form
      WHERE r.lexical IS NOT NULL ORDER BY s.owner_key,w.position''')
    cache.execute('''CREATE TEMP TABLE audit_native_offsets AS SELECT w.owner_key,count(*)+sum((c.review<>0)+c.boundary) n
      FROM audit_word_rows w JOIN audit_contents c ON c.id=w.content WHERE w.event IS NULL GROUP BY w.owner_key''')
    cache.execute('CREATE UNIQUE INDEX temp.audit_native_offset_owner ON audit_native_offsets(owner_key)')
    cache.execute('''CREATE TEMP TABLE audit_native_prefix AS SELECT o.owner_key,count(*) n FROM temp.audit_stage_findings f
      JOIN audit_owners o ON o.kind=f.kind AND o.id=f.owner WHERE f.mode=-1 AND f.phase=0 GROUP BY o.owner_key''')
    cache.execute('CREATE UNIQUE INDEX temp.audit_native_prefix_owner ON audit_native_prefix(owner_key)')
    cache.execute('''UPDATE audit_owners AS o SET word_prefix=COALESCE((SELECT n FROM temp.audit_native_prefix p WHERE p.owner_key=o.owner_key),0)''')
    number_words(cache,'''SELECT DISTINCT w.owner_key FROM audit_word_rows w JOIN audit_contents c ON c.id=w.content
      WHERE w.event IS NULL AND (c.review<>0 OR c.boundary<>0)''')
    cache.execute('''INSERT INTO audit_findings SELECT f.mode,f.kind,f.owner,
      f.event+CASE WHEN f.phase>0 THEN COALESCE(v.n,0) ELSE 0 END,f.ordinal,f.phase,f.sequence,f.present,f.bools,
      f.issue,f.message,f.word,f.word_number,f.form,f.gloss,f.token,f.canonical,f.body
      FROM temp.audit_stage_findings f JOIN audit_owners o ON o.kind=f.kind AND o.id=f.owner
      LEFT JOIN temp.audit_native_offsets v ON v.owner_key=o.owner_key''')
    for flag,issue,message,offset in (('review','pending','语素组合或中缀分析待核对','1+c.boundary'),('boundary','boundary','语素数量或连接符不一致','c.boundary')):
        cache.execute(f'''INSERT INTO audit_findings SELECT -1,o.kind,o.id,w.event-({offset}),0,0,0,63,0,
          ?,CASE WHEN c.{flag}=2 THEN '尚有语素未填写标注' ELSE ? END,w.word,w.number,c.form,c.gloss,NULL,NULL,NULL FROM audit_word_rows w
          JOIN audit_owners o ON o.owner_key=w.owner_key JOIN audit_contents c ON c.id=w.content
          WHERE c.{flag}<>0''',(issue,message))
    for table in ('audit_native_offsets','audit_native_prefix','audit_native_recipes','audit_bulk_words'):
        cache.execute('DROP TABLE temp.'+table)
