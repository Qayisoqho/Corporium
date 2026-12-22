"""Sentence pages and explicit choices over the existing immutable link review.

No research bodies or duplicate review documents are persisted. Large reviews
page their typed owner/order relations; only visible sentence bodies expand.
"""
from collections import OrderedDict
import re
from corporium import annotations
from corporium import auto_preview_store
from corporium import auto_link_update
from corporium import languages
from corporium import lexicon
from corporium import long_tasks

CODES={'m':'matches','a':'ambiguous','s':'suggestions','w':'multipart_warnings'}
FALLBACK=OrderedDict()


def owner_kind(row):return row.get('owner_kind') or row.get('multipart_group',{}).get('kind') or ('independent' if row.get('kind')=='independent' else 'corpus')


def saved(db,lid,token,options=None):
    result=auto_preview_store.lookup(db,lid,token,options)
    if result is None:
        from corporium import replacement_preview
        result=replacement_preview.AUTO_MATCH_CACHE.get((replacement_preview.snapshot(db),'auto-match',lid,token))
        if result is not None and options is not None and result[2]!=options:result=None
    if result is None and isinstance(token,str) and re.fullmatch('[0-9a-f]{64}',token) and options is not None:
        # Legacy/complex reviews can legitimately be uncached. Revalidate the
        # original full digest, as the established apply path already does.
        from corporium import auto_match_index
        plan=lexicon.auto_link_plan(db,lid,*options,prepare_index=auto_match_index.available(db))
        if plan['token']==token:return plan
    if result is None:raise ValueError(auto_link_update.STALE)
    return result[0]


def persistent(plan):return hasattr(plan['matches'],'connection')


def fallback(plan):
    token=plan['token']
    if token in FALLBACK and FALLBACK[token][0] is plan:
        FALLBACK.move_to_end(token);return FALLBACK[token][1]
    owners={};rows={}
    for code,name in CODES.items():
        source=plan.get(name,[])
        if code=='m' and isinstance(source,auto_preview_store.Matches):
            source.seal()
            import sqlite3
            from contextlib import closing
            with closing(sqlite3.connect(source.path.as_uri()+'?mode=ro',uri=True)) as reader:
                for n,kind,rid,title,position in reader.execute("SELECT n,COALESCE(owner_kind,'corpus'),entry_id,title,sentence_position FROM matches ORDER BY n"):
                    key=kind,rid;owners.setdefault(key,dict(kind=kind,id=rid,title=title,position=position,rows=[]))['rows'].append((code,n))
            continue
        for n,row in enumerate(source):
            kind=owner_kind(row);rid=row.get('entry_id') or row.get('id')
            if not rid:continue
            key=kind,rid;owners.setdefault(key,dict(kind=kind,id=rid,title=row.get('title',''),position=row.get('sentence_position',0),rows=[]))['rows'].append((code,n))
            rows[code,n]=row
    result=sorted(owners.values(),key=lambda o:(o['kind']!='corpus',o['title'] or '',o['position'] or 0,o['id'])),rows
    while len(FALLBACK)>=2:FALLBACK.popitem(last=False)
    FALLBACK[token]=(plan,result);return result


def decode(plan,reader,raw):
    result=[]
    for start in range(0,len(raw),200):
        batch=raw[start:start+200]
        values=plan['matches']._decode(reader,batch,{})
        result.extend((next(k for k,v in CODES.items() if v==r['category']),r['n'],value) for r,value in zip(batch,values))
    return result


def source_rows(plan,owners=None,keys=None):
    if persistent(plan):
        matches=plan['matches']
        with matches.lock,matches.connection() as reader:
            active,args=matches.active(reader,'s');oa,op=matches.active(reader,'o')
            query='''SELECT m.*,s.category,o.position current_position,o.title current_title
              FROM auto_sort s JOIN match_rows m ON m.n=s.n JOIN auto_owners o ON o.kind=s.kind AND o.id=s.owner
              WHERE '''+active+' AND '+oa
            params=[*args,*op]
            if owners is not None:
                query+=' AND ('+' OR '.join('(s.kind=? AND s.owner=?)' for _ in owners)+')'
                params.extend(v for owner in owners for v in owner)
            if keys is not None:
                numbers=sorted({n for _,n in keys});query+=' AND s.n IN ('+','.join('?' for _ in numbers)+')';params.extend(numbers)
            raw=reader.execute(query+' ORDER BY s.n',params).fetchall()
            return decode(plan,reader,raw)
    index,rows=fallback(plan)
    wanted=keys if keys is not None else {key for owner in index if (owner['kind'],owner['id']) in owners for key in owner['rows']}
    result=[];missing=[]
    for code,n in wanted:
        if (code,n) in rows:result.append((code,n,rows[code,n]))
        elif code=='m' and isinstance(plan['matches'],auto_preview_store.Matches):missing.append(n)
    if missing:
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(plan['matches'].path.as_uri()+'?mode=ro',uri=True)) as reader:
            reader.row_factory=sqlite3.Row
            raw=reader.execute('SELECT * FROM matches WHERE n IN ('+','.join('?' for _ in missing)+') ORDER BY n',missing).fetchall()
            result.extend(('m',r['n'],v) for r,v in zip(raw,auto_preview_store.Matches.decode(reader,raw,{})))
    return result


def owner_page(plan,page,size,review):
    if persistent(plan):
        matches=plan['matches']
        with matches.lock,matches.connection() as reader:
            active,args=matches.active(reader,'s');oa,op=matches.active(reader,'o')
            categories=('ambiguous','suggestions','multipart_warnings') if review else tuple(CODES.values())
            query=''' FROM auto_owners o WHERE '''+oa+''' AND EXISTS(SELECT 1 FROM auto_sort s
                WHERE s.kind=o.kind AND s.owner=o.id AND '''+active+' AND s.category IN ('+','.join('?' for _ in categories)+'))'
            params=[*op,*args,*categories]
            total=reader.execute('SELECT count(*)'+query,params).fetchone()[0]
            pages=max(1,(total+size-1)//size);page=min(page,pages)
            owners=[dict(r) for r in reader.execute('SELECT o.kind,o.id,o.title,o.position'+query+" ORDER BY CASE o.kind WHEN 'corpus' THEN 0 ELSE 1 END,o.text_sort,o.position,o.id LIMIT ? OFFSET ?",[*params,size,(page-1)*size])]
    else:
        owners=[o for o in fallback(plan)[0] if not review or any(code!='m' for code,_ in o['rows'])]
        total=len(owners);pages=max(1,(total+size-1)//size);page=min(page,pages);owners=owners[(page-1)*size:page*size]
    return owners,total,page,pages


def choices(code,n,row):
    if code=='w':return []
    candidates=row['candidates'] if code=='a' else [row]
    return [dict(key=f'{code}:{n}:{i}',category=CODES[code],**{k:v for k,v in c.items() if k not in ('candidates','category','key')}) for i,c in enumerate(candidates)]


def page(db,q,lid):
    options=lexicon.auto_match_options(q.get('text_id',''),q.get('ignore_symbols','-=.'),q.get('ignore_position','edges'))
    plan=saved(db,lid,q.get('token'),options)
    try:number=max(1,int(q.get('page',1)));size=max(1,min(30,int(q.get('page_size',12))))
    except (ValueError,TypeError):raise ValueError('分页位置无效') from None
    owners,total,number,pages=owner_page(plan,number,size,q.get('review')=='1')
    if not owners:return dict(items=[],total=total,page=number,pages=pages)
    selected={(o['kind'],o['id']) for o in owners};rows=source_rows(plan,owners=selected);details={}
    catalog={r['id']:dict(r) for r in db.execute('SELECT * FROM languages')}
    for kind in ('corpus','independent'):
        ids=[o['id'] for o in owners if o['kind']==kind]
        if not ids:continue
        group=annotations.get_many(db,kind,ids)
        if kind=='corpus':
            bodies=[]
            for rid,d in group.items():
                languages.annotate(d['body'],d['owner_language'],catalog);d['body']={**d['body'],'id':rid};bodies.append(d['body'])
            lexicon.enrich(db,bodies)
        else:annotations.enrich_many(db,kind,{rid:d['body'] for rid,d in group.items()})
        details.update({(kind,rid):d for rid,d in group.items()})
    items=[]
    for owner in owners:
        key=owner['kind'],owner['id'];d=details.get(key)
        if d is None:raise ValueError(auto_link_update.STALE)
        body=d['body'];units={};bindings=[];by_unit={}
        for wi,w in enumerate(body['words']):
            if w.get('unit_id') or w.get('annotation_id'):units[w.get('unit_id') or w.get('annotation_id')]=(wi,'@word')
            for m in w.get('morphemes',[]):
                if m.get('unit_id'):units[m['unit_id']]=(wi,m['key'])
        for code,n,row in rows:
            if (owner_kind(row),row.get('entry_id') or row.get('id'))!=key:continue
            ref=row.get('segmentation_ref',{});group=row.get('multipart_group',{})
            wi,unit=units.get(row.get('unit_id'),(ref.get('word',group.get('word',row.get('word',0))),ref.get('key','@word')))
            uid=row.get('unit_id') or f'warning:{n}'
            binding=by_unit.get(uid)
            if binding is None:
                binding=dict(word=wi,unit=unit,unit_id=uid,category=CODES[code],language_id=row.get('effective_language_id',d['language_id']),form=row.get('display_form',row.get('form','')),gloss=row.get('display_gloss',row.get('gloss','')),reason=row.get('reason') or row.get('message',''),choices=[])
                by_unit[uid]=binding;bindings.append(binding)
            binding['choices'].extend(choices(code,n,row))
        items.append(dict(kind=key[0],id=key[1],title=owner.get('title'),position=owner.get('position'),language_id=d['language_id'],ipa=body.get('ipa',''),translation=body.get('translation',''),words=body['words'],bindings=bindings))
    return dict(items=items,total=total,page=number,pages=pages)


def parse_keys(values):
    if not isinstance(values,list) or len(values)>20000 or any(not isinstance(v,str) or not re.fullmatch(r'[mas]:\d{1,12}:\d{1,6}',v) for v in values) or len(set(values))!=len(values):
        raise ValueError('请勾选有效的候选')
    return [(value,*[int(v) if i else v for i,v in enumerate(value.split(':'))]) for value in values]


def selected_items(plan,body):
    selected=parse_keys(body.get('selected',[]));excluded=parse_keys(body.get('excluded',[]))
    if any(code!='m' or i for _,code,_,i in excluded):raise ValueError('请勾选有效的候选')
    if type(body.get('all_unique',False)) is not bool:raise ValueError('关联模式无效')
    wanted={(code,n) for _,code,n,_ in selected+excluded}
    rows=source_rows(plan,keys=wanted) if wanted else []
    available={(code,n):row for code,n,row in rows}
    chosen=[];skipped=[]
    for values,out in ((selected,chosen),(excluded,skipped)):
        for _,code,n,i in values:
            row=available.get((code,n))
            candidates=row.get('candidates',[]) if row is not None and code=='a' else [row] if row is not None else []
            if i>=len(candidates):raise ValueError('候选已变化，请重新预览')
            out.append({**row,**candidates[i]})
    if len({row['unit_id'] for row in chosen})!=len(chosen):raise ValueError('同一处语料只能选择一组词条、义项和形式')
    if not body.get('all_unique'):return chosen
    skip={r['unit_id'] for r in skipped};skip.update(r['unit_id'] for (value,code,n,i),r in zip(selected,chosen) if code=='m')
    if not skip and not chosen:return plan['matches']
    class Reviewed(auto_preview_store.Matches):
        def __init__(self):
            self.multipart=getattr(plan['matches'],'multipart',False) or any(r.get('multipart_group') for r in chosen)
            self.independent=getattr(plan['matches'],'independent',False) or any(r.get('owner_kind')=='independent' for r in chosen)
            self.count=len(plan['matches'])-len(skip)+len(chosen)
        def __del__(self):pass
        def __iter__(self):
            yield from (r for r in plan['matches'] if r['unit_id'] not in skip)
            yield from chosen
        def overlapping(self):
            occupied=set()
            for row in long_tasks.steps(self):
                covered=set(row.get('coverage',()))
                if covered&occupied:return True
                occupied.update(covered)
            return False
    return Reviewed()
