from corporium import long_tasks
from corporium import corpus
"""Stable corpus units and an evidence-linked lexicon with sense-scoped gloss updates."""
from corporium import link_review
from corporium import morpheme_registry
from corporium import synonyms
import json
import uuid
import hashlib
from collections import Counter
import re
from copy import deepcopy
import unicodedata
from corporium import font_catalog
from corporium import dictionary_data
from corporium import annotations
from corporium import grammar
from corporium import homonyms
from corporium import morphology
from corporium import categories
from corporium import dictionary_organization
from corporium import dictionary_search
from corporium import entry_dates
from corporium import example_numbering
from corporium import gloss_inheritance
from corporium import paradigms
from corporium import sense_gloss
from corporium import independent_links
from corporium import record_sources
from collections import Counter,defaultdict,OrderedDict
from contextvars import ContextVar
from corporium.corpus import analyze, boundary_count, clean, gloss_relations

TABLES = ('corpus_units','lexemes','lexical_links')+dictionary_data.TABLES+annotations.TABLES+grammar.TABLES+morphology.TABLES+categories.TABLES+dictionary_organization.TABLES+morpheme_registry.TABLES+synonyms.TABLES+link_review.TABLES
LEXEME_CREATE_TABLES = ('lexemes','morphemes','morpheme_components','category_classes','gloss_meanings','gloss_bindings')
TAG_TYPES = ('register','region','period','generation','domain','other')
ORTHOGRAPHY_FONTS = ('Junicode','IPAPANNEW','SimSun','KaiTi','Microsoft YaHei','serif','sans-serif')
synced_entries = ContextVar('synced_entries', default=None)


def initialize(db):
    link_review.initialize(db)
    synonyms.initialize(db)
    morpheme_registry.initialize(db)
    dictionary_organization.initialize(db)
    dictionary_data.initialize(db)
    example_numbering.initialize(db)
    annotations.initialize(db)
    grammar.initialize(db)
    morphology.initialize(db)
    if independent_links.needed(db):
        for r in db.execute("SELECT id,body FROM dictionary_examples e WHERE EXISTS (SELECT 1 FROM json_each(e.body,'$.words') w WHERE COALESCE(w.value->>'$.annotation_id','')='')"):
            b=json.loads(r['body'])
            annotations.independent_ids({},b)
            db.execute('UPDATE dictionary_examples SET body=? WHERE id=?',(json.dumps(b,ensure_ascii=False),r['id']))
    db.executescript('''
    CREATE TABLE IF NOT EXISTS corpus_units(id TEXT PRIMARY KEY,entry_id TEXT NOT NULL,kind TEXT NOT NULL,parent_id TEXT,position INTEGER NOT NULL,form TEXT NOT NULL,gloss TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1,revision INTEGER NOT NULL DEFAULT 1);
    CREATE INDEX IF NOT EXISTS units_entry ON corpus_units(entry_id,active,kind,position);
    CREATE INDEX IF NOT EXISTS units_parent ON corpus_units(parent_id,active,position);
    CREATE TABLE IF NOT EXISTS lexemes(id TEXT PRIMARY KEY,language_id TEXT NOT NULL,headword TEXT NOT NULL,body TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 1);
    CREATE INDEX IF NOT EXISTS lexemes_language ON lexemes(language_id,headword);
    CREATE TABLE IF NOT EXISTS lexical_links(id TEXT PRIMARY KEY,unit_id TEXT NOT NULL UNIQUE,lexeme_id TEXT NOT NULL,usage_id TEXT,sense_id TEXT,notes TEXT NOT NULL DEFAULT '',language_id TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 1);
    CREATE INDEX IF NOT EXISTS links_lexeme ON lexical_links(lexeme_id);
    ''')
    from corporium import dictionary_targets
    dictionary_targets.initialize(db)
    categories.initialize(db,repair=not record_sources.native(db))
    # Only old/unindexed sentences need migration; never rewrite their original body.
    for row in db.execute('SELECT id FROM entries WHERE id NOT IN (SELECT entry_id FROM corpus_units)').fetchall():
        sync_entry(db,row['id'])
    # Rebuild changed separator analyses, preserving slot IDs and existing evidence.
    if db.execute('PRAGMA user_version').fetchone()[0]<3:
        for row in db.execute('SELECT id FROM entries').fetchall():
            sync_entry(db,row['id'])
        db.execute('PRAGMA user_version=3')

    if db.execute('PRAGMA user_version').fetchone()[0]<4:
        for row in db.execute("SELECT id FROM entries_documents WHERE body LIKE '%~%'").fetchall():
            sync_entry(db,row['id'])
        db.execute('PRAGMA user_version=4')

def match_units(old, specs):
    """Conservative identity matching. Ambiguous changed repetitions get new IDs."""
    signature=lambda x:(x['form'],x['gloss'])
    if [signature(x) for x in old]==[signature(x) for x in specs]:
        return [r['id'] for r in old]
    old_forms=Counter(x['form'] for x in old);new_forms=Counter(x['form'] for x in specs)
    old_pairs=Counter(signature(x) for x in old);new_pairs=Counter(signature(x) for x in specs)
    by_form={x['form']:x['id'] for x in old};by_pair={signature(x):x['id'] for x in old}
    result=[]
    for x in specs:
        if old_forms[x['form']]==new_forms[x['form']]==1: result.append(by_form[x['form']])
        elif old_pairs[signature(x)]==new_pairs[signature(x)]==1: result.append(by_pair[signature(x)])
        else: result.append(str(uuid.uuid4()))
    return result


def match_words(old,words):
    """Full/Tab edits have no slot IDs. Only restore a unique surface match."""
    ids=match_units(old,words)
    if not old or (len(old)==len(words) and all(a['form']==b['form'] for a,b in zip(old,words))):return ids
    from corporium.segmentation import surface
    before=[surface(x['form']) for x in old];after=[surface(x['form']) for x in words]
    left=Counter(before);right=Counter(after);used=set(ids)
    known={s:x['id'] for s,x in zip(before,old)}
    for n,s in enumerate(after):
        if s and left[s]==right[s]==1 and known[s] not in used:ids[n]=known[s]
    return ids


def prepare_sync(db,entry_ids,word_positions=None):
    """Bounded prefetch for an internal dictionary sync in one write transaction."""
    marks=','.join('?' for _ in entry_ids);result={eid:([],{}) for eid in entry_ids}
    units=db.execute('SELECT * FROM corpus_units WHERE entry_id IN ('+marks+') AND active=1 ORDER BY entry_id,position',entry_ids)
    if word_positions is not None:
        # Keep all word identities, fetching segment snapshots only for the
        # selected slots. The unit scan stays on the native entry index.
        rows=list(units)
        parents={r['id']:r['position'] for r in rows if r['kind']=='word'}
        units=(r for r in rows if r['kind']=='word' or parents.get(r['parent_id']) in word_positions[r['entry_id']])
    owners={}
    for row in units:
        result[row['entry_id']][0].append(dict(row))
        if row['kind']=='morpheme':owners[row['id']]=row['entry_id']
    mids=list(owners)
    for start in range(0,len(mids),400):
        batch=mids[start:start+400]
        for row in db.execute('SELECT id,body FROM unit_segments WHERE id IN ('+','.join('?' for _ in batch)+')',batch):
            result[owners[row['id']]][1][row['id']]=row['body']
    return result


def sync_entry(db,eid,word_ids=None,morph_ids=None,preserve_complex=False,analyzed_body=None,preserve_slots=False,word_positions=None,stored_body=None,unit_state=None,source=None,sentence_edit=None):
    from corporium import sentence_rows
    if source is None:source=sentence_rows.one(db,'corpus',eid)
    if unit_state is None:
        old=[dict(r) for r in db.execute('SELECT * FROM corpus_units WHERE entry_id=? AND active=1 ORDER BY position',(eid,))]
        previous_segments={r['id']:r['body'] for r in db.execute('SELECT s.id,s.body FROM unit_segments s JOIN corpus_units u ON u.id=s.id WHERE u.entry_id=?',(eid,))}
    else:old,previous_segments=unit_state
    # Explicit slot correspondence needs no label-based identity matching.
    # During reconciliation the bindings may already describe the new source;
    # applying them to the transaction's old sentence would mix two snapshots.
    if not preserve_slots:old=gloss_inheritance.previous_units(db,eid,old)
    # A synchronous meaning/form update has just analyzed and saved this exact
    # body. Reuse it only while the stored snapshot still matches.
    if source is not None and analyzed_body is not None and record_sources.same_body(
            stored_body if stored_body is not None else analyzed_body,source):
        words=analyzed_body['words']
    else:words=analyze(record_sources.object_value(source))['words'] if source is not None else []
    children=defaultdict(list)
    for unit in old:
        if unit['kind']=='morpheme':children[unit['parent_id']].append(unit)
    if preserve_slots:
        slots=[r for r in old if r['kind']=='word']
        if len(slots)!=len(words):raise ValueError('词格数量已变化，请重新核对关联后保存')
        word_ids=[r['id'] for r in slots]
        morph_ids={r['id']:[m['id'] for m in children[r['id']]] for r in slots}
        if any(len(morph_ids[r['id']])!=len(w['morphemes']) for i,(r,w) in enumerate(zip(slots,words)) if word_positions is None or i in word_positions):
            raise ValueError('语素数量已变化，请重新核对关联后保存')
    old_words={r['id']:r for r in old if r['kind']=='word'}
    ids=word_ids if word_ids is not None else match_words(list(old_words.values()),words)
    targets=[];segment_data={}
    for n,(word,uid) in enumerate(zip(words,ids)):
        # Internal boundary-preserving dictionary sync knows exactly which
        # words changed. Leave every other saved unit/snapshot intact.
        if preserve_slots and word_positions is not None and n not in word_positions:continue
        targets.append(dict(id=uid,entry_id=eid,kind='word',parent_id=None,position=n,form=word['form'],gloss=word['gloss']))
        morphs=word['morphemes']
        old_morphs=children[uid]
        mids=(morph_ids or {}).get(uid) or match_units(old_morphs,morphs)
        reprojected=set()
        before_form=old_words.get(uid,{}).get('form')
        if (sentence_edit is not None and before_form==word['form'] and not (morph_ids or {}).get(uid)
                and len(old_morphs)==len(morphs) and any(a['id']!=b for a,b in zip(old_morphs,mids))):
            # An annotation-only change to a repeated form must not swap the
            # two links just because the associated labels were edited.
            def same_position(row,unit):
                saved=json.loads(previous_segments.get(row['id']) or 'null')
                return (saved and saved.get('snapshot',{}).get('form')==before_form
                        and all(saved.get(k)==unit.get(k) for k in ('key','kind','fragments','members')))
            if all(same_position(a,b) for a,b in zip(old_morphs,morphs)):
                mids=[m['id'] for m in old_morphs]
        if old_morphs and before_form!=word['form'] and not (morph_ids or {}).get(uid):
            from corporium import segmentation
            if segmentation.surface(before_form)==segmentation.surface(word['form']):
                # In a pure resegmentation, matching by form alone can transfer
                # an old link to a different occurrence of the same string.
                positions={}
                for old_unit in old_morphs:
                    prior=json.loads(previous_segments.get(old_unit['id']) or 'null')
                    if not prior or prior.get('snapshot',{}).get('form')!=before_form:continue
                    pos=segmentation.fragment_position(before_form,prior['fragments'])
                    if pos:positions[(pos,prior['kind'],prior.get('group_id'))]=old_unit['id']
                mids=[]
                for m in morphs:
                    pos=segmentation.fragment_position(word['form'],m['fragments'])
                    mid=positions.pop((pos,m['kind'],m.get('group_id')),None)
                    if mid:reprojected.add(mid)
                    mids.append(mid or str(uuid.uuid4()))
        if re.search(r'#(?:sup|super)\[',word['form']+word['gloss']):
            from corporium import segmentation
            snapshot={k:word[k] for k in ('form','gloss')}
            for old_unit in old_morphs:
                previous=json.loads(previous_segments.get(old_unit['id'],'null') or 'null')
                if not previous or previous.get('snapshot')!=snapshot:continue
                for j,m in enumerate(morphs):
                    if segmentation.script_reprojection(previous,m):mids[j]=old_unit['id'];reprojected.add(old_unit['id']);break
        for j,(m,mid) in enumerate(zip(morphs,mids)):
            snapshot={k:word[k] for k in ('form','gloss')}
            previous_segment=previous_segments.get(mid)
            if previous_segment and mid not in reprojected and not (preserve_complex and uid in (morph_ids or {})):
                previous_segment=json.loads(previous_segment)
                # Live dictionary glosses can differ from the saved segment's
                # label without changing its identity, including on a notes-only
                # save. Keep the structural checks for genuinely changed units.
                if (m.get('kind')!='simple' or previous_segment.get('kind')!='simple') and (previous_segment.get('key')!=m.get('key') or previous_segment.get('snapshot',{}).get('form')!=snapshot['form'] or previous_segment.get('fragments')!=m.get('fragments') or previous_segment.get('kind')!=m.get('kind')):mid=str(uuid.uuid4())
            segment_data[mid]={**m,'snapshot':snapshot}
            targets.append(dict(id=mid,entry_id=eid,kind='morpheme',parent_id=uid,position=j,form=m['form'],gloss=m['gloss']))
    live={x['id'] for x in targets}
    if preserve_slots and word_positions is not None:live.update(r['id'] for r in old)
    if sentence_edit is not None and sentence_edit.get('id')==eid:
        # Use pre-edit slot identities, including when slots moved. Check for
        # actual links only on retired components of a resegmented word.
        from corporium import segmentation
        removed={}
        for n,(word,uid) in enumerate(zip(words,ids)):
            if uid not in old_words or not children[uid]:continue
            gone=[m for m in children[uid] if m['id'] not in live]
            if gone and segmentation.boundary_changed(old_words[uid],word):
                for m in gone:removed[m['id']]=(n,m['form'])
        if removed:
            losses=[[link,removed[mid][0],rev,removed[mid][1]] for link,rev,mid in db.execute(
                '''SELECT l.id,l.revision,l.unit_id FROM corpus_units u JOIN lexical_links l ON l.unit_id=u.id
                   WHERE u.entry_id=? AND u.active=1 ORDER BY l.id''',(eid,)) if mid in removed]
            segmentation.confirm_removals(sentence_edit,losses)
    for r in old:
        if r['id'] not in live: db.execute('UPDATE corpus_units SET active=0,revision=revision+1 WHERE id=?',(r['id'],))
    previous={x['id']:x for x in old}
    for x in targets:
        before=previous.get(x['id'])
        if before and all(before[k]==v for k,v in x.items()): continue
        db.execute('INSERT INTO corpus_units(id,entry_id,kind,parent_id,position,form,gloss) VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET parent_id=excluded.parent_id,position=excluded.position,form=excluded.form,gloss=excluded.gloss,active=1,revision=corpus_units.revision+1',tuple(x.values()))
    for uid,data in segment_data.items():
        encoded=json.dumps(data,ensure_ascii=False)
        if previous_segments.get(uid)==encoded:continue
        db.execute('INSERT INTO unit_segments VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body WHERE body<>excluded.body',(uid,encoded))
    if synced_entries.get() is not None:synced_entries.get()[eid]=source


def sync_changes(db, changes,sentence_edit=None):
    for (table,_),(before,after) in long_tasks.steps(list(changes.items())):
        if table!='entries':continue
        eid=(after or before)['id']
        synced=synced_entries.get() or {}
        if eid in synced and record_sources.same_body(synced[eid],after['body'] if after else None):continue
        # Metadata, sentence text and ordering do not change word/morpheme identities.
        if before and after and (record_sources.same_body(before['body'],after['body']) or
                record_sources.body(before,mutable=False)['words']==record_sources.body(after,mutable=False)['words']):continue
        sync_entry(db,eid,sentence_edit=sentence_edit)


def cleanup_retired_links(db,changes):
    """Remove edges to retired units of edited/deleted sentences in this journal."""
    entries=[before['id'] for (table,_),(before,after) in changes.items() if table=='entries' and before is not None]
    for start in range(0,len(entries),400):
        batch=entries[start:start+400]
        ids=[(r[0],) for r in db.execute('SELECT l.id FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id WHERE u.active=0 AND u.entry_id IN ('+','.join('?' for _ in batch)+')',batch)]
        for table in ('component_links','lexical_reviews','morphology_analyses','lexical_links'):
            db.executemany('DELETE FROM '+table+' WHERE id=?',ids)


def association_removals_only(changes):
    """Prove only edges were removed, before derived gloss freezing.

    New/restored links (including undo) still take full reference validation.
    """
    pending=[]
    removed=set()
    changed=False
    for (table,_),(before,after) in changes.items():
        if before==after:continue
        changed=True
        if table in ('lexical_links','morphology_analyses','component_links','lexical_reviews','lexical_link_features'):
            if not before or after is not None:return False
            if table=='lexical_links':removed.add(before['id'])
            else:pending.append(before['link_id'] if table=='lexical_link_features' else before['id'])
        elif table=='independent_links':
            if not before or after is not None:return False
        elif table in independent_links.TABLES or table in gloss_inheritance.TABLES:
            continue
        elif table=='dictionary_examples' and before and after:
            if independent_links.revision_only(before,after):continue
            if {k:v for k,v in before.items() if k not in ('body','revision')}!={k:v for k,v in after.items() if k not in ('body','revision')}:return False
            a=record_sources.body(before);b=record_sources.body(after)
            old=a.pop('targets',[]);new=b.pop('targets',[])
            if a!=b or len(new)>=len(old):return False
            remaining=iter(old)
            if not all(any(item==candidate for candidate in remaining) for item in new):return False
        else:return False
    return changed and all(key in removed for key in pending)


def validate_changes(db,changes,association_removals=False):
    changed=[(t,a,b) for (t,_),(a,b) in changes.items() if a!=b and t!='history']
    from corporium import save_validation
    relationship_tables=set(independent_links.TABLES+gloss_inheritance.TABLES)
    if changed and all(t in relationship_tables or (t=='dictionary_examples' and independent_links.revision_only(a,b))
                       for t,a,b in changed):
        independent_links.validate(db,links={b['id'] for t,_,b in changed if t=='independent_links' and b})
        return
    from corporium import timeline
    # Timeline identities, time ranges and catalogs have their own validators.
    # They cannot change lexical units or sense/form references. Sentence
    # renumbering is likewise safe; moving to a different text is not.
    def numbering_only(table,before,after):
        return table=='entries' and before and after and {k:v for k,v in before.items() if k not in ('position','revision')}=={k:v for k,v in after.items() if k not in ('position','revision')}
    changed=[(t,a,b) for t,a,b in changed if t not in timeline.TABLES+gloss_inheritance.TABLES and not numbering_only(t,a,b)]
    tables={t for t,_,_ in changed}
    if not tables:return
    trusted=save_validation.trusted(db)
    if save_validation.text_only(changed):
        if trusted:return
        if tables!={'entries'}:
            validate_links(db)
            return
        # An untrusted corpus-only save keeps its existing annotation/unit checks.
    if trusted and (tables=={'lexemes'} and save_validation.sense_text_only(changed)
                    or save_validation.validate_research_text(db,changed)):return
    def glossary_only(before,after,fields=('glossary',)):
        if not before or not after:return False
        a={k:v for k,v in before.items() if k not in ('revision','metadata')};b={k:v for k,v in after.items() if k not in ('revision','metadata')}
        am=json.loads(before['metadata']);bm=json.loads(after['metadata'])
        for field in fields:am.pop(field,None);bm.pop(field,None)
        return a==b and am==bm
    if tables=={'languages'} and all(glossary_only(a,b,('chinese_mode','lexeme_quick_edit')) for _,a,b in changed):
        from corporium import quick_edit
        for _,_,row in changed:
            quick_edit.validate_preferences(db,row['id'],json.loads(row['metadata']))
        return
    # Discovery preferences cannot change any formal definition or reference.
    from corporium import grammaticality
    if tables=={'languages'} and all(glossary_only(a,b,(grammaticality.KEY,)) for _,a,b in changed):
        grammaticality.validate(db,changes)
        return
    if tables<= {'entries','dictionary_examples'} and all(a and b and {k:v for k,v in a.items() if k not in ('revision','body')}=={k:v for k,v in b.items() if k not in ('revision','body')} and {k:v for k,v in record_sources.body(a,mutable=False).items() if k!=grammaticality.FIELD}=={k:v for k,v in record_sources.body(b,mutable=False).items() if k!=grammaticality.FIELD} for _,a,b in changed):
        grammaticality.validate(db,changes)
        return
    if tables=={'languages'} and save_validation.trusted(db) and all(glossary_only(a,b,('homophone_phonology',)) for _,a,b in changed):
        from corporium import phonology
        for _,_,after in changed:
            phonology.validate_stored(json.loads(after['metadata']).get('homophone_phonology',{}))
        return
    if tables=={'languages'} and all(glossary_only(a,b,(grammar.IGNORED,)) for _,a,b in changed):
        for _,_,b in changed:grammar.ignored_values(json.loads(b['metadata']))
        return
    # Edits preserving tag identities and additive definitions cannot invalidate
    # existing feature references. New root grammar categories add no dependency.
    # Deletions, language moves and other schema/mixed edits still use full checks.
    if tables<= {'grammar_tags','languages','category_classes'} and 'grammar_tags' in tables and all(
        (b and (a is None or a['id']==b['id'] and a['language_id']==b['language_id'])) if t=='grammar_tags' else
        (a is None and b and b['kind']=='grammar' and b['parent_id'] is None) if t=='category_classes' else glossary_only(a,b)
        for t,a,b in changed):
        grammar.validate(db)
        for t,_,b in changed:
            if t=='category_classes' and not db.execute('SELECT 1 FROM languages WHERE id=?',(b['language_id'],)).fetchone():raise ValueError('分类所属语言不存在')
        return
    affected={key:set() for key in ('targets','links','units')}
    for table,a,b in changed:
        key='targets' if table in ('lexemes','morphemes') else 'links' if table in ('lexical_links','morphology_analyses','component_links') else 'units' if table in ('corpus_units','unit_segments') else None
        if key:affected[key].update(row['id'] for row in (a,b) if row)
        if table=='lexical_link_features':affected['links'].update(row['link_id'] for row in (a,b) if row)
    if association_removals:
        # No definitions, schemas or source content changed before synchronize().
        # Its frozen labels need local checks, not another full dictionary scan.
        annotations.validate(db)
        validate_unit_references(db,affected)
        for link in affected['links']:
            for table in ('morphology_analyses','component_links','lexical_reviews'):
                if db.execute('SELECT 1 FROM '+table+' WHERE id=?',(link,)).fetchone():
                    raise ValueError('解除关联后仍有依赖记录，请刷新后重试')
        return
    corpus_only=tables <= {'entries','corpus_units','unit_segments','annotation_cells'}
    if (not corpus_only or save_validation.trusted(db)) and save_validation.validate_structure(db,changed,affected):return
    if corpus_only:
        # Corpus-only changes keep their annotation and unit checks when the
        # database has not yet established a dictionary validation baseline.
        annotations.validate(db)
        validate_unit_references(db,affected)
        return
    local={'lexemes','morphemes','morpheme_components','lexical_links','lexical_link_features','morphology_analyses','component_links','lexical_reviews','entries','corpus_units','unit_segments','dictionary_examples','annotation_cells'}
    # New containers/categories cannot invalidate earlier occurrence references;
    # edits/deletes to shared schemas still require an unscoped graph check.
    introduced={t for t in ('texts','category_classes') if t in tables and all(a is None and b for table,a,b in changed if table==t)}
    validate_links(db,affected if tables<=local|introduced else None)


def scoped_rows(db,sql,groups,tail=''):
    """Bound SQL parameters while looking up every affected stable identity."""
    for column,values in groups:
        values=list(values)
        for start in range(0,len(values),400):
            batch=values[start:start+400]
            for row in db.execute(sql+' WHERE '+column+' IN ('+','.join('?' for _ in batch)+')'+tail,batch):yield row


def validate_unit_references(db,affected=None):
    sql='SELECT 1 FROM lexical_links l LEFT JOIN corpus_units u ON u.id=l.unit_id'
    rows=db.execute(sql+' WHERE u.id IS NULL LIMIT 1') if affected is None else scoped_rows(db,sql,[('l.id',affected['links']),('l.unit_id',affected['units'])],' AND u.id IS NULL LIMIT 1')
    if next(iter(rows),None):raise ValueError('该操作会使已有词典关联失效；请先解除相关关联，再删除或撤销词条')


def enrich(db, items, *, resolved=False):
    if not items: return
    if not resolved:
        gloss_inheritance.prefetch(db,'corpus',[item['id'] for item in items])
        for item in items:
            gloss_inheritance.resolve(db,'corpus',item['id'],item)
    annotations.enrich_many(db,'corpus',{item['id']:item for item in items},resolved=True)
    attach_units(db,items)


def attach_units(db,items):
    if not items:return
    by_entry={x['id']:x for x in items}
    units=list(db.execute('SELECT u.*,l.id link_id,l.lexeme_id FROM corpus_units u LEFT JOIN lexical_links l ON l.unit_id=u.id WHERE u.active=1 AND u.entry_id IN ('+','.join('?' for _ in items)+')',list(by_entry)))
    parents={}
    for u in units:
        if u['kind']=='word':
            word=by_entry[u['entry_id']]['words'][u['position']]
            word['unit_id']=u['id'];word['linked_lexeme']=u['lexeme_id'];parents[u['id']]=word
    for u in units:
        if u['kind']=='morpheme' and u['parent_id'] in parents:
            if u['position']>=len(parents[u['parent_id']]['morphemes']): continue
            m=parents[u['parent_id']]['morphemes'][u['position']]
            m['unit_id']=u['id'];m['linked_lexeme']=u['lexeme_id']


def tags(value):
    if not isinstance(value,list): raise ValueError('使用标签格式不正确')
    result=[]
    for t in value:
        if isinstance(t,dict) and not text(t.get('value','')).strip() and not text(t.get('note','')).strip():continue
        if not isinstance(t,dict) or not isinstance(t.get('type'),str) or not t.get('type','').strip(): raise ValueError('使用标签类型不正确')
        label=text(t.get('value','')).strip()
        if not label: raise ValueError('请填写标签内容')
        result.append({'type':t['type'],'value':label,'note':text(t.get('note',''))})
    return result


def text(value):
    if not isinstance(value,str): raise ValueError('词典字段应为文本')
    return value


def normalize(body):
    if not isinstance(body,dict): raise ValueError('词条格式不正确')
    body=discard_empty_new_rows(body)
    result={k:text(body.get(k,'')) for k in ('notes','homonym_note')}
    result['semantic_classes']=body.get('semantic_classes',[])
    result['homonym_number']=homonyms.number(body.get('homonym_number'))
    result['tags']=tags(body.get('tags',[]));result['usages']=[];result['variants']=[]
    seen=set()
    def rows(value):
        if not isinstance(value,list) or any(not isinstance(x,dict) for x in value): raise ValueError('词类、义项或变体的格式不正确')
        return value
    def identity(x):
        uid=x.get('id') or str(uuid.uuid4())
        if not isinstance(uid,str) or uid in seen: raise ValueError('词类、义项或变体的标识重复')
        seen.add(uid);return uid
    result['orthographies']=[]
    for item in rows(body.get('orthographies',[])):
        label=text(item.get('label','')).strip();value=text(item.get('text',''))
        font=item.get('font','Junicode')
        if not label or not value.strip(): raise ValueError('请填写书写形式的名称和内容，或移除空白项')
        if not font_catalog.valid_font(font): raise ValueError('请选择列表中的书写字体')
        result['orthographies'].append(dict(id=identity(item),label=label,text=value,font=font,type_id=text(item.get('type_id',''))))
    for variant in rows(body.get('variants',[])):
        form=text(variant.get('form','')).strip()
        if not form: raise ValueError('请填写变体形式，或移除空白变体')
        result['variants'].append({'id':identity(variant),'form':form,'notes':text(variant.get('notes','')),'tags':tags(variant.get('tags',[]))})
    for usage in rows(body.get('usages',[])):
        u={'id':identity(usage),'pos':text(usage.get('pos','')).strip(),'subclass':text(usage.get('subclass','')).strip(),'notes':text(usage.get('notes','')),'tags':tags(usage.get('tags',[])),'senses':[]}
        for sense in rows(usage.get('senses',[])):
            s={'id':identity(sense),'tags':tags(sense.get('tags',[]))}
            for k in ('short_gloss','definition','notes'): s[k]=text(sense.get(k,''))
            from corporium import sense_gloss
            sense_gloss.normalize(sense,s)
            if not any(s[k].strip() for k in ('short_gloss','definition','notes')) and not s.get('gloss_addition') and not s['tags'] and not sense.get('features'): raise ValueError('请填写义项内容，或移除空白义项')
            u['senses'].append(s)
        result['usages'].append(u)
    from corporium import chinese_mode
    return chinese_mode.normalize_body(body,paradigms.normalize(body,morphology.normalize(body,result)))


def discard_empty_new_rows(body):
    """Drop untouched new rows before morphology pairs sources with normalized rows.

    Existing stable identities and partially filled rows still undergo validation.
    """
    body=dict(body)
    def blank(row,fields):return all(isinstance(row.get(k,''),str) and not row.get(k,'').strip() for k in fields)
    def no_tags(row):
        values=row.get('tags',[])
        return isinstance(values,list) and all(isinstance(t,dict) and blank(t,('value','note')) for t in values)
    for key in ('orthographies','variants','usages'):
        values=body.get(key,[])
        if not isinstance(values,list) or any(not isinstance(r,dict) for r in values):continue
        kept=[]
        for original in values:
            row=dict(original)
            if key=='usages':
                senses=row.get('senses',[])
                if isinstance(senses,list):
                    row['senses']=[s for s in senses if not isinstance(s,dict) or s.get('id') or not(blank(s,('short_gloss','definition','notes','gloss_addition')) and no_tags(s) and not s.get('features'))]
                empty=blank(row,('pos','subclass','notes')) and no_tags(row) and not row.get('features') and not row.get('senses')
            elif key=='variants':
                empty=blank(row,('form','notes','pronunciation','conditions','source')) and no_tags(row) and not row.get('features') and not row.get('condition_types')
            else:
                empty=blank(row,('text',)) and (bool(row.get('type_id')) or blank(row,('label',)))
            if row.get('id') or not empty:kept.append(row)
        body[key]=kept
    return body


def selection(body,usage_id,sense_id):
    if not usage_id:
        if sense_id: raise ValueError('请先选择词类用法')
        return None,None
    usage=next((x for x in body['usages'] if x['id']==usage_id),None)
    if not usage: raise ValueError('关联的词类用法已不存在，请先调整语料关联')
    sense=next((s for s in usage['senses'] if s['id']==sense_id),None) if sense_id else None
    if sense_id and sense is None:
        sense=next((s for u in paradigms.usages(body) if u['id']==usage_id for s in u['senses'] if s['id']==sense_id),None)
    if sense_id and not sense: raise ValueError('关联的义项已不存在，请先调整语料关联')
    return usage,sense


def validate_links(db,affected=None):
    from corporium import validation_catalog
    with validation_catalog.scope(db):
        return _validate_links(db,affected)


def _validate_links(db,affected=None):
    if affected is None:
        from corporium import grammaticality
        grammaticality.validate(db)
    from corporium import dictionary_rows
    targets=dictionary_rows.validation_targets(db)
    morpheme_registry.validate(db,targets)
    dictionary_organization.validate(db,targets)
    dictionary_data.validate(db,targets)
    grammar.validate(db)
    homonyms.validate(db,(r for r in targets.values() if r['target_kind']=='lexeme'))
    morphology.validate(db,targets,affected)
    validate_unit_references(db,affected)
    validate_link_selections(db,targets.get,affected)
    if affected is None:
        from corporium import save_validation
        save_validation.full_checked(db)


def validate_link_selections(db,lookup,affected):
    # Validate every relationship, but decode each dictionary body only once and
    # check identical meaning references once within this transaction snapshot.
    from corporium import association_rows
    sql=('SELECT DISTINCT l.lexeme_id,l.usage_id,l.sense_id,l.form_id FROM lexical_links l' if association_rows.enabled(db) else
         'SELECT DISTINCT l.lexeme_id,l.usage_id,l.sense_id,a.form_id FROM lexical_links l LEFT JOIN morphology_analyses a ON a.id=l.id')
    rows=db.execute(sql) if affected is None else scoped_rows(db,sql,[('l.id',affected['links']),('l.lexeme_id',affected['targets'])])
    for r in rows:
        target=lookup(r['lexeme_id'])
        if target is None:
            raise ValueError('该操作会使已有词典关联失效；请先解除相关关联，再删除或撤销词条')
        selection(target['body'],r['usage_id'],r['sense_id'])
        paradigms.validate_selection(target['body'],r['usage_id'],r['sense_id'],r['form_id'])


from corporium import read_views
DICTIONARY_PAGES=read_views.Cache(20*1024**2)
CORPUS_EVIDENCE=read_views.Cache(8*1024**2)


def _lightweight_lexeme_list(db, lid, page, page_size, ids_only, category, order, summary, focus):
    """Filter/sort native lexemes without decoding full bodies for non-search organization modes."""
    from corporium import dictionary_layout, dictionary_paging, dictionary_rows, save_validation
    config = dictionary_organization.listing(db, lid)
    if category and category != '@unclassified' and not any(c['id'] == category for c in config['classes']):
        raise ValueError('语义分类已不存在，请清空筛选')
    if category == '@unclassified' and save_validation.snapshot(db) is None:
        return None
    scheme = None
    layout_levels = ()
    if order == '@classes':
        if lid == 'all':
            return None
        cfg, _ = dictionary_layout.config(db, lid)
        layout_levels = tuple(cfg['levels'])
        if not set(layout_levels) <= {'pos', 'semantic'}:
            return None
    elif order and order not in entry_dates.ORDERS:
        scheme = next((r for r in config['orders'] if r['id'] == order), None)
        if not scheme:
            raise ValueError('排序方案已不存在或属于其他语言，请恢复默认排序')
    elif order in entry_dates.ORDERS:
        return None
    need_sem = bool(category) or 'semantic' in layout_levels
    need_pos = 'pos' in layout_levels
    if need_sem and lid == 'all':
        return None
    if need_sem and not db.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name='dictionary_source_leaves_v2'").fetchone():
        return None
    if need_pos and not db.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name='dictionary_source_special'").fetchone():
        return None

    where = ' WHERE x.language_id=?' if lid != 'all' else ''
    params = (lid,) if lid != 'all' else ()
    base_rows = db.execute(
        'SELECT x.id,x.headword FROM lexemes x JOIN languages l ON l.id=x.language_id' + where +
        ' ORDER BY x.headword COLLATE NOCASE,x.homonym_number,x.rowid', params
    ).fetchall()
    sem_by_id = {}
    if need_sem:
        if category and category != '@unclassified':
            wanted_classes = sorted(dictionary_organization.descendants(config['classes'], category))
        else:
            wanted_classes = sorted({c['id'] for c in config['classes']})
        if wanted_classes:
            for start in range(0, len(wanted_classes), 400):
                batch = wanted_classes[start:start + 400]
                marks = ','.join('?' for _ in batch)
                for row in db.execute(f"""SELECT v.target_id,v.value FROM dictionary_value_rows v
                    INDEXED BY dictionary_source_leaves_v2
                    CROSS JOIN dictionary_value_rows arr ON arr.target_kind='lexeme' AND arr.target_id=v.target_id
                      AND arr.node=v.parent AND arr.parent=0 AND arr.slot='semantic_classes' AND arr.value_type='array'
                    WHERE v.value_type NOT IN ('object','array','null') AND v.value IS NOT NULL AND v.value<>''
                      AND v.target_kind='lexeme' AND v.value IN ({marks})""", batch):
                    sem_by_id.setdefault(row[0], []).append(row[1])
    if category == '@unclassified':
        base_rows = [r for r in base_rows if r[0] not in sem_by_id]
    elif category:
        base_rows = [r for r in base_rows if r[0] in sem_by_id]

    sort_paths = None
    if order == '@classes':
        pos_by_id = {}
        if need_pos and base_rows:
            valid_ids = {r[0] for r in base_rows}
            by_usage = {}
            for tid, parent, slot, val in db.execute("""SELECT v.target_id,v.parent,v.slot,v.value
                FROM dictionary_value_rows v INDEXED BY dictionary_source_special
                CROSS JOIN dictionary_value_rows u ON u.target_kind='lexeme' AND u.target_id=v.target_id AND u.node=v.parent
                CROSS JOIN dictionary_value_rows a ON a.target_kind='lexeme' AND a.target_id=v.target_id
                  AND a.node=u.parent AND a.parent=0 AND a.slot='usages'
                WHERE v.slot IN ('gloss_addition','base_id','pos','subclass') AND v.slot IN ('pos','subclass')
                  AND v.target_kind='lexeme'
                  AND v.value_type NOT IN ('object','array','null') AND v.value IS NOT NULL AND v.value<>''"""):
                if tid in valid_ids:
                    by_usage.setdefault((tid, parent), {})[slot] = val
            for (tid, _), u in by_usage.items():
                pos_by_id.setdefault(tid, []).append(u)
        light = [
            {'id': r[0], 'headword': r[1], 'body': {'usages': pos_by_id.get(r[0], ()), 'semantic_classes': sem_by_id.get(r[0], ())}}
            for r in base_rows
        ]
        light = dictionary_layout.sorted_rows(db, lid, light)
        ordered_ids = [r['id'] for r in light]
        sort_paths = {r['id']: r['sort_path'] for r in light}
    elif scheme is not None:
        key = dictionary_organization.sort_key(scheme['alphabet'], scheme['case_sensitive'])
        light = sorted(base_rows, key=lambda r: key(r[1]))
        ordered_ids = [r[0] for r in light]
    else:
        ordered_ids = [r[0] for r in base_rows]

    if ids_only:
        return ordered_ids
    focus_found = None
    if focus:
        target_page = dictionary_paging.focused_page(ordered_ids, focus, page_size)
        focus_found = target_page is not None
        if focus_found:
            page = target_page
    paged = dictionary_paging.paginate(ordered_ids, page, page_size)
    page_ids = paged['items']
    if summary:
        hydrated = dictionary_rows.lexeme_summaries(db, page_ids)
        items = [hydrated[xid] for xid in page_ids]
    else:
        hydrated = dictionary_rows.targets(db, page_ids)
        items = []
        for xid in page_ids:
            row = hydrated[xid]
            row.pop('target_kind', None)
            row.pop('rowid', None)
            items.append(row)
    if sort_paths is not None:
        for item in items:
            item['sort_path'] = sort_paths[item['id']]
    result = dict(items=items, total=paged['total'], page=paged['page'], pages=paged['pages'])
    if focus:
        result['focus_found'] = bool(focus_found)
    return result


def list_lexemes(db,lid,query='',page=1,page_size=30,ids_only=False,category='',order='',search=None,summary=False,targets=False,counts=True,focus=''):
    if focus and not ids_only:
        return _list_lexemes(db,lid,query,page,page_size,False,category,order,search,summary,targets,counts,focus=focus)
    args=(lid,query,page,page_size,ids_only,category,order,search,summary,targets,counts)
    if not isinstance(query,str) or not query.strip() or str(page_size)=='all' or ids_only:
        return _list_lexemes(db,*args)
    stamp=read_views.token(db,'dictionary')
    key=(stamp,lid,query,str(page),str(page_size),category,order,json.dumps(search,ensure_ascii=False,sort_keys=True),summary,targets,counts) if stamp else None
    saved=DICTIONARY_PAGES.get(key)
    if saved is not None:return json.loads(saved)
    result=_list_lexemes(db,*args)
    if key:
        raw=json.dumps(result,ensure_ascii=False,separators=(',',':')).encode('utf8')
        DICTIONARY_PAGES.put(key,raw,len(raw)+len(query)*4+512)
    return result


def _list_lexemes(db,lid,query='',page=1,page_size=30,ids_only=False,category='',order='',search=None,summary=False,targets=False,counts=True,focus=''):
    if not db.in_transaction:db.execute('BEGIN')
    from corporium import dictionary_paging
    dictionary_paging.paginate([],1,page_size)
    if isinstance(search,str):
        try:search=json.loads(search)
        except ValueError:raise ValueError('搜索条件格式不正确')
    if search is not None and not isinstance(search,dict):raise ValueError('搜索条件格式不正确')
    simple=not search or search=={'field':'all','case':False,'combine':'all','class_id':'','conditions':[]}
    where='';params=()
    if lid!='all':where=' WHERE x.language_id=?';params=(lid,)
    source='dictionary_targets' if targets else 'lexemes_documents'
    sql='SELECT x.*,l.name language_name FROM '+source+' x JOIN languages l ON l.id=x.language_id'+where+" ORDER BY x.headword COLLATE NOCASE,json_extract(x.body,'$.homonym_number'),x.rowid"
    if order in entry_dates.ORDERS:
        sql=sql[:sql.index(' ORDER BY ')]+ ' ORDER BY '+entry_dates.sql_order(order,'x')
    from corporium import dictionary_read
    predicate=dictionary_read.predicate(db,lid,search,query,kinds=('lexeme','morpheme') if targets else ('lexeme',)) if not category and (not order or order in entry_dates.ORDERS) else None
    if predicate is None and not category and (not order or order in entry_dates.ORDERS):
        from corporium import dictionary_own_index
        predicate=dictionary_own_index.predicate(db,lid,search,query,targets)
    plain=predicate is not None
    if plain:
        result=dictionary_read.page(db,lid,page,page_size,targets=targets,summary=summary,ids_only=ids_only,order=order,predicate=predicate,focus=focus)
        if ids_only:return result
    elif record_sources.native(db) and not targets and not query.strip() and simple and (
            light := _lightweight_lexeme_list(db,lid,page,page_size,ids_only,category,order,summary,focus)) is not None:
        if ids_only:return light
        result=light
    else:
        types={r['id']:r for r in db.execute('SELECT * FROM writing_types')}
        if record_sources.native(db):
            from corporium import dictionary_rows
            keys=dictionary_read.page(db,lid,1,'all',targets=targets,ids_only=True,
                order=order if order in entry_dates.ORDERS else '')
            rows=[]
            for start in range(0,len(keys),200):
                selected=keys[start:start+200]
                batch=dictionary_rows.targets(db,selected)
                for xid in long_tasks.steps(selected):
                    row=batch[xid]
                    dictionary_data.resolve(db,row['body'],types)
                    if not targets:row.pop('rowid');row.pop('target_kind')
                    rows.append(row)
        else:
            rows=[{**dict(r),'body':dictionary_data.resolve(db,json.loads(r['body']),types)} for r in db.execute(sql,params)]
            if not targets:
                for row in rows:row.pop('rowid',None)
        if query.strip() or not simple:
            index=dictionary_search.SearchIndex(db,lid,rows,search_spec=search or {},query=query).prepare(search or {})
            rows=[r for r in rows if index.matches(r,query)]
        rows=dictionary_organization.filter_sort(db,lid,rows,category,order)
        if ids_only:return [r["id"] for r in rows]
        focus_found=None
        if focus:
            target=dictionary_paging.focused_page((r['id'] for r in rows),focus,page_size)
            focus_found=target is not None
            if focus_found:page=target
        result=dictionary_paging.paginate(rows,page,page_size)
        if focus:result['focus_found']=bool(focus_found)
    # The sidebar needs no evidence bodies/counts or complete entry drafts.
    # Full API responses retain the original contract for link pickers and exports.
    if summary:
        for item in result['items']:
            b=item['body'];item['body']={k:b.get(k) for k in ('homonym_number','homonym_note')}
            item['body']['usages']=[{k:u.get(k,'') for k in ('pos','subclass')} for u in b.get('usages',[])]
    else:
        types={r['id']:r for r in db.execute('SELECT * FROM writing_types')}
        independent=Counter()
        if counts:
            ids=[r['id'] for r in result['items']]
            for start in range(0,len(ids),400):
                batch=ids[start:start+400];marks=','.join('?' for _ in batch)
                independent.update(dict(db.execute(f"""SELECT p.lexeme_id,count(DISTINCT p.example_id) FROM independent_links p
                     JOIN dictionary_examples e ON e.id=p.example_id WHERE p.lexeme_id IN ({marks})
                     AND (?='all' OR e.language_id=?) GROUP BY p.lexeme_id""",[*batch,lid,lid])))
        for item in result['items']:
            dictionary_data.resolve(db,item['body'],types)
            if counts:item['example_count']=occurrence_count(db,item['id']);item['independent_count']=independent[item['id']]
    words=[r for r in result['items'] if r.get('target_kind')!='morpheme']
    homonyms.decorate_many(db,words)
    from corporium import dictionary_expressions
    if (search or {}).get("scope","all")=="all":dictionary_expressions.snippets(db,lid,result["items"],query)
    return result


def occurrence_count(db,lid,kind='all',form_id='all',*,key_source=None):
    """One current semantic unit per occurrence; old links remain reviewable evidence."""
    seen=set()
    target=independent_links.identity(db,lid)
    if not target:return 0
    if key_source is None:
        from corporium import sentence_rows
        key_source=sentence_rows.corpus_keys(db,lid)
    # Resolve one target language once. Joining the union of dictionary bodies
    # into every occurrence needlessly scans/copies the same large paradigms.
    form_column='a.form_id' if form_id!='all' else 'NULL form_id'
    form_join=' LEFT JOIN morphology_analyses a ON a.id=l.id' if form_id!='all' else ''
    sql="""SELECT u.id,u.form,"""+form_column+""",
        CASE WHEN u.kind='morpheme' AND p.form=u.form AND p.gloss=u.gloss
          AND NOT EXISTS(SELECT 1 FROM corpus_units s WHERE s.parent_id=p.id AND s.active=1 AND s.id<>u.id)
          THEN p.id ELSE u.id END occurrence
        FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id
        LEFT JOIN corpus_units p ON p.id=u.parent_id
        JOIN """+key_source+""" e ON e.id=u.entry_id JOIN texts t ON t.id=e.text_id"""+form_join+"""
        WHERE l.lexeme_id=? AND u.active=1 AND (?='all' OR u.kind=?)
        AND COALESCE(e.language_id,t.language_id)=?"""
    for r in db.execute(sql,(lid,kind,kind,target['language_id'])):
        if boundary_count(r['form']):continue
        if form_id!='all':
            if (r['form_id'] or 'unassigned')!=form_id:continue
        seen.add(r['occurrence'])
    return len(seen)

def get_lexeme(db,lid,*,relational=True):
    if relational:
        from corporium import dictionary_rows
        value=dictionary_rows.targets(db,[lid]).get(lid)
    else:
        row=db.execute('SELECT x.*,l.name language_name FROM dictionary_targets x JOIN languages l ON l.id=x.language_id WHERE x.id=?',(lid,)).fetchone()
        value={**dict(row),'body':json.loads(row['body'])} if row else None
    if not value or value['language_name'] is None:raise ValueError('词条不存在，请刷新词典')
    dictionary_data.resolve(db,value['body'])
    return value if value['target_kind']=='morpheme' else homonyms.decorate(db,value)


def segment_display_gloss(segment,fallback,field='gloss'):
    snapshot=(segment or {}).get('snapshot')
    if snapshot:
        parsed=analyze({'words':[dict(snapshot)],'ipa':'','translation':''})['words'][0]
        match=next((m for m in parsed['morphemes'] if m['key']==segment.get('key')),None)
        if match:return match.get('display_'+field,match[field])
    return fallback


def unit_info(db,uid):
    u=db.execute('SELECT u.*,e.revision entry_revision,e.text_id,e.position sentence_position,t.title,t.language_id FROM corpus_units u LEFT JOIN entries e ON e.id=u.entry_id LEFT JOIN texts t ON t.id=e.text_id WHERE u.id=?',(uid,)).fetchone()
    if not u: raise ValueError('词或语素不存在，请重新打开句子')
    result=dict(u)
    raw=record_sources.read(db,'entries',u['entry_id'])
    live=None
    result['body']=None
    if raw is not None:
        body=analyze(gloss_inheritance.load(db,'corpus',u['entry_id'],deepcopy(raw)))
        result['body']=json.dumps(raw,ensure_ascii=False)
        wi=u['position'] if u['kind']=='word' else db.execute('SELECT position FROM corpus_units WHERE id=?',(u['parent_id'],)).fetchone()[0]
        word=body['words'][wi] if 0<=wi<len(body['words']) else None
        live=word if u['kind']=='word' else word['morphemes'][u['position']] if word and 0<=u['position']<len(word['morphemes']) else None
        if live:
            result['gloss']=live['gloss'];result['body']=json.dumps(body,ensure_ascii=False)
            result['gloss_sources']=word.get('gloss_sources',[]);result['gloss_revision']=body.get('gloss_revision')
    detail=db.execute('SELECT body FROM unit_segments WHERE id=?',(uid,)).fetchone()
    result['segmentation']=json.loads(detail[0]) if detail else None
    result['display_gloss']=live.get('display_gloss',result['gloss']) if live else segment_display_gloss(result['segmentation'],result['gloss'])
    result['display_form']=live.get('display_form',live['form']) if live else segment_display_gloss(result['segmentation'],result['form'],'form')
    result['unit_type']='phonological_boundary' if boundary_count(u['form']) else u['kind']
    if raw and u['kind']=='word' and u['active'] and raw['words'][u['position']].get('punctuation'):result['unit_type']='punctuation'
    result['gloss_relations']=gloss_relations(result['gloss']) if not boundary_count(u['form']) else []
    result['effective_language_id']=(raw.get('language_id') or u['language_id']) if raw is not None else None
    result['link']=dict(db.execute("SELECT *, 'confirmed' status FROM lexical_links WHERE unit_id=?",(uid,)).fetchone() or {})
    if result['link']:result['link'].update(morphology.analysis(db,result['link']['id']))
    if result['link'].get('component_ref'):
        result['link']['component_review']=morphology.component_links.review(get_lexeme(db,result['link']['lexeme_id'])['body'],result['link']['component_ref'])
    result['suggested_features']=morphology.suggested_features(db,result['effective_language_id'],result['gloss'])
    return result


CORPUS_EXAMPLE_COLUMNS="""SELECT l.*,u.entry_id,u.kind,u.active,u.form,u.gloss,u.position unit_position,
        COALESCE(p.position,u.position) word_position,e.id record_id,e.text_id,e.position,t.title,t.language_id text_language
        FROM {links} JOIN corpus_units u ON u.id=l.unit_id LEFT JOIN corpus_units p ON p.id=u.parent_id
        LEFT JOIN {sentences} e ON e.id=u.entry_id LEFT JOIN texts t ON t.id=e.text_id"""


def examples(db,lid,page=1,kind='all',form_id='all',sentences=False):
    from corporium import sentence_rows

    if kind not in ('all','word','morpheme'): raise ValueError('请选择全部、整词或语素例证')
    if not db.in_transaction:db.execute('BEGIN')
    lex=independent_links.identity(db,lid)
    if not lex:raise ValueError('词条不存在，请刷新词典')
    if form_id not in ('all','unassigned'):independent_links.validate_selection(db,lid,None,None,form_id)
    condition=" AND (?='all' OR EXISTS(SELECT 1 FROM morphology_analyses a WHERE a.id=l.id AND a.form_id=?) OR (?='unassigned' AND NOT EXISTS(SELECT 1 FROM morphology_analyses a WHERE a.id=l.id AND a.form_id IS NOT NULL)))"
    params=(lid,kind,kind,form_id,form_id,form_id)
    stamp=read_views.token(db,'dictionary')
    cache_key=(stamp,lid,kind,form_id,sentences) if stamp is not None else None
    filters=' WHERE l.lexeme_id=? AND (?=\'all\' OR u.kind=?)'+condition
    order=' ORDER BY u.active DESC,t.rowid,e.position,u.position,l.id'
    if sentences:
        order=' GROUP BY u.entry_id ORDER BY MAX(u.active) DESC,MIN(t.rowid),MIN(e.position),u.entry_id'
    saved=CORPUS_EVIDENCE.get(cache_key) if cache_key else None
    if saved is None:
        key_source=sentence_rows.corpus_keys(db,lid)
        source=""" FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id
            LEFT JOIN """+key_source+""" e ON e.id=u.entry_id LEFT JOIN texts t ON t.id=e.text_id"""
        # Cache narrow ordered identities and counts for subsequent page changes.
        # Limit the retained ordering, with the same SQL page for larger sets.
        candidates=tuple(r[0] for r in db.execute('SELECT '+('u.entry_id' if sentences else 'l.id')+source+filters+order+' LIMIT 20001',params))
        total=len(candidates)
        if total>20000:
            candidates=None
            total=db.execute("SELECT "+('COUNT(DISTINCT u.entry_id)' if sentences else 'COUNT(*)')+" FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id"+filters,params).fetchone()[0]
        reference_total=total if kind==form_id=='all' and not sentences else db.execute('SELECT COUNT(*) FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id WHERE l.lexeme_id=?',(lid,)).fetchone()[0]
        occurrences=occurrence_count(db,lid,kind,form_id,key_source=key_source)
        CORPUS_EVIDENCE.put(cache_key,(candidates,total,reference_total,occurrences),256+80*(len(candidates) if candidates is not None else 0))
    else:
        candidates,total,reference_total,occurrences=saved
        if candidates is None:key_source=sentence_rows.corpus_keys(db,lid)
    page=max(1,min(int(page),max(1,(total+19)//20)))
    if sentences:
        if candidates is None:
            source=' FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id LEFT JOIN '+key_source+' e ON e.id=u.entry_id LEFT JOIN texts t ON t.id=e.text_id'
        ids=candidates[(page-1)*20:page*20] if candidates is not None else tuple(r[0] for r in db.execute(
            'SELECT u.entry_id'+source+filters+order+' LIMIT 20 OFFSET ?',(*params,(page-1)*20)))
        result=_corpus_sentence_items(db,lex,ids,kind,form_id)
        return dict(items=result,total=total,reference_total=reference_total,occurrences=occurrences,
                    page=page,pages=max(1,(total+19)//20))
    if candidates is None:
        sql=CORPUS_EXAMPLE_COLUMNS.format(sentences=key_source,links='lexical_links l')
        rows=db.execute(sql+filters+order+' LIMIT 20 OFFSET ?',(*params,(page-1)*20)).fetchall()
    else:
        ids=candidates[(page-1)*20:page*20]
        rows=_corpus_example_rows(db,lid,ids)
    result=_corpus_example_items(db,lex,rows)
    return {'items':result,'total':total,'reference_total':reference_total,'occurrences':occurrences,'page':page,'pages':max(1,(total+19)//20)}


def _corpus_sentence_items(db,lex,ids,kind='all',form_id='all'):
    """Page sentence identities first, then retain every matching link in each card."""
    if not ids:return []
    if kind not in ('all','word','morpheme'):raise ValueError('请选择全部、整词或语素例证')
    if form_id not in ('all','unassigned'):independent_links.validate_selection(db,lex['id'],None,None,form_id)
    marks=','.join('?' for _ in ids)
    sql=CORPUS_EXAMPLE_COLUMNS.format(sentences='entries',links='lexical_links l')
    rows=db.execute(sql+""" WHERE l.lexeme_id=? AND u.entry_id IN ("""+marks+""")
        AND (?='all' OR u.kind=?)
        AND (?='all' OR EXISTS(SELECT 1 FROM morphology_analyses a WHERE a.id=l.id AND a.form_id=?)
             OR (?='unassigned' AND NOT EXISTS(SELECT 1 FROM morphology_analyses a WHERE a.id=l.id AND a.form_id IS NOT NULL)))
        ORDER BY u.active DESC,word_position,u.kind DESC,u.position,l.id""",
        (lex['id'],*ids,kind,kind,form_id,form_id,form_id)).fetchall()
    grouped={}
    for item in _corpus_example_items(db,lex,rows):
        key=item['entry_id']
        if key not in grouped:grouped[key]={**item,'links':[]}
        grouped[key]['links'].append({k:v for k,v in item.items() if k!='entry'})
    return [grouped[key] for key in ids if key in grouped]


def _corpus_example_rows(db,target,ids):
    if not ids:return []
    keys='WITH requested(id) AS (VALUES '+','.join('(?)' for _ in ids)+') '
    # Start with the page's primary keys even when a target has many occurrences.
    sql=CORPUS_EXAMPLE_COLUMNS.format(sentences='entries',links='requested CROSS JOIN lexical_links l ON l.id=requested.id')
    found={r['id']:r for r in db.execute(keys+sql+' WHERE l.lexeme_id=?',(*ids,target))}
    return [found[xid] for xid in ids if xid in found]


def _corpus_example_items(db,lex,rows):
    bodies=annotations.evidence_cards(db,'corpus',[dict(id=r['record_id'],language_id=r['text_language']) for r in rows])
    analyses={}
    if rows:
        ids=[r['id'] for r in rows]
        marks=','.join('?' for _ in ids)
        analyses={r['id']:r for r in db.execute("""SELECT l.id,a.form_id,a.features,c.body component_ref,
            COALESCE(r.reason,'') review_reason,s.body segment FROM lexical_links l
            LEFT JOIN morphology_analyses a ON a.id=l.id LEFT JOIN component_links c ON c.id=l.id
            LEFT JOIN lexical_reviews r ON r.id=l.id LEFT JOIN unit_segments s ON s.id=l.unit_id
            WHERE l.id IN ("""+marks+')',ids)}
    result=[];definition=None
    for row in rows:
        e=dict(row);e['status']='confirmed';e['entry']=bodies.get(e.pop('record_id'))
        if e['entry'] is None:e['body']=None
        analysis=analyses[e['id']]
        e.update(form_id=analysis['form_id'],features=json.loads(analysis['features']) if analysis['features'] else [],
                 component_ref=json.loads(analysis['component_ref']) if analysis['component_ref'] else None,
                 review_reason=analysis['review_reason'])
        unit=None
        if e['entry'] and 0<=row['word_position']<len(e['entry']['words']):
            word=e['entry']['words'][row['word_position']]
            unit=word if row['kind']=='word' else word['morphemes'][row['unit_position']] if 0<=row['unit_position']<len(word['morphemes']) else None
        if unit:
            e['gloss']=unit['gloss'];e['display_gloss']=unit.get('display_gloss',unit['gloss']);e['display_form']=unit.get('display_form',unit['form'])
        else:
            segment=json.loads(analysis['segment']) if analysis['segment'] else None
            e['display_gloss']=segment_display_gloss(segment,e['gloss'])
            e['display_form']=segment_display_gloss(segment,e['form'],'form')
        effective=(e['entry'].get('language_id') or e['text_language']) if e['entry'] else None
        e['needs_review']=not e['active'] or effective!=lex['language_id'] or bool(boundary_count(e['form']))
        if e['component_ref'] and definition is None:definition=get_lexeme(db,lex['id'],relational=True)['body']
        e['component_review']=morphology.component_links.review(definition,e['component_ref'])
        e['needs_review']=e['needs_review'] or e['component_review'] or bool(e['review_reason'])
        result.append(e)
    return result


def evidence_rows(db,lid,target,revision,corpus_ids,independent_ids,sentences=False,kind='all',form_id='all'):
    """Refresh rows from an already displayed page within the committed snapshot."""
    from corporium import journal
    if any(not isinstance(ids,list) or len(ids)>20 or
           any(not isinstance(key,str) or not key for key in ids) or len(ids)!=len(set(ids))
           for ids in (corpus_ids,independent_ids)):
        raise ValueError('请选择本页的例证')
    lex=independent_links.identity(db,target)
    if (not lex or lid not in ('all',lex['language_id']) or
            journal.workspace_revision(db)!=revision):
        return {'stale':True}
    corpus_rows=_corpus_example_rows(db,target,corpus_ids)
    standalone=dictionary_data.example_rows(db,lex,independent_ids)
    if len(corpus_rows)!=len(corpus_ids) or len(standalone)!=len(independent_ids):
        return {'stale':True}
    history={**journal.state(db,lid),'workspace_revision':revision}
    if sentences:
        entry_ids=list(dict.fromkeys(row['entry_id'] for row in corpus_rows))
        corpus=_corpus_sentence_items(db,lex,entry_ids,kind,form_id)
        if len(corpus)!=len(corpus_ids):return {'stale':True}
    else:corpus=_corpus_example_items(db,lex,corpus_rows)
    return dict(corpus=corpus,independent=standalone,history=history)


def duplicate(db,lid,request):
    """Copy owned identities; incoming corpus references stay with the source."""
    import copy
    kind=request.get('kind')
    if kind not in ('lexeme','morpheme'):raise ValueError('请选择词条或语素')
    source=get_lexeme(db,request.get('id'))
    if source['language_id']!=lid or source['target_kind']!=kind:raise ValueError('条目不属于当前语言或类型')
    if source['revision']!=request.get('revision'):raise ValueError('条目已变化，请刷新后复制')
    if request.get('confirmed') is not True:raise ValueError('请确认建立独立副本')
    table='lexemes' if kind=='lexeme' else 'morphemes'
    data=record_sources.read(db,table,source['id']);identities={}
    def collect(value):
        if isinstance(value,list):
            for child in value:collect(child)
        elif isinstance(value,dict):
            if value.get('id'):identities.setdefault(value['id'],str(uuid.uuid4()))
            for key,child in value.items():
                if key not in ('merged_records','converted_from'):collect(child)
    collect(data)
    keys={'id','parent_id','usage_id','sense_id','form_id','variant_id','base_sense_id','default_base_sense_id','primary_sense_id','analysis_id','component_id','target_id'}
    def remap(value):
        if isinstance(value,list):return [remap(v) for v in value]
        if not isinstance(value,dict):return value
        external=value.get('lexeme_id') and value['lexeme_id']!=source['id']
        return {k:(copy.deepcopy(v) if k in ('merged_records','converted_from') else identities.get(v,v) if k in keys and isinstance(v,str) and not (external and k in ('usage_id','sense_id','form_id')) else remap(v)) for k,v in value.items()}
    data=remap(data);data['homonym_number']=None;data.pop('created_at',None)
    if kind=='lexeme':
        source_form=data.pop('headword_source',None)
        confirmation=homonyms.plan(db,lid,source['headword'])['token']
        result=mutate(db,'lexeme-save',dict(headword=source['headword'],body=data,homonym_confirmation=confirmation),lid)
        if source_form:
            result['body']['headword_source']=source_form
            from corporium import chinese_mode
            chinese_mode.write_body(db,result,result['body'])
            result=get_lexeme(db,result['id'])
    else:result=morpheme_registry.mutate(db,'morpheme-save',dict(form=source['headword'],body=data),lid)
    shared=set()
    for row in db.execute('SELECT * FROM morpheme_components WHERE lexeme_id=?',(source['id'],)).fetchall():
        old=json.loads(row['body']);value=remap(old)
        if 'form_id' in old:value['form_id']=old['form_id']
        db.execute('INSERT INTO morpheme_components VALUES(?,?,?,?,?,?,1)',(str(uuid.uuid4()),result['id'],identities.get(row['analysis_id'],row['analysis_id']),identities.get(row['component_id'],row['component_id']),row['morpheme_id'],json.dumps(value,ensure_ascii=False)))
        shared.add(row['morpheme_id'])
    for mid in shared:db.execute('UPDATE morphemes SET revision=revision+1 WHERE id=?',(mid,))
    for row in db.execute('SELECT * FROM object_media WHERE kind=? AND record_id=?',(kind,source['id'])).fetchall():
        db.execute('INSERT INTO object_media VALUES(?,?,?,?,?,?,?,1)',(str(uuid.uuid4()),lid,kind,result['id'],row['asset_id'],json.dumps(remap(json.loads(row['body'])),ensure_ascii=False),row['position']))
    from corporium import synonyms
    for row in db.execute('SELECT * FROM synonym_links WHERE language_id=?',(lid,)).fetchall():
        ends=json.loads(row['body']);changed=False
        for end in ends:
            if end.get('kind')==kind and end.get('id')==source['id']:
                end['id']=result['id'];end['sense']=identities.get(end['sense'],end['sense']);changed=True
        if changed:
            ends.sort(key=synonyms.key)
            db.execute('INSERT INTO synonym_links VALUES(?,?,?,?,?)',(str(uuid.uuid4()),lid,*map(synonyms.key,ends),json.dumps(ends,ensure_ascii=False)))
    from corporium import dictionary_expressions
    dictionary_expressions.copy_owner(db,source['id'],result['id'],identities)
    return get_lexeme(db,result['id'])


def mutate(db,action,body,lid,*,imported=False):
    if action=='lexeme-auto-link':
        from corporium import auto_link_update
        return auto_link_update.apply(db,body,lid)
    if action=='lexeme-save':
        from corporium import dictionary_rows
        headword=text(body.get('headword','')).strip()
        xid=body.get('id')
        old=get_lexeme(db,xid) if xid else None
        if old and old['target_kind']=='morpheme':raise ValueError('请在语素列表中编辑此记录')
        from corporium import multipart_forms, dictionary_link_changes
        link_fingerprint=dictionary_link_changes.token(db,old,body) if old and body.get('link_change_token') else None
        data=normalize(multipart_forms.align_spellings(body.get('body',{}),headword,old,'headword'))
        if old and 'headword_source' not in body.get('body',{}) and old['body'].get('headword_source'):
            data['headword_source']=old['body']['headword_source']
        categories.register_usages(db,lid,data,True)
        if old and 'form_parts' not in body.get('body',{}) and old['body'].get('form_parts'):
            data['form_parts']=old['body']['form_parts']
        headword,parts=multipart_forms.realization(headword,data)
        if parts:data['form_parts']=parts
        entry_dates.stamp(data,old['body'] if old else None,imported=imported,source_date=body.get('body',{}).get('created_at'))
        if old and 'semantic_classes' not in body.get('body',{}):data['semantic_classes']=old['body'].get('semantic_classes',[])
        dictionary_organization.validate_ids(db,lid,data['semantic_classes'])
        if old and 'word_structure' not in body.get('body',{}):data['word_structure']=old['body'].get('word_structure',{'memberships':[],'analyses':[]})
        if old and 'paradigms' not in body.get('body',{}) and old['body'].get('paradigms'):
            data['paradigms']=old['body']['paradigms']
            paradigms.normalize(data,data)
        if old and old['revision']!=body.get('revision'):raise ValueError('词条已修改，请重新打开后编辑')
        registry_plan=None
        if 'morpheme_confirmation' in body:
            registry_plan=morpheme_registry.save_plan(db,lid,xid,data,body.get('morpheme_assignments'))
            confirmation=body['morpheme_confirmation']
            if registry_plan['token']!=confirmation and (confirmation!='@assigned' or registry_plan['items']):
                raise ValueError('语素或组分已变化，请再次保存并核对同形语素')
            if data.get('headword_source'):
                morpheme_registry.project_save_plan(data,registry_plan,body.get('morpheme_choices',[]))
        from corporium import chinese_mode
        headword=chinese_mode.apply(db,lid,headword,data,old)
        if not headword:raise ValueError('请填写词形')
        if data.get('headword_source') and data.get('form_parts'):
            raise ValueError('基本词形生成与不连续多部分形式须择一使用')
        homonyms.prepare(db,lid,headword,data,old,body.get('homonym_confirmation'))
        if xid:
            dictionary_link_changes.apply(db,old,data,body,link_fingerprint)
            dictionary_rows.write(db,'lexeme',xid,data,columns=dict(headword=headword))
            if old['headword']!=headword:homonyms.clear_singleton(db,lid,old['headword'])
        else:
            xid=str(uuid.uuid4())
            dictionary_rows.write(db,'lexeme',xid,data,columns=dict(language_id=lid,headword=headword),insert=True)
        result=get_lexeme(db,xid)
        if registry_plan is None:return result
        morpheme_registry.apply_save_plan(db,result,lid,registry_plan,body.get('morpheme_choices',[]))
        return get_lexeme(db,xid)
    if action=='lexeme-delete':
        old=get_lexeme(db,body['id'])
        if old['target_kind']=='morpheme':raise ValueError('请在语素列表中删除此记录')
        if body.get('confirmed') is not True: raise ValueError('请确认删除词条')
        if old['revision']!=body.get('revision'): raise ValueError('词条已修改，请刷新后删除')
        if db.execute('SELECT 1 FROM lexical_links WHERE lexeme_id=?',(old['id'],)).fetchone():
            raise ValueError('词条仍有关联例证，请先解除关联再删除')
        homonyms.prepare(db,lid,old['headword'],old['body'],old,None)
        db.execute('DELETE FROM lexemes WHERE id=?',(old['id'],))
        homonyms.clear_singleton(db,lid,old['headword'])
        return {'ok':True}
    if action=='lexeme-unlink' and body.get('all') is True:
        target=independent_links.identity(db,body.get('lexeme_id'))
        if not target or target['language_id']!=lid:raise ValueError('词条或语言范围已变化，请重新打开后操作')
        if body.get('revision')!=target['revision']:raise ValueError('词条已修改，请重新选择词条')
        if body.get('confirmed') is not True:raise ValueError('请确认解除全部句子关联')
        from corporium import association_rows
        # Native analyses belong to the link and cascade with it. Deleting the
        # compatibility view first would publish an extra update for every link.
        analysis_tables=() if association_rows.enabled(db) else ('morphology_analyses',)
        for table in ('component_links','lexical_reviews',*analysis_tables):
            db.execute('DELETE FROM '+table+' WHERE id IN (SELECT id FROM lexical_links WHERE lexeme_id=?)',
                       (target['id'],))
        corpus_count=db.execute('DELETE FROM lexical_links WHERE lexeme_id=?',(target['id'],)).rowcount
        count=0
        for rid,positions in independent_links.grouped_positions(db,target['id'],lid).items():
            independent_links.remove(db,rid,positions);count+=len(positions)
        return {'ok':True,'count':corpus_count+count,'corpus':corpus_count,'independent':count}
    if action=='lexeme-unlink':
        items=body.get('items',[body])
        if not isinstance(items,list) or not items or (len(items)>100 and body.get('sentences') is not True):raise ValueError('请选择本页要解除的关联')
        if any(not isinstance(item,dict) or not isinstance(item.get('id'),str) for item in items):raise ValueError('关联记录格式不正确')
        if len({item['id'] for item in items})!=len(items):raise ValueError('请勿重复选择同一关联')
        rows=[];entry_ids=set()
        for item in items:
            old=db.execute('SELECT l.*,u.entry_id FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id WHERE l.id=?',(item['id'],)).fetchone()
            if not old or old['revision']!=item.get('revision'):raise ValueError('关联已变化，请刷新后重试')
            if old['language_id']!=lid or body.get('lexeme_id',old['lexeme_id'])!=old['lexeme_id']:raise ValueError('词条或语言范围已变化，请重新打开后操作')
            rows.append(old)
            entry_ids.add(old['entry_id'])
            if body.get('sentences') is True and len(entry_ids)>20:raise ValueError('请选择本页要解除的关联')
        from corporium import association_rows
        analysis_tables=() if association_rows.enabled(db) else ('morphology_analyses',)
        for table in ('component_links','lexical_reviews',*analysis_tables,'lexical_links'):
            db.executemany('DELETE FROM '+table+' WHERE id=?',[(r['id'],) for r in rows])
        return {'ok':True,'count':len(rows)}
    if action=='dictionary-examples-unlink':
        target=independent_links.identity(db,body.get('lexeme_id'))
        if not target or target['language_id']!=lid:raise ValueError('语言范围已变化，请重新打开后操作')
        items=body.get('items')
        if not isinstance(items,list) or not 1<=len(items)<=20 or any(not isinstance(i,dict) or not isinstance(i.get('id'),str) for i in items):raise ValueError('请选择本页要解除的例句')
        if len({i['id'] for i in items})!=len(items):raise ValueError('请勿重复选择同一例句')
        positions=independent_links.grouped_positions(db,target['id'],lid,body.get('form_id','all'),ids=[i['id'] for i in items])
        updates=[]
        for item in items:
            row=db.execute('SELECT id,language_id,revision FROM dictionary_examples WHERE id=?',(item['id'],)).fetchone()
            if not row or row['revision']!=item.get('revision'):raise ValueError('例句关联已变化，请刷新后重试')
            if row['language_id']!=lid:raise ValueError('例句所属语言不一致')
            if row['id'] not in positions:raise ValueError('例句关联已变化，请刷新后重试')
            updates.append(row['id'])
        for rid in updates:independent_links.remove(db,rid,positions[rid])
        return {'ok':True,'count':len(updates)}
    if action=='lexeme-link':
        u=unit_info(db,body['unit_id'])
        if u['unit_type'] in ('phonological_boundary','punctuation'): raise ValueError('音系单位边界或标点不能关联为词或语素')
        if not u['active'] or not u['body']: raise ValueError('这个词或语素已重新切分，请从当前句子重新选择')
        if u['revision']!=body.get('unit_revision') or u['entry_revision']!=body.get('entry_revision'): raise ValueError('句子已变化，请重新打开词语关联窗口')
        old=u['link']
        if body.get('revision',0)!=old.get('revision',0): raise ValueError('关联已变化，请重新打开')
        lex=get_lexeme(db,body['lexeme_id'])
        if lex['revision']!=body.get('lexeme_revision'): raise ValueError('词条已修改，请重新选择词条')
        if lex['language_id']!=u['effective_language_id']: raise ValueError('词条语言须与句子的实际语言一致')
        usage,sense=selection(lex['body'],body.get('usage_id') or None,body.get('sense_id') or None)
        xid=old.get('id') or str(uuid.uuid4())
        db.execute('INSERT INTO lexical_links(id,unit_id,lexeme_id,usage_id,sense_id,notes,language_id,revision) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET lexeme_id=excluded.lexeme_id,usage_id=excluded.usage_id,sense_id=excluded.sense_id,notes=excluded.notes,revision=excluded.revision',
                   (xid,u['id'],lex['id'],usage['id'] if usage else None,sense['id'] if sense else None,text(body.get('notes','')),lid,old.get('revision',0)+1))
        # Older clients that only edit an existing link must not erase its analysis.
        previous=morphology.analysis(db,xid) if old.get('lexeme_id')==lex['id'] else {'component_ref':None}
        if body.get('component_selection') and u['kind']!='morpheme':raise ValueError('请先选择例句中的语素，再关联词条组分')
        morphology.set_analysis(db,xid,{**previous,**{k:v for k,v in body.items() if k!='component_ref'}},lex)
        db.execute('DELETE FROM lexical_reviews WHERE id=?',(xid,))
        return {'ok':True,'id':xid}
    raise ValueError('未知词典操作')


def export_bundle(db,lid,stream=False):
    from corporium import association_rows
    from corporium import dictionary_rows
    native=record_sources.native(db)
    links=[association_rows.portable_link(r) for r in db.execute("SELECT *, 'confirmed' status FROM lexical_links WHERE language_id=?",(lid,))]
    from corporium import streaming_json
    units=streaming_json.UnitMap(db,lid) if stream else {r['id']:gloss_inheritance.export_unit(db,r) for r in db.execute('SELECT u.* FROM corpus_units u JOIN entries e ON e.id=u.entry_id JOIN texts t ON t.id=e.text_id WHERE t.language_id=?',(lid,))}
    if stream:
        db.execute('''INSERT OR IGNORE INTO exchange_units SELECT u.* FROM corpus_units u
            JOIN lexical_links l ON l.unit_id=u.id WHERE l.language_id=?''',(lid,))
        db.execute('''INSERT OR IGNORE INTO exchange_units SELECT p.* FROM corpus_units p
            JOIN exchange_units u ON p.id=u.parent_id''')
        if db.execute('''SELECT 1 FROM lexical_links l WHERE l.language_id=? AND NOT EXISTS
            (SELECT 1 FROM exchange_units u WHERE u.id=l.unit_id) LIMIT 1''',(lid,)).fetchone():
            raise ValueError('用例关联缺少词条或语料单位')
    else:
        for link in links:
            long_tasks.checkpoint(None,'正在整理词典及语料关联…')
            if link['unit_id'] in units:continue
            u=dict(db.execute('SELECT * FROM corpus_units WHERE id=?',(link['unit_id'],)).fetchone())
            units[u['id']]=gloss_inheritance.export_unit(db,u)
            if u['parent_id'] and u['parent_id'] not in units:
                parent=db.execute('SELECT * FROM corpus_units WHERE id=?',(u['parent_id'],)).fetchone()
                if parent:units[parent['id']]=gloss_inheritance.export_unit(db,parent)
    def target_rows(ids):
        ids=list(dict.fromkeys(ids));result={}
        for start in long_tasks.steps(range(0,len(ids),200)):
            batch=ids[start:start+200]
            if native:
                values=dictionary_rows.targets(db,batch,prepare=False)
                for key in batch:
                    if key not in values:raise ValueError('形态关系缺少基本条目')
                    value=values[key];value.pop('language_name',None)
                    result[key]=record_sources.portable_row(value)
            else:
                marks=','.join('?' for _ in batch)
                result.update((r['id'],dict(r)) for r in db.execute('SELECT * FROM dictionary_targets WHERE id IN ('+marks+')',batch))
        return result
    rows=target_rows(r[0] for r in db.execute('SELECT id FROM dictionary_targets WHERE language_id=?',(lid,)))
    rows.update(target_rows(link['lexeme_id'] for link in links if link['lexeme_id'] not in rows))
    extras=[gloss_inheritance.export_body(db,'independent',e) for e in gloss_inheritance.iter_rows(db,db.execute('SELECT d.id,d.language_id,d.revision,n.number library_number FROM dictionary_examples d JOIN example_numbers n ON n.id=d.id AND n.language_id=d.language_id WHERE d.language_id=? ORDER BY n.ordering',(lid,)),'independent',relational=True)]
    if native:
        rows.update(target_rows(r[0] for r in db.execute('''SELECT l.lexeme_id FROM independent_links l
          JOIN dictionary_examples e ON e.id=l.example_id JOIN example_numbers n ON n.id=e.id
          AND n.language_id=e.language_id WHERE e.language_id=? ORDER BY n.ordering,l.position''',(lid,)) if r[0] not in rows))
    else:
        for e in extras:
            for target in json.loads(e['body'])['targets']:
                if target['lexeme_id'] in rows:continue
                r=db.execute('SELECT * FROM dictionary_targets WHERE id=?',(target['lexeme_id'],)).fetchone()
                rows[r['id']]=dict(r)
    # Include the complete base-entry chain for cross-language referenced entries.
    pending=list(rows.values())
    while pending:
        if native:
            from corporium import dictionary_relations
            batch=pending[-200:];del pending[-200:]
            refs=set()
            for kind in ('lexeme','morpheme'):
                ids=[r['id'] for r in batch if r['target_kind']==kind]
                if ids:refs.update(r[1] for r in dictionary_relations.native_edges(db,kind,ids,','.join('?' for _ in ids)))
            added=target_rows(refs-rows.keys());rows.update(added);pending.extend(added.values())
            continue
        body=json.loads(pending.pop()['body']);relation=body.get('relation')
        refs=morphology.word_structure.references(body)|({relation['base_id']} if relation else set())
        for ref in refs-rows.keys():
            base=db.execute('SELECT * FROM dictionary_targets WHERE id=?',(ref,)).fetchone()
            if not base:raise ValueError('形态关系缺少基本条目')
            rows[base['id']]=dict(base);pending.append(dict(base))
    languages={lid}|{r['language_id'] for r in rows.values()}
    types=[dict(t) for t in db.execute('SELECT * FROM writing_types') if t['language_id'] in languages]
    entry_ids={r[0] for r in db.execute('SELECT DISTINCT entry_id FROM exchange_units')} if stream else {u['entry_id'] for u in units.values()}
    example_ids={e['id'] for e in extras}
    cells=[dict(c) for c in db.execute('SELECT * FROM annotation_cells') if (c['owner_kind']=='corpus' and c['record_id'] in entry_ids) or (c['owner_kind']=='independent' and c['record_id'] in example_ids)]
    layer_ids={c['layer_id'] for c in cells}
    layer_defs=[dict(l) for l in db.execute('SELECT * FROM annotation_layers') if l['language_id']==lid or l['id'] in layer_ids]
    tag_languages=languages|{l['language_id'] for l in layer_defs}
    source='corpus_sentence_keys' if record_sources.native(db) else 'entries'
    field='e.language_id' if record_sources.native(db) else "json_extract(e.body,'$.language_id')"
    tag_languages|={r[0] or lid for r in db.execute(f'SELECT DISTINCT {field} FROM {source} e JOIN texts t ON t.id=e.text_id WHERE t.language_id=?',(lid,))}
    link_ids={l['id'] for l in links}
    analyses=[dict(r) for r in db.execute('SELECT id,form_id,features FROM morphology_analyses') if r['id'] in link_ids]
    segments=streaming_json.Rows(db,'''SELECT s.id,s.body,u.entry_id,u.active
        FROM exchange_units u CROSS JOIN unit_segments s ON s.id=u.id
        ORDER BY u.entry_id,u.kind,u.position,u.id''',transform=lambda r:gloss_inheritance.export_segment(db,
        {'id':r['id'],'body':r['body']},unit=r)) if stream else [gloss_inheritance.export_segment(db,r) for r in db.execute('SELECT * FROM unit_segments') if r['id'] in units]
    return {'example_number_next':example_numbering.export_next(db,lid),'gloss_overrides':gloss_inheritance.export_overrides(db,lid),**{t:[dict(r) for r in db.execute('SELECT * FROM '+t) if r['language_id'] in tag_languages] for t in dictionary_organization.TABLES},**morpheme_registry.export_bundle(db,languages,rows),'synonym_links':synonyms.export_bundle(db,languages),'lexicon_version':13,'lexical_reviews':[dict(r) for r in db.execute('SELECT * FROM lexical_reviews') if r['id'] in link_ids],'component_links':[dict(r) for r in db.execute('SELECT * FROM component_links') if r['id'] in link_ids],'category_classes':[c for c in categories.listing(db) if c['language_id'] in tag_languages],'lexemes':[{k:v for k,v in r.items() if k not in ('target_kind','rowid')} for r in rows.values() if r['target_kind']=='lexeme'],'corpus_units':units.values() if stream else list(units.values()),'lexical_links':links,'morphology_analyses':analyses,'unit_segments':segments,'writing_types':types,'dictionary_examples':extras,'annotation_layers':layer_defs,'annotation_cells':cells,'grammar_tags':[r for r in grammar.listing(db) if r['language_id'] in tag_languages]}


def import_bundle(db,bundle,language_map,entry_map,lid,layouts=None):
    from corporium import dictionary_rows
    if layouts is None:
        layouts={}
        for target in language_map.values():
            meta=json.loads(db.execute('SELECT metadata FROM languages WHERE id=?',(target,)).fetchone()[0])
            if meta.get('dictionary_layout') and not db.execute('SELECT 1 FROM lexemes WHERE language_id=?',(target,)).fetchone():layouts[target]=meta['dictionary_layout']
    semantic_map=dictionary_organization.import_bundle(db,bundle,language_map)
    classmap=categories.import_bundle(db,bundle,language_map)
    tagmap=grammar.import_bundle(db,bundle,language_map)
    def remap_features(data):
        try:data['features']=[tagmap[t] for t in data.get('features',[])]
        except KeyError:raise ValueError('形态分析缺少语法标签定义')
    relations={};structures={};sources={};linkmap={}
    xmap={};submap={};umap={r['id']:str(uuid.uuid4()) for r in bundle.get('corpus_units',[])}
    type_map={}
    for t in long_tasks.steps(bundle.get('writing_types',[])):
        target_language=language_map[t['language_id']]
        name=t['name'];n=1
        while db.execute('SELECT 1 FROM writing_types WHERE language_id=? AND name=?',(target_language,name)).fetchone():
            n+=1;name=t['name']+'（导入 '+str(n)+'）'
        new=dictionary_data.mutate(db,'writing-save',dict(name=name,font=t['font'],position=t['position'],space_before=t.get('space_before'),space_after=t.get('space_after')),target_language)
        type_map[t['id']]=new['id']
    for x in long_tasks.steps(bundle.get('lexemes',[])):
        if x['language_id'] not in language_map: raise ValueError('词典缺少引用语言的信息')
        original=record_sources.body(x);data=normalize(original)
        data['created_at']=original.get('created_at')
        try:data['semantic_classes']=[semantic_map[i] for i in data['semantic_classes']]
        except KeyError:raise ValueError('词条缺少语义分类定义')
        structures[x['id']]=data.pop('word_structure',{})
        if data.get('headword_source'):sources[x['id']]=data.pop('headword_source')
        relations[x['id']]=data.pop('relation',None)
        remap_features(data)
        for part in long_tasks.steps([*data['variants'],*data['usages'],*(s for u in data['usages'] for s in u['senses'])]):remap_features(part)
        for o in long_tasks.steps(data['orthographies']):
            if o.get('type_id'):o['type_id']=type_map[o['type_id']]
        for part in long_tasks.steps([*data['orthographies'],*data['variants'],*data['usages'],*(s for u in data['usages'] for s in u['senses'])]):
            old=part['id'];part['id']=str(uuid.uuid4());submap[(x['id'],old)]=part['id']
        paradigms.remap(data,x['id'],submap)
        target_language=language_map[x['language_id']]
        peer_plan=homonyms.plan(db,target_language,x['headword'])
        if data.get('homonym_number') in {p['number'] for p in peer_plan['peers']}:data['homonym_number']=None
        created=mutate(db,'lexeme-save',{'headword':x['headword'],'body':data,'homonym_confirmation':peer_plan['token']},target_language,imported=True)
        xmap[x['id']]=created['id']
    mmap=morpheme_registry.import_bundle(db,bundle,language_map,xmap,submap,classmap,type_map,tagmap,include_components=False,semantic_map=semantic_map)
    xmap.update(mmap)
    for record in bundle.get('morphemes',[]):
        value=json.loads(record['body']);relations[record['id']]=value.get('relation');structures[record['id']]=value.get('word_structure',{})
    for old,relation in long_tasks.steps(relations.items()):
        if not relation:continue
        if relation['base_id'] not in xmap:raise ValueError('形态关系缺少所属基本条目')
        x=get_lexeme(db,xmap[old]);x['body']['relation']={**relation,'base_id':xmap[relation['base_id']]}
        dictionary_rows.write(db,x['target_kind'],x['id'],x['body'],bump=False)
    blank_structure=morphology.word_structure.normalize({})
    for old,structure in long_tasks.steps(structures.items()):
        if structure==blank_structure and old not in sources:continue
        x=get_lexeme(db,xmap[old]);x['body']['word_structure']=morphology.word_structure.remap(structure,old,xmap,submap,classmap,type_map,tagmap)
        if old in sources:x['body']['headword_source']=sources[old]
        dictionary_rows.write(db,x['target_kind'],x['id'],x['body'],bump=False)
    missing_entries={}
    for u in long_tasks.steps(bundle.get('corpus_units',[])):
        if u['kind'] not in ('word','morpheme') or not isinstance(u['position'],int): raise ValueError('词或语素引用格式不正确')
        eid=entry_map.get(u['entry_id']) or missing_entries.setdefault(u['entry_id'],str(uuid.uuid4()))
        if u['parent_id'] and u['parent_id'] not in umap: raise ValueError('语素缺少所属词的引用')
        db.execute('INSERT INTO corpus_units(id,entry_id,kind,parent_id,position,form,gloss,active) VALUES(?,?,?,?,?,?,?,?)',(umap[u['id']],eid,u['kind'],umap.get(u['parent_id']),u['position'],text(u['form']),text(u['gloss']),int(bool(u['active']) and u['entry_id'] in entry_map)))
    for segment in long_tasks.steps(bundle.get('unit_segments',[])):
        if segment['id'] not in umap:raise ValueError('形态片段缺少所属语素')
        data=json.loads(segment['body'])
        if not isinstance(data,dict):raise ValueError('形态片段数据无效')
        db.execute('INSERT INTO unit_segments VALUES(?,?)',(umap[segment['id']],json.dumps(data,ensure_ascii=False)))
    for l in long_tasks.steps(bundle.get('lexical_links',[])):
        if l['unit_id'] not in umap or l['lexeme_id'] not in xmap: raise ValueError('用例关联缺少词条或语料单位')
        linkmap[l['id']]=(str(uuid.uuid4()),l['lexeme_id'])
        db.execute('INSERT INTO lexical_links(id,unit_id,lexeme_id,usage_id,sense_id,notes,language_id,revision) VALUES(?,?,?,?,?,?,?,1)',(linkmap[l['id']][0],umap[l['unit_id']],xmap[l['lexeme_id']],submap[(l['lexeme_id'],l['usage_id'])] if l['usage_id'] else None,submap[(l['lexeme_id'],l['sense_id'])] if l['sense_id'] else None,text(l['notes']),lid))
    for r in long_tasks.steps(bundle.get('lexical_reviews',[])):
        if r['id'] not in linkmap:raise ValueError('待核对记录缺少词典关联')
        db.execute('INSERT INTO lexical_reviews VALUES(?,?)',(linkmap[r['id']][0],text(r['reason'])))
    from functools import lru_cache
    @lru_cache(maxsize=512)
    def imported_target(oldlex):return get_lexeme(db,xmap[oldlex])
    for a in long_tasks.steps(bundle.get('morphology_analyses',[])):
        if a['id'] not in linkmap:raise ValueError('形态分析缺少用例关联')
        newlink,oldlex=linkmap[a['id']];data={'features':json.loads(a['features'])}
        remap_features(data)
        if a.get('form_id'):
            if (oldlex,a['form_id']) not in submap:raise ValueError('形态分析缺少形式记录')
            data['form_id']=submap[(oldlex,a['form_id'])]
        morphology.set_analysis(db,newlink,data,imported_target(oldlex))
    for r in long_tasks.steps(bundle.get('component_links',[])):
        if r['id'] not in linkmap:raise ValueError('组分关联缺少词典关联')
        newlink,oldlex=linkmap[r['id']]
        ref=morphology.component_links.remap(json.loads(r['body']),oldlex,xmap,submap,classmap,type_map,tagmap)
        morphology.component_links.write(db,newlink,ref)
    emap={};independent_units={}
    imported_examples=example_numbering.import_examples(bundle)
    for e in long_tasks.steps(imported_examples):
        data=json.loads(e['body'])
        for t in long_tasks.steps(data['targets']):
            old=t['lexeme_id'];t['lexeme_id']=xmap[old]
            remap_features(t)
            if t.get('component_ref'):t['component_ref']=morphology.component_links.remap(t['component_ref'],old,xmap,submap,classmap,type_map,tagmap)
            for key in long_tasks.steps(('usage_id','sense_id','form_id')):
                if t.get(key):t[key]=submap[(old,t[key])]
        target_language=language_map[e['language_id']]
        if 'library_number' in e:example_numbering.prepare_import(db,target_language,e['library_number'])
        created=dictionary_data.mutate(db,'example-save',dict(body=data),target_language);emap[e['id']]=created['id']
        for a,b in long_tasks.steps(zip(data.get('words',[]),created['body']['words'])):
            if a.get('annotation_id'):independent_units[a['annotation_id']]=b['annotation_id']
    if bundle.get('example_number_next') is not None:example_numbering.advance(db,lid,bundle['example_number_next'])
    lmap={}
    for l in long_tasks.steps(bundle.get('annotation_layers',[])):
        config={k:v for k,v in l.items() if k not in ('id','revision')}
        if config.get('dictionary_field','').startswith('writing:'):
            writing=type_map.get(config['dictionary_field'][8:])
            if writing:config['dictionary_field']='writing:'+writing
            else:config['_unavailable_dictionary_field']=True
        elif config.get('dictionary_field','').startswith('tag:'):config['_unavailable_dictionary_field']=True
        new=annotations.mutate(db,'layer-save',config,language_map[l['language_id']]);lmap[l['id']]=new['id']
    for c in long_tasks.steps(bundle.get('annotation_cells',[])):
        if c['owner_kind']=='corpus':
            rid=entry_map.get(c['record_id']) or missing_entries.get(c['record_id']);uid=umap.get(c['unit_id'])
        else:
            rid=emap.get(c['record_id']);uid=independent_units.setdefault(c['unit_id'],str(uuid.uuid4()))
        if c['unit_id']==annotations.SENTENCE:uid=annotations.SENTENCE
        if not rid or not uid or c['layer_id'] not in lmap:raise ValueError('附加标注缺少所属例句、词或标注层')
        db.execute('INSERT INTO annotation_cells VALUES(?,?,?,?,?,?,1)',(str(uuid.uuid4()),c['owner_kind'],rid,uid,lmap[c['layer_id']],text(c['value'])))
    morpheme_registry.import_components(db,bundle,xmap,mmap,submap,classmap,type_map,tagmap)
    from corporium import dictionary_layout
    dictionary_layout.remap_import(db,layouts,semantic_map,classmap,xmap)
    synonyms.import_bundle(db,bundle,language_map,xmap,mmap,submap)
    from corporium import dictionary_expressions
    dictionary_expressions.import_bundle(db,bundle,language_map,{**xmap,**mmap},submap,entry_map,emap,type_map)
    gloss_inheritance.import_overrides(db,bundle,entry_map,emap,umap,independent_units,linkmap)
    validate_links(db)
    return {'writing_types':type_map,'examples':emap,'lexemes':xmap,'morphemes':mmap,'subparts':submap,'units':umap,'independent_units':independent_units}


def auto_gloss_key(value,lookup,features=()):
    """Only a trailing run of registered, ordinary tags is an unordered bundle.

    Complex structures remain ordered and opaque. Never flatten affixes, infixes,
    relational arguments or bracketed groups into inherent features.
    """
    value=re.sub(r'[;:\\]', '.', corpus.script_spelling(value))
    if any(c in value for c in '-=+<>[](){}'):
        return ('structured',value,tuple(sorted(set(features))))
    parts=value.split('.')
    # A person number can directly precede a registered tag (3SG, 3sg).
    # Preserve full registered spellings and underscore-connected tag atoms.
    expanded=[]
    for atom in parts:
        person=re.fullmatch(r'([0-9]+)([A-Za-z][A-Za-z0-9_]*)',atom)
        if atom.casefold() not in lookup and person and person[2].casefold() in lookup:expanded.extend(person.groups())
        else:expanded.append(atom)
    parts=expanded
    tags=[]
    while parts and parts[-1].casefold() in lookup:
        tags.append(lookup[parts.pop().casefold()])
    # Deduplicate inherited declarations, not repeated tags in the actual gloss.
    tags.extend(f for f in set(features) if f not in tags)
    return ('ordinary', sense_gloss.join(parts), tuple(sorted(tags)))


def morpheme_citation_match(kind,source,spelling):
    """Citation-edge markers are not part of an explicitly segmented surface unit."""
    if kind!='morpheme':return False
    key=lambda value:unicodedata.normalize('NFC',value).strip('-=.')
    return bool(key(source)) and key(source)==key(spelling)


def auto_match_options(text_id,ignore_symbols,ignore_position):
    if not isinstance(ignore_symbols,str) or any(c not in '-=.' for c in ignore_symbols) or ignore_position not in ('edges','all'):
        raise ValueError('忽略词形标记的设置无效')
    return text_id,''.join(c for c in '-=.' if c in ignore_symbols),ignore_position


def auto_definitions(target,lookup,tag_names):
    """Generate the ordered dictionary senses and realizations used by both readers."""
    from corporium import multipart_forms

    body=target['body']
    labels={(u['id'],s['id']):f'{ui}.{si}' for ui,u in enumerate(paradigms.usages(body),1)
            for si,s in enumerate(u['senses'],1)}
    gloss_key=lambda gloss,features:auto_gloss_key(gloss,lookup,features)
    for usage,sense,form in paradigms.matching_candidates(body,target['headword'],gloss_key):
        if not sense['short_gloss']:continue
        spelling=form['form'] if form else target['headword']
        features=list(dict.fromkeys([*body.get('features',[]),*usage.get('features',[]),*sense.get('features',[]),
                                    *(form.get('features',[]) if form else [])]))
        reason='词形一致；简短释义「'+sense['short_gloss']+'」'+('＋固有特征 '+', '.join(tag_names[f] for f in features) if features else '')+' 完整匹配'
        if form:reason+='；使用已登记形式「'+spelling+'」'
        yield gloss_key(sense['short_gloss'],features),multipart_forms.forms(form or body,spelling),dict(
            target_kind=target['target_kind'],lexeme_id=target['id'],lexeme_revision=target['revision'],
            headword=target['headword'],homonym_number=body.get('homonym_number'),usage_id=usage['id'],
            pos=usage['pos'],sense_id=sense['id'],form_id=form['id'] if form else None,
            match_reason=reason,matched_form=spelling,short_gloss=sense['short_gloss'],
            sense_label=labels[usage['id'],sense['id']],definition=sense.get('definition',''))


def auto_match_choices(candidates,relaxed):
    identity=lambda c:(c['lexeme_id'],c['usage_id'],c['sense_id'],c['form_id'])
    exact_ids={identity(c) for c in candidates}
    possible=[c for c in relaxed if identity(c) not in exact_ids]
    if not possible:
        # Multiple exact realizations of one sense can yield a sense-only link.
        grouped={}
        for candidate in candidates:
            key=(candidate['lexeme_id'],candidate['usage_id'],candidate['sense_id'])
            if key in grouped:
                candidate={**grouped[key],'form_id':None,'match_reason':'词形与完整标注唯一匹配此义项；具体形式有多个候选，未细分形式'}
            grouped[key]=candidate
        candidates=list(grouped.values())
    return candidates,possible


def auto_link_plan(db,lid,text_id='',ignore_symbols='-=.',ignore_position='edges',*,review=False,prepare_index=False,_owners=None,_collect_owners=False,_persistent=True,_sink=None,_numbering=None,_cache_stage=False):
    """Canonically equivalent forms plus complete gloss/features, scoped by language."""
    if not db.in_transaction:db.execute('BEGIN')
    if not db.execute('SELECT 1 FROM languages WHERE id=?',(lid,)).fetchone():
        raise ValueError('请先选择一个语言，再批量关联')
    if text_id and text_id!='@independent' and not db.execute('SELECT 1 FROM texts WHERE id=? AND language_id=?',(text_id,lid)).fetchone():
        raise ValueError('文本不属于当前语言，请重新选择')
    options=auto_match_options(text_id,ignore_symbols,ignore_position)
    _,ignore_symbols,ignore_position=options
    # Compare equivalent Unicode spellings (e.g. ǰ and j + combining caron)
    # without rewriting source forms, segmentation references or dictionary data.
    from functools import lru_cache
    from corporium import auto_match_sources
    from corporium import replacement_preview
    from corporium import auto_preview_store
    if review and (cached:=replacement_preview.latest_auto_match(db,lid,options)) is not None:return auto_preview_store.public(cached)
    if review and _persistent:
        from corporium import auto_persistent
        committed=_cache_stage and prepare_index and auto_persistent.prepare_committed(db,lid,options)
        durable=auto_persistent.plan(db,lid,options,prepare_index=prepare_index,committed=committed)
        if durable is not None:return auto_preview_store.public(durable)
    @lru_cache(maxsize=4096)
    def form_key(value):return unicodedata.normalize('NFC',corpus.plain(value))
    translation=str.maketrans('', '', ignore_symbols)
    def stripped(value):
        value=form_key(value)
        return (value.strip(ignore_symbols) if ignore_position=='edges' else value.translate(translation)) if ignore_symbols else value
    from corporium import multipart_forms
    multipart_catalog=multipart_forms.Catalog()
    multipart_suggestions=[];multipart_warnings=[]
    index={};relaxed={}
    tag_rows=grammar.listing(db)
    tag_names={t['id']:t['symbol'] for t in tag_rows}
    lookups={}
    for t in tag_rows:
        for name in [t['symbol'],*t['aliases']]:lookups.setdefault(t['language_id'],{})[name.casefold()]=t['id']
    word=auto_match_sources.word_cache(db,_pinned=True)
    native=record_sources.native(db)
    indexed=None
    if native and prepare_index:
        from corporium import auto_match_index
        indexed=auto_match_index.rows(db,lid,options,tag_rows,lookups,tag_names,word,owners=_owners,account_owners=_collect_owners,numbering=_numbering,sink=_sink)
    source_keys=auto_match_sources.source_forms(db,lid,text_id,word,stripped) if native and indexed is None else None
    targets=auto_match_sources.catalog(db,source_keys,stripped,narrow=text_id in ('','@independent')) if indexed is None else ()
    for target in targets:
        language=target['language_id']
        for gloss,parts,candidate in auto_definitions(target,lookups.get(language,{}),tag_names):
            spelling=candidate['matched_form']
            normalized=stripped(spelling)
            if source_keys is not None and not parts and not any(normalized in scope.get(language,()) for scope in source_keys.values()):continue
            key=(language,form_key(spelling),gloss)
            index.setdefault(key,[]).append(candidate)
            if parts:
                multipart_catalog.add(language,gloss,parts,candidate,target['body'])
                alias=(key[0],form_key(multipart_forms.lookup(parts)),key[2])
                if alias!=key:index.setdefault(alias,[]).append(candidate)
            if normalized:relaxed.setdefault((key[0],normalized,key[2]),[]).append(candidate)
    indexed_spans=None
    if indexed is not None:
        from corporium import multipart_index
        multipart_catalog=multipart_index.catalog(db,lookups,tag_names)
        if multipart_catalog:
            indexed_spans=multipart_index.Spans(db,lid,text_id,word,multipart_catalog,
                lambda lang,g:auto_gloss_key(g,lookups.get(lang,{})),owners=_owners)
            multipart_suggestions,multipart_warnings=indexed_spans.selected()
            indexed=indexed_spans.rows(indexed)
    # Index preparation can change the disposable schema. Establish eligibility
    # only after that work, against the snapshot the review will actually bind.
    spool=_collect_owners or review and replacement_preview.snapshot(db) is not None
    matches=[] if _sink is None else _sink;ambiguous=[];suggestions=[];linked=0
    owner_linked=Counter()
    candidate_forms=defaultdict(set)
    if source_keys is not None and not multipart_catalog:
        for language,form,_ in index:candidate_forms[language].add(stripped(form))
        for language,form,_ in relaxed:candidate_forms[language].add(form)

    @lru_cache(maxsize=8192)
    def independent_form_may_match(language,form):
        return bool(candidate_forms[language] & {stripped(form),stripped(clean(form))})

    def has_matches(kind):
        return source_keys is None or multipart_catalog or any(
            candidate_forms[language]&forms for language,forms in source_keys[kind].items())
    def legacy_corpus():
        cursor=db.execute("SELECT e.id,e.revision entry_revision,e.body,e.position sentence_position,t.title FROM entries_documents e JOIN texts t ON t.id=e.text_id WHERE t.language_id=? AND (?='' OR t.id=?) ORDER BY t.id,e.position",(lid,text_id,text_id))
        while batch:=cursor.fetchmany(200):
            grouped=defaultdict(list)
            # Read only matching inputs, once per bounded batch, in the same
            # per-sentence order as the original individual unit queries.
            for u in db.execute("SELECT u.id,u.entry_id,u.revision,u.kind,u.parent_id,u.position,u.form,u.gloss,l.id link_id FROM corpus_units u LEFT JOIN lexical_links l ON l.unit_id=u.id WHERE u.active=1 AND u.entry_id IN ("+','.join('?' for _ in batch)+') ORDER BY u.entry_id,u.kind DESC,u.position,u.id',[e['id'] for e in batch]):grouped[u['entry_id']].append(dict(u))
            for entry in batch:
                long_tasks.checkpoint(None,'正在逐句匹配词典…')
                body=json.loads(entry['body']);units=grouped[entry['id']]
                parents={u['id']:u for u in units if u['kind']=='word'}
                # Stored unit labels are flattened for identity/indexing. Recover
                # scripted glosses and discontinuous infix hosts from the source,
                # only for affected words; keep the ordinary scan and IDs intact.
                semantic={}
                for parent in parents.values():
                    word=body['words'][parent['position']]
                    if '<' in word['form'] or '#' in word['form'] or '#' in word['gloss']:
                        semantic[parent['id']]=analyze(dict(ipa='',translation='',words=[dict(word)]))['words'][0].get('morphemes',[])
                yield {**dict(entry),'effective_language_id':body.get('language_id') or lid},body,units,semantic

    def independent_units(example,wi,w,refs,effective):
        for unit,aliases in auto_match_sources.independent_slots(w):
            key=unit['key'];whole=key=='@word'
            match_form=unit.get('lookup_form',unit['form']);match_gloss=unit.get('display_gloss',unit['gloss'])
            choices=matching(effective,match_form,match_gloss)
            if not any(choices):continue
            keys=(key,*aliases)
            rid=example['id'];revision=example['revision']
            extra={'coverage':[f'independent:{rid}:{wi}:'+k for k in unit.get('members',[key])]} if multipart_catalog and not whole else {}
            yield dict(id=f'independent:{rid}:{wi}:{key}',entry_id=rid,entry_revision=revision,revision=revision,
                kind='word' if whole else 'morpheme',parent_id=None,position=wi,form=unit['form'],gloss=unit['gloss'],
                display_form=unit.get('display_form',unit['form']),match_form=match_form,match_gloss=match_gloss,
                choices=choices,sentence_position=example['sentence_position'],
                title='独立例句库',link_id=any((wi,k) in refs for k in keys),owner_kind='independent',
                effective_language_id=effective,source_word=w,source_unit=unit,**extra)

    def source_rows():
        if text_id!='@independent' and has_matches('corpus'):
            entries=auto_match_sources.corpus_batches(db,lid,text_id,word,bool(multipart_catalog)) if native else legacy_corpus()
            for entry,body,units,semantic in entries:
                metadata={k:entry[k] for k in ('entry_revision','sentence_position','title','effective_language_id')}
                if multipart_catalog:
                    proposed,notes=multipart_forms.proposal_rows(db,'corpus',entry['id'],body,units,multipart_catalog,lid,
                        lambda lang,g:auto_gloss_key(g,lookups.get(lang,{})),metadata)
                    multipart_suggestions.extend(proposed);multipart_warnings.extend(notes)
                for u,duplicate,(match_form,match_gloss,display_form) in auto_match_sources.corpus_slots(units,semantic,body if not native else None):
                    choices=matching(entry['effective_language_id'],match_form,match_gloss)
                    if not any(choices):continue
                    yield {**u,**metadata,'match_form':match_form,'match_gloss':match_gloss,'choices':choices,
                           'display_form':display_form,'link_id':u['link_id'] or duplicate and duplicate['link_id']}
        if text_id in ('','@independent') and has_matches('independent'):
            if native and not multipart_catalog:
                for row,w,refs in auto_match_sources.independent_batches(db,lid,word,independent_form_may_match):
                    yield from independent_units(row,row['position'],w,refs,row['effective_language_id'])
                return
            examples=auto_match_sources.independent_bodies(db,lid) if native else (
                (row,independent_links.source_body(db,row['id'],json.loads(row['body'])))
                for row in db.execute('SELECT * FROM dictionary_examples_documents WHERE language_id=? ORDER BY rowid',(lid,)))
            for number,(example,data) in enumerate(long_tasks.steps(examples),1):
                data=analyze(data)
                refs={(r['word'],r['key']) for t in data['targets']
                      if (r:=t.get('segmentation_ref')) and not r.get('detached')}
                if multipart_catalog:
                    proposed,notes=multipart_forms.proposal_rows(db,'independent',example['id'],data,[],multipart_catalog,lid,
                        lambda lang,g:auto_gloss_key(g,lookups.get(lang,{})),dict(entry_revision=example['revision'],sentence_position=number,title='独立例句库'))
                    multipart_suggestions.extend(proposed);multipart_warnings.extend(notes)
                example={**dict(example),'sentence_position':number}
                for wi,w in enumerate(data['words']):
                    yield from independent_units(example,wi,w,refs,data.get('language_id') or lid)
    choices=OrderedDict();choice_bytes=0
    def matching(effective,form,gloss):
        nonlocal choice_bytes
        key=(effective,form,gloss);saved=choices.get(key)
        if saved is not None:choices.move_to_end(key);return saved[:2]
        if not form.strip() or boundary_count(form):return [],[]
        normalized=stripped(form) if ignore_symbols else ''
        if source_keys is not None and not multipart_catalog and stripped(form) not in candidate_forms[effective]:return [],[]
        gloss_key=auto_gloss_key(gloss,lookups.get(effective,{}))
        candidates,possible=auto_match_choices(index.get((effective,form_key(form),gloss_key),[]),
            relaxed.get((effective,normalized,gloss_key),[]) if normalized else ())
        size=256+4*sum(map(len,key))+64*(len(candidates)+len(possible))
        if size<=4*1024**2:
            while choices and (len(choices)>=4096 or choice_bytes+size>4*1024**2):choice_bytes-=choices.popitem(last=False)[1][2]
            choices[key]=(candidates,possible,size);choice_bytes+=size
        return candidates,possible
    for r in indexed if indexed is not None else source_rows():
        if isinstance(r,int):
            if _collect_owners and hasattr(r,'owner'):owner_linked[r.kind,r.owner]+=int(r)
            linked+=r;continue
        effective=r['effective_language_id']
        candidates,possible=r['choices']
        if r.get('link_id'):
            if _collect_owners:owner_linked[r.get('owner_kind','corpus'),r['entry_id']]+=1
            linked+=1;continue
        item={k:r[k] for k in ('entry_id','entry_revision','kind','form','gloss','title','sentence_position')}
        item.update(unit_id=r['id'],unit_revision=r['revision'],effective_language_id=effective,display_form=r.get('display_form',r['form']),display_gloss=r.get('match_gloss',r['gloss']))
        if r.get('coverage'):item['coverage']=r['coverage']
        if r.get('owner_kind'):
            from corporium import segmentation
            ref=r.get('segmentation_ref') or segmentation.reference(r['source_word'],r['position'],r['source_unit'])
            if not spool:
                from corporium import word_values
                ref=word_values._copy(ref)
            item.update(owner_kind=r['owner_kind'],segmentation_ref=ref)
        if possible:
            # Exact forms must not hide eligible marked alternatives, or be
            # applied by the strict batch button while those remain unresolved.
            match_form=r.get('match_form',r['form'])
            for c,is_relaxed in [(c,False) for c in candidates]+[(c,True) for c in possible]:
                candidate={**item,**c,'normalized_form':stripped(match_form)}
                candidate['default_selected']=len(candidates)+len(possible)==1
                if is_relaxed:
                    removed=''.join(ch for ch in ignore_symbols if c['matched_form'].count(ch)>stripped(c['matched_form']).count(ch) or match_form.count(ch)>stripped(match_form).count(ch))
                    candidate['match_reason']='忽略标记 '+removed+'（'+('仅首尾' if ignore_position=='edges' else '包含内部')+'）：词典「'+c['matched_form']+'」与语料「'+r['form']+'」均为「'+stripped(match_form)+'」；简短释义与适用特征完整匹配，须人工确认'
                else:candidate['match_reason']+='；另有忽略标记的候选，请核对选择'
                candidate['candidate_id']=hashlib.sha256(json.dumps([r['id'],c['lexeme_id'],c['usage_id'],c['sense_id'],c['form_id']],ensure_ascii=False).encode()).hexdigest()
                suggestions.append(candidate)
            continue
        if not candidates:continue
        if len(candidates)==1:
            if spool and isinstance(matches,list) and len(matches)>=auto_preview_store.THRESHOLD:
                matches=auto_preview_store.Matches(matches)
            if hasattr(matches,'append_ordered') and '_match_position' in r:
                matches.append_ordered(item,candidates[0],r['_match_position'],r['_match_ordinal'])
            elif isinstance(matches,auto_preview_store.Matches):matches.append(item,candidates[0])
            else:matches.append({**item,**candidates[0]})
        else: ambiguous.append({**item,'candidates':candidates})
    multipart_forms.finish_plan(matches,ambiguous,suggestions,multipart_suggestions,durable_phases=_collect_owners)
    payload=dict(language_id=lid,text_id=text_id,matches=matches,ambiguous=ambiguous,already_linked=linked,suggestions=suggestions,ignore_symbols=ignore_symbols,ignore_position=ignore_position)
    if multipart_warnings:payload['multipart_warnings']=multipart_warnings
    if _collect_owners:
        payload['_owner_linked']=owner_linked
        return payload
    if review and auto_preview_store.remember(db,lid,payload,options):return auto_preview_store.public(payload)
    if isinstance(matches,auto_preview_store.Matches):payload['matches']=list(matches)
    if review and replacement_preview.store(db,'auto-match',lid,payload,None,options):return payload
    return sign_auto_plan(payload)


def sign_auto_plan(payload):
    # Keep the exact canonical token while letting the native JSON encoder
    # handle each occurrence. Never allocate a second full preview document.
    from corporium.auto_review_pages import Category
    digest=hashlib.sha256();encoder=json.JSONEncoder(sort_keys=True,ensure_ascii=False)
    digest.update(b'{')
    for i,key in enumerate(sorted(payload)):
        if i:digest.update(b', ')
        digest.update(encoder.encode(key).encode());digest.update(b': ');value=payload[key]
        if isinstance(value,(list,Category)):
            digest.update(b'[')
            for n,item in enumerate(value):
                if n:digest.update(b', ')
                digest.update(encoder.encode(item).encode())
            digest.update(b']')
        else:digest.update(encoder.encode(value).encode())
    digest.update(b'}')
    payload['token']=digest.hexdigest()
    return payload
