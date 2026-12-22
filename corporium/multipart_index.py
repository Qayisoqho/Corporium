"""Hybrid native matching: indexed atoms, ordered multipart spans for candidates."""
from collections import defaultdict
from contextlib import closing
from itertools import islice

from corporium import auto_match_sources as sources
from corporium import corpus
from corporium import dictionary_rows
from corporium import long_tasks
from corporium import multipart_forms
from corporium import sentence_rows
from corporium import gloss_inheritance


def catalog(db,lookups,tag_names):
    from corporium.lexicon import auto_definitions
    result=multipart_forms.Catalog()
    ids=[r[0] for r in db.execute('SELECT id FROM auto_match_multipart ORDER BY id')]
    for start in range(0,len(ids),200):
        records=dictionary_rows.targets(db,ids[start:start+200],prepare=False)
        for target in records.values():
            for gloss,parts,candidate in auto_definitions(target,lookups.get(target['language_id'],{}),tag_names):
                if parts:result.add(target['language_id'],gloss,parts,candidate,target['body'])
    return result


class Spans:
    def __init__(self,db,lid,text_id,word,catalog,gloss_key,*,owners=None):
        self.db=db;self.lid=lid;self.text_id=text_id;self.word=word;self.catalog=catalog;self.gloss_key=gloss_key
        self.analysis_cache=corpus.WordAnalysisCache();self.numbered=False
        self.owners=owners
        for sql in (
          'CREATE TEMP TABLE IF NOT EXISTS multipart_match_owners(kind INTEGER,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID',
          'CREATE TEMP TABLE IF NOT EXISTS multipart_match_first(lid TEXT,form TEXT,PRIMARY KEY(lid,form)) WITHOUT ROWID',
          'CREATE TEMP TABLE IF NOT EXISTS multipart_match_coverage(unit TEXT,position INTEGER,member TEXT,PRIMARY KEY(unit,position)) WITHOUT ROWID',
          'CREATE TEMP TABLE IF NOT EXISTS multipart_match_checked(kind INTEGER,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID',
          'CREATE TEMP TABLE IF NOT EXISTS multipart_match_numbers(id TEXT PRIMARY KEY,revision INTEGER,sentence_position INTEGER) WITHOUT ROWID'):
            db.execute(sql)
        for name in ('owners','first','coverage','checked','numbers'):db.execute('DELETE FROM temp.multipart_match_'+name)

    def selected(self):
        db=self.db
        if self.owners is not None:
            selected=defaultdict(set)
            for kind,owner in self.owners:selected[int(kind=='independent')].add(owner)
            return self.read(True,selected)
        db.executemany('INSERT OR IGNORE INTO temp.multipart_match_first VALUES(?,?)',((lang,form) for lang,gloss,form in self.catalog.first))
        db.execute('''INSERT OR IGNORE INTO temp.multipart_match_owners
          SELECT o.kind,a.owner_id FROM temp.multipart_match_first f
          CROSS JOIN auto_match_keys k ON k.lid=f.lid AND k.form_key=f.form
          CROSS JOIN auto_match_occurrences o INDEXED BY auto_match_occurrences_key ON o.key_id=k.id
          CROSS JOIN auto_match_owners a ON a.id=o.owner''')
        return self.read(True)

    def read(self,proposals,owners=None):
        db=self.db;groups=[];warnings=[]
        if self.text_id!='@independent':
            sql,args=sources.corpus_scope(self.lid,self.text_id)
            if owners is None:
                sql+=' AND e.id IN (SELECT id FROM temp.multipart_match_owners WHERE kind=0)'
                ordered=[r[0] for r in db.execute(sql+' ORDER BY t.id,e.position',args)]
            else:
                # Indexed atoms have already passed the snapshot's source scope.
                # Re-running the text-first scope for each small coverage batch
                # would repeatedly scan the entire language.
                ordered=list(owners.get(0,()))
            for start in range(0,len(ordered),200):
                for entry,body,units,_ in sources.corpus_batches(db,None,None,self.word,True,owners=ordered[start:start+200],links=True,inputs_only=True):
                    metadata={k:entry[k] for k in ('entry_revision','sentence_position','title')}
                    found,notes=multipart_forms.proposal_rows(db,'corpus',entry['id'],body,units,
                        self.catalog if proposals else multipart_forms.Catalog(),self.lid,self.gloss_key,metadata,
                        analysis_cache=self.analysis_cache)
                    groups.extend(found);warnings.extend(notes)
                    self.save(0,entry['id'],((u['id'],u['coverage']) for u in units if u.get('coverage')))
        if self.text_id in ('','@independent') and (owners is None or owners.get(1)):
            if not self.numbered:
                db.execute('''INSERT INTO temp.multipart_match_numbers SELECT id,revision,
                    row_number() OVER(ORDER BY rowid) FROM dictionary_examples WHERE language_id=?''',(self.lid,))
                self.numbered=True
            sql='SELECT * FROM temp.multipart_match_numbers WHERE '
            args=[]
            if owners is None:sql+='id IN (SELECT id FROM temp.multipart_match_owners WHERE kind=1)'
            else:
                ids=owners.get(1,())
                sql+='id IN ('+','.join('?' for _ in ids)+')';args.extend(ids)
            cursor=db.execute(sql+' ORDER BY sentence_position',args)
            while batch:=cursor.fetchmany(200):
                ids=[r['id'] for r in batch];bodies=sentence_rows.audit_inputs(db,'independent',ids,full_header=True)
                from corporium.independent_links import source_bodies
                source_bodies(db,bodies)
                for row in long_tasks.steps(batch):
                    rid=row['id'];body=bodies[rid]
                    if proposals:
                        found,notes=multipart_forms.proposal_rows(db,'independent',rid,body,[],self.catalog,
                            self.lid,self.gloss_key,dict(entry_revision=row['revision'],sentence_position=row['sentence_position'],title='独立例句库'),
                            analysis_cache=self.analysis_cache)
                        groups.extend(found);warnings.extend(notes)
                    else:body=corpus.analyze(body,cache=self.analysis_cache)
                    coverage=[]
                    for wi,w in enumerate(body['words']):
                        for unit,_ in sources.independent_slots(w):
                            key=unit['key']
                            if key!='@word':coverage.append((f'independent:{rid}:{wi}:{key}',
                                [f'independent:{rid}:{wi}:'+k for k in unit.get('members',[key])]))
                    self.save(1,rid,coverage)
        return groups,warnings

    def save(self,kind,owner,rows):
        self.db.executemany('INSERT OR REPLACE INTO temp.multipart_match_coverage VALUES(?,?,?)',
            ((unit,i,member) for unit,members in rows for i,member in enumerate(members)))
        self.db.execute('INSERT OR IGNORE INTO temp.multipart_match_checked VALUES(?,?)',(kind,owner))

    def corpus_coverage(self,ids):
        """Resolve ordinary atom coverage from its own typed word, once per batch.

        Changed inherited labels and sentence-level reduplication retain the
        complete renderer below. Every other atom needs only its parent word.
        """
        if not ids:return set()
        db=self.db;done=set();values=[];marks=','.join('?' for _ in ids)
        query=f'''WITH selected(id) AS (VALUES {','.join('(?)' for _ in ids)})
          SELECT u.id,u.entry_id,u.position,p.position word_position,w.form,w.gloss,v.search_id
          FROM selected k CROSS JOIN corpus_units u ON u.id=k.id AND u.kind='morpheme'
          CROSS JOIN corpus_units p ON p.id=u.parent_id AND p.kind='word'
          CROSS JOIN sentence_word_rows w ON w.kind='corpus' AND w.owner_id=u.entry_id AND w.position=p.position
          CROSS JOIN word_value_profiles v ON v.id=w.extra
          CROSS JOIN sentence_text_rows s ON s.kind='corpus' AND s.owner_id=u.entry_id
          WHERE instr(w.form,'~')=0
            AND (json_type(s.extra,'$.reduplications') IS NULL OR
              json_type(s.extra,'$.reduplications')='array' AND json_array_length(s.extra,'$.reduplications')=0)
            AND NOT EXISTS(SELECT 1 FROM gloss_bindings b JOIN gloss_meanings m ON m.id=b.meaning_id
              WHERE b.owner_kind='corpus' AND b.owner_id=u.entry_id AND b.word_id=p.id
                AND {gloss_inheritance.STALE_BINDING})'''
        with closing(db.execute(query,ids)) as rows:
            for row in long_tasks.steps(rows):
                word=self.word(row['form'],row['gloss'],row['search_id'])
                units=word.get('morphemes',())
                done.add(row['id'])
                if row['position']>=len(units):continue
                unit=units[row['position']]
                prefix=f"corpus:{row['entry_id']}:{row['word_position']}:"
                values.extend((row['id'],i,prefix+key) for i,key in enumerate(unit.get('members',[unit['key']])))
        db.executemany('INSERT OR REPLACE INTO temp.multipart_match_coverage VALUES(?,?,?)',values)
        return done

    def independent_coverage(self,items):
        """An ordinary atom needs its word, not every word in its sentence.

        Overrides, sentence reduplication and changed inherited labels keep the
        complete sentence path. Coverage still comes from the original parser.
        """
        if not items:return set()
        db=self.db;done=set();values=[];by_id={row['id']:row for row in items}
        query=f'''WITH selected(unit,owner,position) AS (VALUES {','.join('(?,?,?)' for _ in items)})
          SELECT k.unit,k.owner,k.position,w.form,w.gloss,p.search_id
          FROM selected k CROSS JOIN sentence_word_rows w
            ON w.kind='independent' AND w.owner_id=k.owner AND w.position=k.position
          CROSS JOIN word_value_profiles p ON p.id=w.extra
          CROSS JOIN sentence_text_rows s ON s.kind='independent' AND s.owner_id=k.owner
          WHERE instr(w.form,'~')=0
            AND (json_type(s.extra,'$.reduplications') IS NULL OR
              json_type(s.extra,'$.reduplications')='array' AND json_array_length(s.extra,'$.reduplications')=0)
            AND NOT EXISTS(SELECT 1 FROM independent_word_overrides o WHERE o.example_id=k.owner AND o.position=k.position)
            AND NOT EXISTS(SELECT 1 FROM gloss_bindings b JOIN gloss_meanings m ON m.id=b.meaning_id
              WHERE b.owner_kind='independent' AND b.owner_id=k.owner AND b.word_id=p.annotation_id
                AND {gloss_inheritance.STALE_BINDING})'''
        args=[value for row in items for value in (row['id'],row['entry_id'],row['position'])]
        for row in long_tasks.steps(db.execute(query,args)):
            word=self.word(row['form'],row['gloss'],row['search_id'])
            key=by_id[row['unit']]['segmentation_ref']['key']
            unit=next((unit for unit,_ in sources.independent_slots(word) if unit['key']==key),None)
            if unit is None:continue
            prefix=f"independent:{row['owner']}:{row['position']}:"
            values.extend((row['unit'],i,prefix+member) for i,member in enumerate(unit.get('members',[key])))
            done.add(row['unit'])
        db.executemany('INSERT OR REPLACE INTO temp.multipart_match_coverage VALUES(?,?,?)',values)
        return done

    def rows(self,indexed):
        iterator=iter(indexed)
        while batch:=list(islice(iterator,200)):
            done=self.corpus_coverage([r['id'] for r in batch if not isinstance(r,int) and
                r['kind']=='morpheme' and r.get('owner_kind')!='independent'])
            done.update(self.independent_coverage([r for r in batch if not isinstance(r,int) and
                r['kind']=='morpheme' and r.get('owner_kind')=='independent']))
            owners=defaultdict(set)
            for r in batch:
                if isinstance(r,int) or r['kind']!='morpheme':continue
                kind=int(r.get('owner_kind')=='independent')
                if r['id'] in done:continue
                if not self.db.execute('SELECT 1 FROM temp.multipart_match_checked WHERE kind=? AND id=?',(kind,r['entry_id'])).fetchone():
                    owners[kind].add(r['entry_id'])
            if owners:self.read(False,owners)
            ids=[r['id'] for r in batch if not isinstance(r,int) and r['kind']=='morpheme']
            coverage=defaultdict(list)
            if ids:
                for unit,_,member in self.db.execute('SELECT * FROM temp.multipart_match_coverage WHERE unit IN ('+','.join('?' for _ in ids)+') ORDER BY unit,position',ids):
                    coverage[unit].append(member)
            for r in long_tasks.steps(batch):
                if not isinstance(r,int) and r['id'] in coverage:r={**r,'coverage':coverage[r['id']]}
                yield r
