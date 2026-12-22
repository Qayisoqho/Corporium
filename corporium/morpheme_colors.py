"""Read-only paired display ranges from actual segmentation and dictionary links."""
import re
from collections import defaultdict
from functools import lru_cache

STRIP=' \t\r\n«»“”".,;:!?…。，；：！？'
COLORED_TYPES={'affix','clitic','infix','circumfix','connector','multipart'}


def plain_map(raw):
    """Mirror corpus.plain/clean while retaining source code-point positions."""
    return _short_plain_map(raw) if len(raw)<=64 else _plain_map(raw)


def _plain_map(raw):
    if '#' not in raw and '\\' not in raw:
        start=len(raw)-len(raw.lstrip(STRIP))
        end=len(raw.rstrip(STRIP))
        return raw[start:end],tuple((i,i+1) for i in range(start,end))
    text=[];positions=[];at=0
    for match in re.finditer(r'#(?:sub|sup|super)\[([^\[\]]*)\]',raw):
        text.extend(raw[at:match.start()]);positions.extend((i,i+1) for i in range(at,match.start()))
        text.extend(match[1]);positions.extend([(match.start(),match.end())]*len(match[1]));at=match.end()
    text.extend(raw[at:]);positions.extend((i,i+1) for i in range(at,len(raw)))
    value=''.join(text);out=[];mapping=[];at=0
    for match in re.finditer(r'\\([\\"\[\]#~?])',value):
        out.extend(value[at:match.start()]);mapping.extend(positions[at:match.start()])
        out.append(match[1]);mapping.append((positions[match.start()][0],positions[match.end()-1][1]));at=match.end()
    out.extend(value[at:]);mapping.extend(positions[at:]);text=''.join(out)
    left=len(text)-len(text.lstrip(STRIP));right=len(text.rstrip(STRIP))
    return text[left:right],tuple(mapping[left:right])


_short_plain_map=lru_cache(maxsize=1024)(_plain_map)


def ranges(fragments,mapping):
    return [[mapping[f['start']][0],mapping[f['end']-1][1]] for f in fragments if 0<=f['start']<f['end']<=len(mapping)]


def tone(_unit,link):
    """Only a saved dictionary type supplies color; segmentation supplies ranges."""
    if not link:return 'base'
    entry_type=link['entry_type']
    if entry_type=='affix' and 'affix_position' in link.keys() and link['affix_position'] in ('infix','circumfix'):return link['affix_position']
    return entry_type if entry_type in COLORED_TYPES else 'base'


def target_types(db,ids):
    from corporium import record_sources
    catalog={};targets=list(set(ids))
    for start in range(0,len(targets),400):
        batch=targets[start:start+400];marks=','.join('?' for _ in batch)
        for table in ('lexemes','morphemes'):
            kind=record_sources.KINDS[table]
            if record_sources.native(db):
                sql=f'''SELECT s.id,s.language_id,COALESCE(t.value,'unspecified') entry_type,p.value affix_position
                  FROM {table} s LEFT JOIN dictionary_value_rows t ON t.target_kind=? AND t.target_id=s.id AND t.parent=0 AND t.slot='entry_type'
                  LEFT JOIN dictionary_value_rows p ON p.target_kind=? AND p.target_id=s.id AND p.parent=0 AND p.slot='affix_position'
                  WHERE s.id IN ({marks})'''
                rows=db.execute(sql,[kind,kind,*batch])
            else:
                rows=db.execute("SELECT id,language_id,COALESCE(json_extract(body,'$.entry_type'),'unspecified') entry_type,json_extract(body,'$.affix_position') affix_position FROM "+table+' WHERE id IN ('+marks+')',batch)
            for row in rows:catalog[row['language_id'],row['id']]=row
    return catalog


def prepare(db,ids):
    """Operation-local display data for at most one batch of sentence cards."""
    rows=defaultdict(list);targets=set()
    if not ids:return dict(rows=rows,catalog={})
    sql='''SELECT u.entry_id,COALESCE(p.position,u.position) word_position,u.position morph_position,u.kind,l.lexeme_id
        FROM corpus_units u LEFT JOIN corpus_units p ON p.id=u.parent_id JOIN lexical_links l ON l.unit_id=u.id
        WHERE u.entry_id IN ('''+','.join('?' for _ in ids)+''') AND u.active=1 AND (p.id IS NULL OR p.active=1)
        ORDER BY CASE WHEN u.kind='morpheme' THEN 1 ELSE 0 END,u.id'''
    for row in db.execute(sql,ids):rows[row['entry_id']].append(row);targets.add(row['lexeme_id'])
    return dict(rows=rows,catalog=target_types(db,targets))


def attach(db,body,kind,rid,lid,prepared=None):
    words=body.get('words',[]);links={};whole=set()
    if kind=='corpus':
        sql="""SELECT COALESCE(p.position,u.position) word_position,u.position morph_position,u.kind,l.lexeme_id
        FROM corpus_units u LEFT JOIN corpus_units p ON p.id=u.parent_id
        JOIN lexical_links l ON l.unit_id=u.id
        WHERE u.entry_id=? AND u.active=1 AND (p.id IS NULL OR p.active=1)
        ORDER BY CASE WHEN u.kind='morpheme' THEN 1 ELSE 0 END,u.id"""
        rows=prepared['rows'].get(rid,[]) if prepared is not None else list(db.execute(sql,(rid,)))
        catalog=prepared['catalog'] if prepared is not None else target_types(db,(r['lexeme_id'] for r in rows))
        for row in rows:
            target=catalog.get((lid,row['lexeme_id']))
            if target is None:continue
            r={**dict(row),'entry_type':target['entry_type'],'affix_position':target['affix_position']}
            index=r['word_position']
            if not 0<=index<len(words):continue
            if r['kind']=='word':whole.add(index)
            units=words[index].get('morphemes',[])
            pos=r['morph_position'] if r['kind']=='morpheme' else 0 if len(units)==1 else -1
            if 0<=pos<len(units):links[index,units[pos]['key']]=r
    else:
        targets=[t for t in body.get('targets',[]) if t.get('segmentation_ref') and not t.get('segmentation_review') and not t['segmentation_ref'].get('detached')]
        catalog=prepared['catalog'] if prepared is not None else target_types(db,(t['lexeme_id'] for t in targets))
        for t in targets:
            ref=t['segmentation_ref'];index=ref['word'];link=catalog.get((lid,t['lexeme_id']))
            if not link or not 0<=index<len(words):continue
            units=words[index].get('morphemes',[]);key=ref['key']
            if key=='@word':whole.add(index)
            if key=='@word' and len(units)==1:key=units[0]['key']
            links[index,key]=link
    for index,w in enumerate(words):
        w['morph_colors']=[]
        w['dictionary_linked']=index in whole
        if w.get('infix_ambiguous'):continue
        _,fm=plain_map(w['form']);_,gm=plain_map(w['gloss'])
        for unit in w.get('morphemes',[]):
            link=links.get((index,unit['key']))
            w['morph_colors'].append(dict(key=unit['key'],tone=tone(unit,link),linked=link is not None,form=ranges(unit.get('fragments',[]),fm),gloss=ranges(unit.get('gloss_fragments',[]),gm)))
        w['dictionary_linked']=w['dictionary_linked'] or bool(w['morph_colors']) and all(c['linked'] for c in w['morph_colors'])
    attach_reduplication(body)
    complete_reduplication_links(body)


def complete_reduplication_links(body):
    """Resolve complete reduplicant words from their current linked base spans."""
    words=body.get('words',[])
    if not any(w.get('redup_colors') for w in words):return
    resolved=[];entire=[];candidates=set()
    for w in words:
        _,fm=plain_map(w['form'])
        entire.append([[fm[0][0],fm[-1][1]]] if fm else [])
        resolved.append([span for c in w['morph_colors'] if c['linked'] for span in c['form']])
        if w['dictionary_linked'] or not w.get('redup_colors'):continue
        sources=[span for c in w['redup_colors'] for span in c['form']]
        required=[c for c in w['morph_colors'] if not covered(c['form'],sources)]
        # A mixed word is complete when its non-reduplicant units are linked.
        w['dictionary_linked']=bool(required) and all(c['linked'] for c in required)
        if (not required and w['morph_colors']) or covered(entire[-1],sources):candidates.add(len(resolved)-1)
    if not candidates:return
    for i,w in enumerate(words):
        if w['dictionary_linked']:resolved[i].extend(entire[i])
    from corporium import reduplication
    info=body.get('reduplication_info') or reduplication.describe(body)
    pending=[]
    for relation in info.get('relations',[]):
        if relation['review']:continue
        source,base=relation['source_word'],relation['base_word']
        _,sm=plain_map(words[source]['form']);_,bm=plain_map(words[base]['form'])
        pending.append((source,ranges(relation['source']['fragments'],sm),base,ranges(relation['base']['fragments'],bm)))
    # Resolve chains in either word order, with no recursion or persistent cache.
    # A base must cover the exact endpoint, not merely some other linked affix.
    while pending:
        waiting=[]
        for source,spans,base,base_spans in pending:
            if not covered(base_spans,resolved[base]):
                waiting.append((source,spans,base,base_spans));continue
            resolved[source].extend(spans)
            if source in candidates:
                units=[span for c in words[source]['morph_colors'] for span in c['form']] or entire[source]
                if covered(units,resolved[source]):
                    words[source]['dictionary_linked']=True
                    resolved[source].extend(entire[source]);candidates.remove(source)
        if len(waiting)==len(pending):break
        pending=waiting


def covered(fragments,sources):
    """Every part must lie inside confirmed source ranges, including infixes."""
    if not fragments:return False
    for start,end in fragments:
        at=start
        for left,right in sorted(sources):
            if left>at:break
            if right>at:at=right
            if at>=end:break
        if at<end:return False
    return True


def attach_reduplication(body):
    """Read-only source overlays, independent of dictionary-link classification.

    A tilde is only a candidate. Stale relations supply no display ranges, and
    gloss ranges require an unambiguous current alignment, never the tag name.
    """
    from corporium import reduplication
    words=body.get('words',[])
    for w in words:w.pop('redup_colors',None)
    if not body.get('reduplications'):return
    info=body.get('reduplication_info') or reduplication.describe(body)
    for relation in info['relations']:
        if relation['review']:continue
        w=words[relation['source_word']];ref=relation['source']
        _,fm=plain_map(w['form']);gloss,gm=plain_map(w['gloss'])
        fragments=ref['fragments'];gloss_fragments=[]
        if ref['key']=='@word':gloss_fragments=[dict(start=0,end=len(gloss),text=gloss)] if gloss else []
        elif not w.get('infix_ambiguous'):
            unit=next((u for u in [*w.get('morphemes',[]),*w.get('segments',[])] if u['key']==ref['key']),None)
            if unit:gloss_fragments=unit.get('gloss_fragments',[])
        w.setdefault('redup_colors',[]).append(dict(key=ref['key'],tone='reduplication',
            form=ranges(fragments,fm),gloss=ranges(gloss_fragments,gm),
            fragments=fragments,gloss_fragments=gloss_fragments))
