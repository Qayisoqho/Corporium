"""Bounded native audit inputs; occurrence identities never enter content keys.

Readers are confined to one pinned source transaction. Decorated sentences and
replaced effective words still use the canonical complete audit analysis.
"""
import time

from corporium import long_tasks
from corporium import word_values
from corporium import segmentation
from array import array
from collections import OrderedDict


TOKEN = object()
PLAIN_GUARD='<>[]#\\'


def word_fact(word, analysis):
    """Exact plain segment pairs, without allocating unit/fragment trees."""
    from corporium import corpus
    form=word['form'];gloss=word['gloss']
    groups=word.get('morph_groups',[])
    if (isinstance(form,str) and isinstance(gloss,str) and isinstance(groups,list) and not groups
            and 'display_gloss' not in word and word.get('kind')!='infix'
            and not any(c in form or c in gloss for c in PLAIN_GUARD)):
        cleaned_form=corpus.clean(form);cleaned_gloss=corpus.clean(gloss)
        if any(c in cleaned_form or c in cleaned_gloss for c in PLAIN_GUARD):return analysis.fact(word)
        if word.get('punctuation') and word.get('punctuation_form')==form and not gloss.strip():return None
        # The analyzer clears a stale punctuation flag before numbering. With
        # no markup, infixes or groups, the canonical splitter fully determines
        # simple unit labels. Every boundary must match, including empty parts
        # and legacy tilde handling. A mismatch is the splitter's first error:
        # with no groups/infixes its exact audit fact retains the raw gloss and
        # reports the existing boundary finding, without building warning trees.
        if any(c in cleaned_form or c in cleaned_gloss for c in segmentation.FORM_BOUNDARIES):
            tilde=not word.get('_legacy_tilde',False)
            forms=segmentation.split_parts(cleaned_form,tilde)
            labels=segmentation.split_parts(cleaned_gloss,tilde)
            if not segmentation.aligned(forms,labels):
                if segmentation.blank_gloss_row(word):
                    return (corpus.is_word(dict(form=form)),2,False,(gloss,))
                return (corpus.is_word(dict(form=form)),False,True,(gloss,))
            if len(forms)>1 and any(f[0].strip() and not g[0].strip() for f,g in zip(forms,labels)):
                return analysis.fact(word)
            # analyze_word orders fragment-free (empty form) units first,
            # then physical offsets; preserve that order for empty edge/inner
            # parts as well as ordinary nonempty morphemes.
            labels=tuple(g[0] for f,g in zip(forms,labels) if not f[0])+tuple(g[0] for f,g in zip(forms,labels) if f[0])
        else:labels=(cleaned_gloss,)
        return (corpus.is_word(dict(form=form)),False,False,labels)
    return analysis.fact(word)


class Cold:
    """Cold typed recipe expansion; structural rules remain canonical."""
    def __init__(self, db, q, *, full=True, cache=None, token=None):
        self.db=db;self.full=full;self.stage=db
        self.prior_cache=db.execute('PRAGMA cache_size').fetchone()[0]
        self.prior_temp_cache=db.execute('PRAGMA temp.cache_size').fetchone()[0]
        page_size=db.execute('PRAGMA main.page_size').fetchone()[0]
        prior_kib=-self.prior_cache if self.prior_cache<0 else self.prior_cache*page_size/1024
        # Measured native words plus occurrence profiles occupy 279 MiB on the
        # reused large project. Retain that bounded working set without
        # shrinking a larger caller cache, and restore it on every exit.
        if prior_kib<393216:db.execute('PRAGMA cache_size=-393216')
        db.execute('PRAGMA temp.cache_size=-131072')
        try:
            if cache is not None:
                from corporium import grammar_direct
                grammar_direct.scope(self,cache,q,token)
            else:self._scope(q)
        except BaseException:
            self.close();raise

    def close(self):
        if self.prior_cache is not None:
            self.db.execute('PRAGMA cache_size='+str(self.prior_cache));self.prior_cache=None
            self.db.execute('PRAGMA temp.cache_size='+str(self.prior_temp_cache))

    def _scope(self, q):
        db=self.db
        db.execute('CREATE TEMP TABLE IF NOT EXISTS audit_bulk_eligible(kind TEXT,id TEXT,language_id TEXT,source TEXT,orphaned INTEGER,PRIMARY KEY(kind,id)) WITHOUT ROWID')
        db.execute('DELETE FROM temp.audit_bulk_eligible')
        # Context-dependent inputs keep the complete original reader.
        source=q.get('source','all');language=q.get('language','all')
        scope="s.kind IN ('corpus','independent')" if source=='all' else 's.kind=?'
        args=[] if source=='all' else [source]
        if language!='all':
            scope+=" AND COALESCE(NULLIF(s.language_id,''),t.language_id,x.language_id)=?"
            args.append(language)
        db.execute("""INSERT INTO temp.audit_bulk_eligible
          SELECT s.kind,s.owner_id,COALESCE(NULLIF(s.language_id,''),t.language_id,x.language_id),
            CASE WHEN s.kind='independent' THEN s.source END,CASE json_type(s.extra,'$.orphaned_morphology')
            WHEN 'array' THEN json_array_length(s.extra,'$.orphaned_morphology')>0
            WHEN 'object' THEN EXISTS(SELECT 1 FROM json_each(s.extra,'$.orphaned_morphology'))
            WHEN 'text' THEN json_extract(s.extra,'$.orphaned_morphology')<>''
            WHEN 'integer' THEN json_extract(s.extra,'$.orphaned_morphology')<>0
            WHEN 'real' THEN json_extract(s.extra,'$.orphaned_morphology')<>0
            WHEN 'true' THEN 1 ELSE 0 END FROM sentence_text_rows s
          LEFT JOIN entries e ON s.kind='corpus' AND e.id=s.owner_id
          LEFT JOIN texts t ON t.id=e.text_id
          LEFT JOIN dictionary_examples x ON s.kind='independent' AND x.id=s.owner_id
          WHERE """+scope+""" AND ((s.kind='corpus' AND t.id IS NOT NULL) OR (s.kind='independent' AND x.id IS NOT NULL))
          AND json_valid(s.extra)
          AND NOT EXISTS(SELECT 1 FROM json_each(s.extra) e WHERE e.key='reduplications')
          AND NOT EXISTS(SELECT 1 FROM sentence_word_rows w WHERE w.kind=s.kind AND w.owner_id=s.owner_id
            GROUP BY w.kind,w.owner_id HAVING max(instr(w.form,'~'))>0 OR min(w.position)<>0 OR max(w.position)+1<>count(*))
          AND NOT EXISTS(SELECT 1 FROM gloss_bindings b JOIN gloss_meanings m ON m.id=b.meaning_id
            WHERE b.owner_kind=s.kind AND b.owner_id=s.owner_id AND
              (b.source_binding_revision IS NOT b.revision OR b.mode='inherit' AND b.source_meaning_revision IS NOT m.revision))
          AND (s.kind<>'independent' OR NOT EXISTS(SELECT 1 FROM independent_word_overrides v WHERE v.example_id=s.owner_id))""",args)
        db.execute('CREATE TEMP TABLE IF NOT EXISTS audit_bulk_selected(kind TEXT,id TEXT,owner_key INTEGER,PRIMARY KEY(kind,id)) WITHOUT ROWID')
        db.execute('DELETE FROM temp.audit_bulk_selected')
        if self.full:
            db.execute('INSERT INTO temp.audit_bulk_selected(kind,id) SELECT kind,id FROM temp.audit_bulk_eligible')

    def read(self, kind, ids):
        from corporium import sentence_rows
        marks=','.join('?' for _ in ids)
        result={};ordinary=[]
        cursor=self.stage.cursor();cursor.row_factory=None
        for owner,language,source,orphaned in cursor.execute('''SELECT id,language_id,source,orphaned
          FROM temp.audit_bulk_eligible WHERE kind=? AND id IN ('''+marks+')',(kind,*ids)):
            ordinary.append(owner)
            # These proved-current owners never enter the resolver again.
            # Their only consumed header extension is this exact truth value;
            # full fallback readers still preserve the complete original data.
            result[owner]=dict(orphaned_morphology=bool(orphaned),language_id=language,source=source,
                               ipa='',translation='',words=[],_audit_bulk_owner=TOKEN)
        ordinary=set(ordinary)
        special=[rid for rid in ids if rid not in ordinary]
        if special:result.update(sentence_rows.audit_inputs(self.db,kind,special))
        if ordinary and not self.full:
            self.db.executemany('INSERT INTO temp.audit_bulk_selected(kind,id) VALUES(?,?)',((kind,rid) for rid in ordinary))
        return result

    def uncertain(self, targets, owners):
        """Complete first-link findings, with bounded integer source staging."""
        return self._uncertain_sql(targets,owners) if owners else []

    def _uncertain_sql(self, targets, owners):
        # The authority's UUID primary key covers id->rowid. Resolve only actual
        # links there, then fetch owner columns by ascending integer rowid;
        # neither all unit UUIDs nor wide owner rows enter a Python hash map.
        self.db.execute('CREATE TEMP TABLE IF NOT EXISTS audit_uncertain_targets(id TEXT PRIMARY KEY) WITHOUT ROWID')
        self.db.execute('DELETE FROM temp.audit_uncertain_targets')
        self.db.executemany('INSERT INTO temp.audit_uncertain_targets VALUES(?)',((x,) for x in targets))
        self.db.execute('CREATE TEMP TABLE IF NOT EXISTS audit_uncertain_owners(id TEXT PRIMARY KEY) WITHOUT ROWID')
        self.db.execute('DELETE FROM temp.audit_uncertain_owners')
        self.db.executemany('INSERT INTO temp.audit_uncertain_owners VALUES(?)',((x,) for x in owners))
        if len(owners)<2000:
            return list(self.db.execute('SELECT u.entry_id,min(l.rowid) sequence FROM temp.audit_uncertain_owners s '
                    'CROSS JOIN corpus_units u ON u.entry_id=s.id CROSS JOIN lexical_links l ON l.unit_id=u.id '
                    'WHERE l.lexeme_id IN (SELECT id FROM temp.audit_uncertain_targets) GROUP BY u.entry_id ORDER BY sequence'))
        self.db.execute('CREATE TEMP TABLE IF NOT EXISTS audit_uncertain_units(unit INTEGER PRIMARY KEY,sequence INTEGER)')
        self.db.execute('DELETE FROM temp.audit_uncertain_units')
        # lexical_links.unit_id is UNIQUE, so this integer projection retains
        # its one exact original row sequence without an extra GROUP BY.
        self.db.execute('''INSERT INTO temp.audit_uncertain_units SELECT u.rowid,l.rowid FROM lexical_links l
          CROSS JOIN corpus_units u ON u.id=l.unit_id WHERE l.lexeme_id IN (SELECT id FROM temp.audit_uncertain_targets)
          ORDER BY u.rowid''')
        return list(self.db.execute('''SELECT g.entry_id,g.sequence FROM (
          SELECT u.entry_id,min(n.sequence) sequence FROM temp.audit_uncertain_units n
          CROSS JOIN corpus_units u ON u.rowid=n.unit GROUP BY u.entry_id) g
          CROSS JOIN temp.audit_uncertain_owners o ON o.id=g.entry_id ORDER BY g.sequence'''))

    def prepare_refs(self, kind, bodies):
        """Run the original reference review on fully analyzed referenced cells.

        Without reduplication, references cannot alter word analysis. Whole
        sentence relationships still pass through the canonical collector.
        """
        if kind!='independent':return
        from corporium import grammar, segmentation
        wanted={};morph_slots=set()
        for owner,body in bodies.items():
            if body.get('_audit_bulk_owner') is not TOKEN:continue
            positions={t['segmentation_ref']['word'] for t in body.get('targets',()) if t.get('segmentation_ref')}
            morph_slots.update((owner,t['segmentation_ref']['word']) for t in body.get('targets',())
                               if t.get('segmentation_ref') and t['segmentation_ref']['key']!='@word')
            if positions:wanted[owner]=positions
        if not wanted:return
        self.db.execute('CREATE TEMP TABLE IF NOT EXISTS audit_ref_slots(owner TEXT,position INTEGER,PRIMARY KEY(owner,position)) WITHOUT ROWID')
        self.db.execute('DELETE FROM temp.audit_ref_slots')
        self.db.executemany('INSERT OR IGNORE INTO temp.audit_ref_slots VALUES(?,?)',((owner,pos) for owner,positions in wanted.items() for pos in positions))
        slots={};analysis=grammar.AuditAnalysisCache();reader=word_values.Values(self.db)
        for row in self.db.execute("""SELECT w.owner_id,w.position,w.form,w.gloss,p.present,p.form_kind,p.gloss_kind,p.punctuation,p.punctuation_form,p.source_id
          FROM temp.audit_ref_slots r CROSS JOIN sentence_word_rows w ON w.kind='independent' AND w.owner_id=r.owner AND w.position=r.position
          LEFT JOIN word_value_profiles p ON p.id=w.extra"""):
            owner,pos,form,gloss,present,*columns,root=row
            if present is None:raise ValueError('词格的属性记录已不存在')
            word=dict(form=form,gloss=gloss)
            if (owner,pos) in morph_slots:
                word.update(reader.audit_columns(present&~3,(None,None,*columns),root))
                word.update(analysis.details(word,analysis.key(word))[0])
            slots[owner,pos]=word
        counts=dict(self.db.execute("SELECT owner_id,count(*) FROM sentence_word_rows WHERE kind='independent' AND owner_id IN ("+','.join('?' for _ in wanted)+') GROUP BY owner_id',list(wanted)))
        class Words:
            def __init__(self, owner):self.owner=owner
            def __len__(self):return counts.get(self.owner,0)
            def __getitem__(self,pos):
                if not isinstance(pos,int):raise TypeError('例句词格索引必须是整数')
                return slots[self.owner,pos]
        for owner in wanted:
            segmentation.decorate_refs(dict(bodies[owner],words=Words(owner)))

    def write(self, cache, *, store=None):
        if self.stage is cache:
            from corporium import grammar_direct
            return grammar_direct.write(self,cache)
        from corporium import grammar
        from hashlib import sha256
        self.timings={};started=time.perf_counter()
        def mark(name):
            nonlocal started
            now=time.perf_counter();self.timings[name]=now-started;started=now
        self.db.executemany('UPDATE temp.audit_bulk_selected SET owner_key=? WHERE kind=? AND id=?',
                           (tuple(r) for r in cache.execute('SELECT owner_key,kind,id FROM audit_owners')))
        for table in ('audit_bulk_words','audit_bulk_recipes'):
            self.db.execute('DROP TABLE IF EXISTS temp.'+table)
        query="""SELECT s.owner_key,w.position,w.form,w.gloss,p.source_id root,p.present&48 present,p.punctuation,p.punctuation_form
          FROM temp.audit_bulk_selected s CROSS JOIN sentence_word_rows w ON w.kind=s.kind AND w.owner_id=s.id
          LEFT JOIN word_value_profiles p ON p.id=w.extra"""
        self.db.execute('CREATE TEMP TABLE audit_bulk_words AS '+query)
        if self.db.execute('SELECT 1 FROM temp.audit_bulk_words WHERE present IS NULL LIMIT 1').fetchone():
            raise ValueError('词格的属性记录已不存在')
        mark('source_stage')
        self.db.execute('''CREATE TEMP TABLE audit_bulk_recipes AS SELECT DISTINCT form,gloss,root,
          present,punctuation,punctuation_form FROM temp.audit_bulk_words''')
        self.db.execute('CREATE INDEX temp.audit_bulk_recipe_key ON audit_bulk_recipes(form,gloss,root,present,punctuation,punctuation_form)')
        cache.execute('''CREATE TEMP TABLE audit_native_recipes(id INTEGER PRIMARY KEY,form TEXT,gloss TEXT,root INTEGER,
          present INTEGER,punctuation,punctuation_form,lexical INTEGER,review INTEGER,boundary INTEGER,pattern INTEGER,content INTEGER)''')
        cursor=self.db.cursor();cursor.row_factory=None
        rows=cursor.execute('SELECT rowid,* FROM temp.audit_bulk_recipes')
        while batch:=rows.fetchmany(2000):
            long_tasks.checkpoint()
            cache.executemany('INSERT INTO temp.audit_native_recipes(id,form,gloss,root,present,punctuation,punctuation_form) VALUES(?,?,?,?,?,?,?)',batch)
        mark('distinct_recipes')
        analysis=grammar.AuditAnalysisCache();reader=word_values.Values(self.db);patterns={};pattern_bytes=0;pending=[]
        for row in long_tasks.steps(cache.execute('SELECT id,form,gloss,root,present,punctuation,punctuation_form FROM temp.audit_native_recipes')):
            rid,form,gloss,root,present,punctuation,punctuation_form=row
            fields=reader.audit_columns(present,(None,None,None,None,punctuation,punctuation_form),root)
            fact=word_fact(dict(fields,form=form,gloss=gloss),analysis)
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
                cache.executemany('UPDATE temp.audit_native_recipes SET lexical=?,review=?,boundary=?,pattern=? WHERE rowid=?',pending);pending.clear()
        if pending:cache.executemany('UPDATE temp.audit_native_recipes SET lexical=?,review=?,boundary=?,pattern=? WHERE rowid=?',pending)
        mark('analyze_recipes')
        cache.execute('INSERT INTO audit_input_recipes SELECT rowid,form,gloss,root,present,punctuation,punctuation_form FROM temp.audit_native_recipes')
        cache.execute('INSERT OR IGNORE INTO audit_contents(form,gloss,pattern) SELECT DISTINCT form,gloss,pattern FROM temp.audit_native_recipes WHERE lexical IS NOT NULL')
        cache.execute('''UPDATE temp.audit_native_recipes AS r SET content=(SELECT c.id FROM audit_contents c
          WHERE c.form=r.form AND c.gloss=r.gloss AND c.pattern=r.pattern) WHERE lexical IS NOT NULL''')
        mark('intern_contents')
        self.db.execute('ALTER TABLE temp.audit_bulk_recipes ADD COLUMN included INTEGER DEFAULT 1')
        self.db.executemany('UPDATE temp.audit_bulk_recipes SET included=0 WHERE rowid=?',
                           (tuple(r) for r in cache.execute('SELECT id FROM temp.audit_native_recipes WHERE lexical IS NULL')))
        rows=cursor.execute('''SELECT w.owner_key,w.position+1,r.rowid FROM temp.audit_bulk_words w JOIN temp.audit_bulk_recipes r
          ON r.form=w.form AND r.gloss=w.gloss AND r.root=w.root AND r.present=w.present
            AND r.punctuation IS w.punctuation AND r.punctuation_form IS w.punctuation_form
          WHERE r.included=1 ORDER BY w.owner_key,w.position''')
        mark('integer_slots')
        from itertools import groupby
        bases=dict(cache.execute('SELECT o.owner_key,count(*) FROM temp.audit_stage_findings f JOIN audit_owners o ON o.kind=f.kind AND o.id=f.owner\n          WHERE f.mode=-1 AND f.phase=0 GROUP BY o.owner_key'))
        cache.execute('CREATE TEMP TABLE audit_native_offsets(owner_key INTEGER PRIMARY KEY,n INTEGER)')
        output_cursor=cache.cursor();output_cursor.row_factory=None
        recipes=OrderedDict((r[0],r[1:]) for r in output_cursor.execute('SELECT rowid,content,lexical,review,boundary FROM temp.audit_native_recipes WHERE lexical IS NOT NULL LIMIT 65536'))
        output_get=recipes.get
        def recipe_fact(recipe):
            found=cache.execute('SELECT content,lexical,review,boundary FROM temp.audit_native_recipes WHERE rowid=?',(recipe,)).fetchone()
            if found is None:raise ValueError('语法分析输入已不存在')
            value=tuple(found)
            if len(recipes)>=65536:recipes.popitem(last=False)
            recipes[recipe]=value;return value
        refs=[];offsets=[];memo=OrderedDict();memo_bytes=0
        def flush():
            store.flush()
            if refs:cache.executemany('INSERT INTO audit_owner_wordsets VALUES(?,?,?)',refs);refs.clear()
            if offsets:cache.executemany('INSERT INTO temp.audit_native_offsets VALUES(?,?)',offsets);offsets.clear()
        for key,values in groupby(rows,lambda r:r[0]):
            long_tasks.checkpoint();raw=array('q')
            for ordinal,(_,word,recipe) in enumerate(values):
                if ordinal%256==0:long_tasks.checkpoint()
                raw.append(word);raw.append(recipe)
            # Every recipe was analyzed in this pinned source snapshot. The
            # exact input-ID/physical-position sequence determines all relative
            # word events, so repeated owners need no expanded event tuples.
            frame=raw.tobytes()
            saved=memo.get(frame)
            if saved is None:
                words=[];event=number=0
                for i in range(0,len(raw),2):
                    word,recipe=raw[i],raw[i+1]
                    saved_output=output_get(recipe)
                    content,lexical,review,boundary=(saved_output if saved_output is not None else recipe_fact(recipe))
                    number+=lexical;event+=bool(review)+boundary
                    words.append((event,word,number if lexical else None,content,review,boundary,recipe));event+=1
                ws=store.intern(words,_raw_frame=frame);cost=192+len(frame)
                if cost<=32*1024**2:
                    while memo and (memo_bytes+cost>32*1024**2 or len(memo)>=65536):memo_bytes-=memo.popitem(last=False)[1][2]
                    memo[frame]=(ws,event,cost);memo_bytes+=cost
            else:
                ws,event,_=saved;memo.move_to_end(frame)
            refs.append((key,ws,bases.get(key,0)));offsets.append((key,event))
            if len(refs)>=400:flush()
        flush()
        self.db.execute('DROP TABLE temp.audit_bulk_words')
        self.db.execute('DROP TABLE temp.audit_bulk_recipes')
        mark('intern_wordsets')
        # Relationship events follow the word events; their physical rows are
        # published once, after the complete sequence offset is known.
        cache.execute('INSERT INTO audit_findings SELECT f.mode,f.kind,f.owner,\n          f.event+CASE WHEN f.phase>0 THEN COALESCE(v.n,0) ELSE 0 END,f.ordinal,f.phase,f.sequence,f.present,f.bools,\n          f.issue,f.message,f.word,f.word_number,f.form,f.gloss,f.token,f.canonical,f.body\n          FROM temp.audit_stage_findings f JOIN audit_owners o ON o.kind=f.kind AND o.id=f.owner\n          LEFT JOIN temp.audit_native_offsets v ON v.owner_key=o.owner_key')
        for flag,issue,message,offset in (('review','pending','语素组合或中缀分析待核对','1+w.boundary'),('boundary','boundary','语素数量或连接符不一致','w.boundary')):
            cache.execute(f"""INSERT INTO audit_findings SELECT -1,o.kind,o.id,w.event+a.event_offset-({offset}),0,0,0,63,0,?,CASE WHEN w.{flag}=2 THEN '尚有语素未填写标注' ELSE ? END,w.word,w.number,c.form,c.gloss,NULL,NULL,NULL
              FROM temp.audit_native_offsets n JOIN audit_owner_wordsets a ON a.owner_key=n.owner_key
              JOIN audit_set_words w ON w.wordset=a.wordset JOIN audit_owners o ON o.owner_key=a.owner_key
              JOIN audit_contents c ON c.id=w.content WHERE w.{flag}<>0""",(issue,message))
        for table in ('audit_native_recipes','audit_native_offsets'):
            cache.execute('DROP TABLE temp.'+table)
        mark('findings_and_cleanup')
