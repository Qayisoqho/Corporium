"""Paged sentence previews and atomic, cancellable form-driven annotation.

The scope contains stable identities, never stored copies of research bodies.
Dictionary candidates are prepared once per operation; source expansion stays
bounded. Manual previews are verified before any sentence is written.
"""
from corporium import annotations
from corporium import corpus
from corporium import journal
from corporium import languages
from corporium import lexicon
from corporium import long_tasks
from corporium import replacement_preview
from corporium import sentence_dictionary as completion
from corporium import completion_native

MAX_RECORDS=20000


def scope_records(db,b,lid):
    scope=b.get('scope')
    if not isinstance(scope,dict) or scope.get('kind') not in ('sentence','text','corpus','library'):
        raise ValueError('自动标注范围无效')
    if lid=='all':raise ValueError('自动标注一次只能处理一种语言')
    languages.require(db,lid)
    kind=scope['kind']
    if kind=='sentence':
        owner=annotations.owner_record(db,scope.get('owner_kind'),scope.get('id'))
        if owner['language_id']!=lid:raise ValueError('例句不属于当前语言')
        refs=[dict(kind=scope['owner_kind'],id=scope['id'],revision=owner['revision'],title='')]
        if scope['owner_kind']=='corpus':
            source=db.execute('SELECT t.title,e.position FROM entries e JOIN texts t ON t.id=e.text_id WHERE e.id=?',(scope['id'],)).fetchone()
            refs[0].update(title=source['title'],position=source['position'])
        else:
            number=db.execute('SELECT number FROM example_numbers WHERE id=?',(scope['id'],)).fetchone()
            refs[0]['position']=number[0] if number else 1
    elif kind=='library':
        refs=[dict(kind='independent',id=r['id'],revision=r['revision'],title='',position=r['number']) for r in db.execute(
            'SELECT d.id,d.revision,n.number FROM dictionary_examples d LEFT JOIN example_numbers n ON n.id=d.id AND n.language_id=d.language_id WHERE d.language_id=? ORDER BY d.rowid',(lid,))]
    else:
        args=[lid];where='t.language_id=?'
        if kind=='text':
            row=db.execute('SELECT title FROM texts WHERE id=? AND language_id=?',(scope.get('id'),lid)).fetchone()
            if not row:raise ValueError('请选择当前语言的文本')
            where+=' AND t.id=?';args.append(scope['id'])
        refs=[dict(kind='corpus',id=r['id'],revision=r['revision'],title=r['title'],position=r['position']) for r in db.execute(
            'SELECT e.id,e.revision,t.title,e.position FROM entries e JOIN texts t ON t.id=e.text_id WHERE '+where+' ORDER BY t.rowid,e.position,e.id',args)]
    if len(refs)>MAX_RECORDS:raise ValueError('自动标注单次最多处理 20000 句，请缩小范围')
    return dict(scope),refs


def token(db,scope,refs,lid):
    return completion_native.digest([scope,lid,replacement_preview.snapshot(db),journal.workspace_revision(db),
        [(r['kind'],r['id'],r['revision']) for r in refs]])


def details(db,refs,lid,*,writing=False):
    """Share typed source, annotation, language and association reads by chunk."""
    language_catalog=None
    for start in range(0,len(refs),50):
        session=completion_native.CURRENT.get()
        if session:
            for catalog in session.catalogs.values():catalog.trim()
        batch=refs[start:start+50];result={}
        for kind in ('corpus','independent'):
            ids=[r['id'] for r in batch if r['kind']==kind]
            if not ids:continue
            if writing:
                from corporium import sentence_rows
                sources=sentence_rows.read(db,kind,ids)
                states=lexicon.prepare_sync(db,ids) if kind=='corpus' else {}
            group=annotations.get_many(db,kind,ids)
            if writing:
                for rid,d in group.items():
                    d['_completion_source']=sources[rid]
                    if kind=='corpus':d['_completion_units']=states[rid]
            if kind=='corpus':
                if language_catalog is None:language_catalog={r['id']:dict(r) for r in db.execute('SELECT * FROM languages')}
                bodies=[]
                for rid,d in group.items():
                    languages.annotate(d['body'],d['owner_language'],language_catalog)
                    d['body']={**d['body'],'id':rid};bodies.append(d['body'])
                lexicon.enrich(db,bodies)
            else:annotations.enrich_many(db,kind,{rid:d['body'] for rid,d in group.items()})
            completion_native.links(db,list(group.values()))
            for rid,d in group.items():
                if d['language_id']!=lid:raise ValueError('范围内含其他语言的句子，请分语言处理')
                result[kind,rid]=d
        for ref in batch:
            if (ref['kind'],ref['id']) not in result:raise ValueError('例句范围已变化，请重新预览')
            yield ref,result[ref['kind'],ref['id']]


def automatic_choices(plan):
    choices=[];issues={}
    originals={w['word']:w for w in plan['words']}
    for row in plan['skipped']:issues[row['word']]='structure'
    for row in plan['unaligned']:
        if row['gloss'].strip():issues[row['word']]='alignment'
    grouped={}
    for row in plan['rows']:
        grouped.setdefault(row['word'],[]).append(row)
        if row.get('existing_gloss'):continue
        if len(row['candidates'])>1:issues.setdefault(row['word'],'ambiguous')
        elif not row['candidates']:issues.setdefault(row['word'],'unmatched')
    for i,rows in grouped.items():
        picked=[r for r in rows if r['automatic']]
        if not picked:continue
        rules={r['key']:('',r['candidates'][0]['gloss']) for r in picked}
        word=corpus.analyze(dict(ipa='',translation='',words=[dict(form=originals[i]['form'],gloss=originals[i]['gloss'])]))['words'][0]
        try:completion.complete_word(word,rules,{})
        except ValueError:
            issues[i]='structure';continue
        choices.extend(dict(word=i,key=r['key'],candidate_id=r['candidates'][0]['id']) for r in picked)
    return choices,issues


@completion_native.operation
def preview(db,b,lid):
    scope,refs=scope_records(db,b,lid);stamp=token(db,scope,refs,lid)
    if b.get('scope_token') and b['scope_token']!=stamp:raise ValueError('语料或词典已变化，请重新打开自动标注')
    visible=refs
    if b.get('review_ids') is not None:
        values=b['review_ids']
        if not isinstance(values,list) or len(values)>MAX_RECORDS:raise ValueError('待核对范围无效')
        wanted={(v.get('kind'),v.get('id')) for v in values if isinstance(v,dict)}
        visible=[r for r in refs if (r['kind'],r['id']) in wanted]
    try:page=max(1,int(b.get('page',1)));size=max(1,min(30,int(b.get('page_size',12))))
    except (ValueError,TypeError):raise ValueError('分页位置无效') from None
    pages=max(1,(len(visible)+size-1)//size);page=min(page,pages);items=[]
    catalog=None
    for ref,d in details(db,visible[(page-1)*size:page*size],lid):
        if catalog is None:catalog=completion.completion_catalog(db,lid)
        plan=completion.completion_preview(db,dict(kind=ref['kind'],id=ref['id'],revision=ref['revision']),lid,catalog=catalog,detail=d)
        automatic,issues=automatic_choices(plan)
        items.append(dict(**ref,plan=plan,automatic=automatic,issues=issues))
    return dict(scope=scope,scope_token=token(db,scope,refs,lid),total=len(refs),shown_total=len(visible),page=page,pages=pages,page_size=size,items=items)


@completion_native.operation
def scan(db,b,lid):
    scope,refs=scope_records(db,b,lid)
    if b.get('scope_token')!=token(db,scope,refs,lid):raise ValueError('语料或词典已变化，请重新打开自动标注')
    catalog=completion.completion_catalog(db,lid);review=[];matches=0
    for n,(ref,d) in enumerate(details(db,refs,lid)):
        long_tasks.checkpoint(n*100/max(1,len(refs)),'正在自动匹配标注…')
        plan=completion.completion_preview(db,dict(kind=ref['kind'],id=ref['id'],revision=ref['revision']),lid,catalog=catalog,history=False,detail=d)
        choices,issues=automatic_choices(plan);matches+=len(choices)
        if issues:review.append(dict(kind=ref['kind'],id=ref['id'],words=issues))
    return dict(scope_token=token(db,scope,refs,lid),total=len(refs),matches=matches,review=review)


@completion_native.operation
def apply(db,b,lid):
    scope,refs=scope_records(db,b,lid)
    if b.get('scope_token')!=token(db,scope,refs,lid):raise ValueError('语料或词典已变化，请重新打开自动标注')
    if type(b.get('automatic',False)) is not bool:raise ValueError('自动匹配选项无效')
    overrides=b.get('overrides',[])
    if not isinstance(overrides,list) or len(overrides)>MAX_RECORDS:raise ValueError('标注选择无效')
    available={(r['kind'],r['id']):r for r in refs};manual={};catalog=completion.completion_catalog(db,lid)
    # Verify every user-reviewed preview against the initial snapshot. Later
    # writes may legitimately add history examples; they cannot alter a choice.
    for item in overrides:
        if not isinstance(item,dict):raise ValueError('标注选择无效')
        key=item.get('kind'),item.get('id')
        if key not in available or key in manual:raise ValueError('标注选择无效')
        ref=available[key];request={**item,'revision':ref['revision']}
        plan=completion.completion_preview(db,request,lid,catalog=catalog)
        if item.get('token')!=plan['token']:raise ValueError('例句、词典或关联已变化，请重新预览')
        manual[key]=(request,plan)
    changed=count=0;review=[]
    for n,(ref,d) in enumerate(details(db,refs,lid,writing=True)):
        long_tasks.checkpoint(n*100/max(1,len(refs)),'正在应用例句标注…')
        key=ref['kind'],ref['id']
        if key in manual:request,plan=manual[key]
        elif b.get('automatic'):
            request=dict(kind=ref['kind'],id=ref['id'],revision=ref['revision'])
            plan=completion.completion_preview(db,request,lid,catalog=catalog,history=False,detail=d)
            choices,issues=automatic_choices(plan)
            request.update(token=plan['token'],choices=choices)
            if issues:review.append(dict(kind=ref['kind'],id=ref['id'],words=issues))
        else:continue
        if not request.get('choices') and not request.get('word_edits'):continue
        result=completion.completion_apply(db,request,lid,reviewed=plan,detail=d)
        changed+=1;count+=result['count']
    return dict(ok=True,sentences=changed,count=count,review=review)
