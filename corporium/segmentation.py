"""Surface fragments and explicitly grouped, possibly discontinuous morphemes."""
import copy
import re
import uuid

TYPES=('circumfix','root','stem','unspecified')
# All separators recognized in a form, including reduplication and infix scope.
FORM_BOUNDARIES='-=+~＝'
FORM_MARKERS=FORM_BOUNDARIES+'<>'


def split_parts(text,tilde=True):
    parts=[];start=0;square=angle=0
    for i,c in enumerate(text):
        if c=='[':square+=1
        elif c==']':square=max(0,square-1)
        elif not square:
            if c=='<':angle+=1
            elif c=='>':angle=max(0,angle-1)
            elif c in (FORM_BOUNDARIES if tilde else FORM_BOUNDARIES.replace('~','')) and not angle and not (c=='~' and i and text[i-1]=='\\'):
                parts.append((text[start:i],start,text[i]));start=i+1
    parts.append((text[start:],start,''))
    return parts


def aligned(forms,labels):
    return len(forms)==len(labels) and all(f[2].replace('＝','=')==g[2].replace('＝','=') for f,g in zip(forms,labels))


def blank_gloss_row(word):
    """An entirely blank lower row can project the form without guessing."""
    return (not word['gloss'].strip() and not word.get('morph_groups') and
            '<' not in word['form'] and '>' not in word['form'] and
            len(split_parts(word['form'],not word.get('_legacy_tilde')))>1)


def angles(text,gloss=False):
    """Pairs are lexical delimiters; a > inside a gloss can instead be a relation."""
    groups=[];cursor=0;ambiguous=False
    while True:
        start=text.find('<',cursor)
        if start<0:break
        next_start=text.find('<',start+1)
        limit=len(text) if next_start<0 else next_start
        ends=[i for i in range(start+1,limit) if text[i]=='>']
        if not ends:raise ValueError('中缀尖括号未闭合或发生嵌套')
        if not gloss and len(ends)!=1:raise ValueError('形式行中缀尖括号不成对')
        end=ends[-1] if gloss else ends[0]
        if len(ends)>1:ambiguous=True
        if end==start+1:raise ValueError('中缀及其中缀标注不能为空')
        groups.append((start,end+1,text[start+1:end]));cursor=end+1
    remaining=''.join(text[a:b] for a,b in gaps(len(text),groups))
    if not gloss and '>' in remaining:raise ValueError('形式行含未配对的中缀闭括号')
    return groups,ambiguous


def gaps(length,groups):
    start=0
    for a,b,_ in groups:
        if start<a:yield start,a
        start=b
    if start<length:yield start,length


def parse_word(form,gloss,confirmed=False,legacy_tilde=False):
    fs=split_parts(form,False) if legacy_tilde else split_parts(form)
    gs=split_parts(gloss,False) if legacy_tilde else split_parts(gloss)
    if not aligned(fs,gs):
        raise ValueError('语素数量或边界不一致，保留整词配对')
    units=[];ambiguous=False
    prefix='r:' if any(p[2]=='~' for p in fs) else ''
    for i,((f,offset,_),(g,gloss_offset,_)) in enumerate(zip(fs,gs)):
        fg,_=angles(f);gg,uncertain=angles(g,True)
        if len(fg)!=len(gg):raise ValueError('形式与标注的中缀数量不一致，请核对尖括号')
        ambiguous|=uncertain
        fragments=[dict(start=offset+a,end=offset+b,text=f[a:b]) for a,b in gaps(len(f),fg)]
        host_gloss=''.join(g[a:b] for a,b in gaps(len(g),gg))
        if fg and (not fragments or not host_gloss.strip()):raise ValueError('中缀缺少宿主形式或宿主标注')
        # Empty initial corpus slots remain valid.
        gloss_fragments=[dict(start=gloss_offset+a,end=gloss_offset+b,text=g[a:b]) for a,b in gaps(len(g),gg)]
        units.append(dict(key=f'{prefix}{i}:host',kind='host' if fg else 'simple',form='…'.join(x['text'] for x in fragments),lookup_form=''.join(x['text'] for x in fragments),gloss=host_gloss,fragments=fragments,gloss_fragments=gloss_fragments,boundary=fs[i-1][2] if i else ''))
        for j,((a,b,value),(_,_,label)) in enumerate(zip(fg,gg)):
            ga,gb,_=gg[j]
            units.append(dict(key=f'{prefix}{i}:infix:{j}',kind='infix',form=value,gloss=label,host=f'{prefix}{i}:host',fragments=[dict(start=offset+a+1,end=offset+b-1,text=value)],gloss_fragments=[dict(start=gloss_offset+ga+1,end=gloss_offset+gb-1,text=label)],boundary=''))
    return units,ambiguous and not confirmed


def display_forms(source,units):
    if not re.search(r'#(?:sub|sup|super)\[',source):return
    # Analysis uses plain offsets; displays recover the saved script notation.
    from corporium.morpheme_colors import plain_map
    _,mapping=plain_map(source)
    for unit in units:
        fragments=unit.get('fragments',[])
        if fragments and all(0<=f['start']<f['end']<=len(mapping) for f in fragments):
            parts=[source[mapping[f['start']][0]:mapping[f['end']-1][1]] for f in fragments]
            unit['display_form']='…'.join(parts)
            if 'lookup_form' in unit:unit['display_lookup_form']=''.join(parts)


def analyze_word(word,form,gloss):
    snapshot={k:word[k] for k in ('form','gloss')}
    units,ambiguous=parse_word(form,gloss,word.get('infix_confirmation')==snapshot,word.get('_legacy_tilde',False))
    if re.search(r'#(?:sub|sup|super)\[',word['gloss']):
        display,_=parse_word(form,re.sub(r'\\([\\"\[\]#~?])',r'\1',word['gloss']).strip(),True,word.get('_legacy_tilde',False))
        labels={u['key']:u['gloss'] for u in display}
        for u in units:u['display_gloss']=labels.get(u['key'],u['gloss'])
    display_forms(word['form'],units)
    word['analysis_form']=form;word['segments']=units;word['group_reviews']=[]
    word['infix_ambiguous']=ambiguous
    if ambiguous:
        word['morphemes']=[]
        return '中缀标注中有多个 >，请在形态分析中确认括号与关系符号'
    by_key={u['key']:u for u in units};used=set();groups=[]
    for group in word.get('morph_groups',[]):
        members=group.get('members',[])
        if group.get('snapshot')!=snapshot or any(k not in by_key or k in used for k in members):
            word['group_reviews'].append(group);continue
        used.update(members)
        fragments=sorted([f for k in members for f in by_key[k]['fragments']],key=lambda f:f['start'])
        gloss_fragments=sorted([f for k in members for f in by_key[k]['gloss_fragments']],key=lambda f:f['start'])
        groups.append(dict(key='group:'+group['id'],kind=group['type'],group_id=group['id'],form='…'.join(f['text'] for f in fragments),gloss=group['gloss'],fragments=fragments,gloss_fragments=gloss_fragments,members=members,notes=group.get('notes',''),boundary=''))
    word['morphemes']=sorted([u for u in units if u['key'] not in used]+groups,key=lambda u:u['fragments'][0]['start'] if u['fragments'] else -1)
    display_forms(word['form'],groups)
    if word['group_reviews']:return '多部分语素的原文已变化，请在形态分析中核对旧组合'
    return None


def preserve(old,new):
    """Whole-editor saves must not erase analyses; unmatched analyses remain reviewable."""
    before=old.get('words',[]);after=new.get('words',[]);used=set()
    orphans=copy.deepcopy(old.get('orphaned_morphology',[]))
    for n,w in enumerate(after):
        matches=[i for i,v in enumerate(before) if i not in used and (v['form'],v['gloss'])==(w['form'],w['gloss'])]
        i=matches[0] if len(matches)==1 else n if len(before)==len(after) and n not in used else None
        if i is None:continue
        used.add(i)
        for key in ('morph_groups','infix_confirmation','punctuation','punctuation_form','gloss_frozen'):
            if key in before[i]:w[key]=copy.deepcopy(before[i][key])
    for i,w in enumerate(before):
        if i not in used and (w.get('morph_groups') or w.get('infix_confirmation')):
            orphans.append({k:copy.deepcopy(w[k]) for k in ('form','gloss','morph_groups','infix_confirmation') if k in w})
    if orphans:new['orphaned_morphology']=orphans
    from corporium import reduplication
    reduplication.preserve(old,new)


def get(db,kind,rid):
    from corporium import annotations
    result=annotations.get(db,kind,rid)
    if kind=='corpus':
        from corporium import lexicon
        from corporium import languages
        # Display readers need the same language-aware projection as the source;
        # annotations.get deliberately remains the unadorned editing draft.
        languages.annotate(result['body'],result['owner_language'],{r['id']:dict(r) for r in db.execute('SELECT * FROM languages')})
        item={**result['body'],'id':rid};lexicon.enrich(db,[item]);result['body']=item
    else:annotations.enrich(db,result['body'],kind,rid)
    return result


def reference(word,index,unit):
    return dict(word=index,key=unit['key'],form=word['form'],gloss=word['gloss'],unit_form=unit['form'],unit_gloss=unit['gloss'],fragments=unit['fragments'])


def validate_ref(ref):
    if not isinstance(ref,dict) or not isinstance(ref.get('word'),int) or ref['word']<0 or any(not isinstance(ref.get(k),str) for k in ('key','form','gloss','unit_form','unit_gloss')) or not isinstance(ref.get('fragments'),list):raise ValueError('例句语素引用无效')


def script_reprojection(before,after):
    """The same saved unit under the older parser, which kept sup commands literal.

    Callers must also verify the complete source snapshot is unchanged. Only
    script removal may alter offsets; unit keys and every fragment stay aligned.
    """
    from corporium.corpus import plain
    if not re.search(r'#(?:sup|super)\[',before.get('form','')+before.get('gloss','')):return False
    if before.get('key')!=after.get('key'):return False
    if any(k in before and before[k]!=after.get(k) for k in ('kind','members')):return False
    if any(plain(before.get(k,''))!=plain(after.get(k,'')) for k in ('form','gloss')):return False
    a=before.get('fragments',[]);z=after.get('fragments',[])
    return len(a)==len(z) and all(plain(f['text'])==plain(g['text']) for f,g in zip(a,z))


def decorate_refs(body):
    for target in body.get('targets',[]):
        ref=target.get('segmentation_ref')
        if not ref:continue
        target['segmentation_review']=True
        if ref.get('detached'):continue
        if 0<=ref['word']<len(body['words']):
            w=body['words'][ref['word']]
            unit=dict(key='@word',form=w['form'],gloss=w['gloss'],fragments=[]) if ref['key']=='@word' else next((m for m in w.get('morphemes',[]) if m['key']==ref['key']),None)
            if unit and all(ref[k]==w[k] for k in ('form','gloss')) and script_reprojection(dict(key=ref['key'],form=ref['unit_form'],gloss=ref['unit_gloss'],fragments=ref['fragments']),unit):
                target['segmentation_ref']=reference(w,ref['word'],unit)
                target['segmentation_review']=False
            else:target['segmentation_review']=not unit or reference(w,ref['word'],unit)!=ref


def surface(form):
    """Keep bracketed material intact. Only top-level separators may move."""
    return ''.join(part for part,_,_ in split_parts(form))


def boundary_changed(before,after):
    for key in ('form','gloss'):
        a,b=before[key],after[key]
        if a==b:continue
        if [c for c in a if c in FORM_MARKERS]!=[c for c in b if c in FORM_MARKERS]:return True
        if surface(a)==surface(b):return True
    return False


def fragment_position(form,fragments):
    """Coordinates in the same unsegmented surface, including repeated forms."""
    if not fragments:return None
    from corporium.corpus import clean
    source=clean(form)
    cuts=[at+len(part) for part,at,mark in split_parts(source) if mark]
    from bisect import bisect_left
    spans=[]
    for f in fragments:
        a,b=f['start'],f['end']
        if not (0<=a<b<=len(source)) or source[a:b]!=f['text']:return None
        spans.append((a-bisect_left(cuts,a),b-bisect_left(cuts,b),f['text']))
    return tuple(spans)


def relocated(ref,word):
    """Do not bind to a homograph merely because it has the previous key."""
    if surface(ref['form'])!=surface(word['form']):return None
    span=fragment_position(ref['form'],ref['fragments'])
    if not span:return None
    matches=[m for m in word.get('morphemes',[]) if m['form']==ref['unit_form']
             and (':infix:' in m['key'])==(':infix:' in ref['key'])
             and (m['key']==ref['key'] or not ref['key'].startswith('group:'))
             and fragment_position(word['form'],m['fragments'])==span]
    return matches[0] if len(matches)==1 else None


class BoundaryLoss(ValueError):
    def __init__(self,losses):
        self.losses=losses
        super().__init__('切分修改会解除词典关联，请核对后再保存')


def confirm_removals(edit,losses):
    if edit is not None and losses and edit.get('boundary_review')!=losses:
        raise BoundaryLoss(losses)


def cleanup_links(body,edit=None):
    """Unlink missing sentence components after analysis, never during a read.

    Whole-sentence dictionary targets have no slot and remain valid. Surviving
    slots may still need gloss/meaning review; that is not a deleted component.
    """
    from corporium import reduplication
    reduplication.prune_invalid(body)
    if 'targets' not in body:return
    kept=[];losses=[]
    for target in body['targets']:
        ref=target.get('segmentation_ref')
        if ref:
            if ref.get('detached') or not 0<=ref['word']<len(body['words']):continue
            word=body['words'][ref['word']]
            if ref['key']!='@word':
                unit=next((m for m in word.get('morphemes',[]) if m['key']==ref['key']),None)
                if edit is not None and word['form']!=ref['form'] and surface(word['form'])==surface(ref['form']):
                    unit=relocated(ref,word)
                    if unit:
                        fresh=reference(word,ref['word'],unit)
                        if unit['gloss']!=ref['unit_gloss']:
                            fresh.update(gloss=ref['gloss'],unit_gloss=ref['unit_gloss'])
                        target['segmentation_ref']=fresh
                if not unit or unit['form']!=ref['unit_form'] or unit['fragments']!=target['segmentation_ref']['fragments']:
                    if edit is not None and boundary_changed(ref,word):
                        losses.append([target['lexeme_id'],ref['word'],ref['key'],ref['unit_form']])
                    continue
        kept.append(target)
    confirm_removals(edit,losses)
    body['targets']=kept


def link(db,b,lid):
    from corporium import lexicon
    if b['kind']=='independent':return link_independent(db,b,lid)
    d=get(db,b['kind'],b['id']);body=d['body']
    if b.get('revision')!=d['revision']:raise ValueError('例句已修改，请重新打开形态分析')
    i=b.get('word')
    if not isinstance(i,int) or not 0<=i<len(body['words']):raise ValueError('请选择当前词')
    unit=link_unit(body['words'][i],b)
    x=lexicon.get_lexeme(db,b['lexeme_id'])
    if x['language_id']!=d['language_id'] or x['revision']!=b.get('lexeme_revision'):raise ValueError('词条已修改或语言不一致，请重新选择')
    u=lexicon.unit_info(db,unit['unit_id'])
    if b.get('link_revision',0)!=u['link'].get('revision',0):raise ValueError('语素的词典关联已变化，请重新打开关联窗口')
    return lexicon.mutate(db,'lexeme-link',{**b,'unit_id':u['id'],'unit_revision':u['revision'],'entry_revision':u['entry_revision'],'revision':u['link'].get('revision',0),'status':b.get('status','pending')},lid)


def link_unit(word,b):
    key=b.get('key')
    if key=='@word':
        if word.get('unit_type') in ('phonological_boundary','punctuation'):raise ValueError('标点或音系边界不能关联词典')
        if b.get('component_selection'):raise ValueError('只有语素可以关联词条形态组分')
        return dict(key=key,form=word['form'],gloss=word['gloss'],fragments=[],unit_id=word.get('unit_id'))
    unit=next((m for m in word.get('morphemes',[]) if m['key']==key),None)
    if not unit:raise ValueError('语素已变化，请重新选择')
    return unit


def link_independent(db,b,lid):
    from corporium import gloss_inheritance
    from corporium import independent_links
    from corporium import morphology
    rid=b['id']
    owner=db.execute('SELECT language_id,revision FROM dictionary_examples WHERE id=?',(rid,)).fetchone()
    if not owner or owner['language_id']!=lid or b.get('revision')!=owner['revision']:
        raise ValueError('例句已修改，请重新打开形态分析')
    if b.get('remove_target') is not None:
        i=b['remove_target']
        if type(i) is not int or i<0:raise ValueError('语素关联已变化')
        row=db.execute('SELECT position,unit_key FROM independent_links WHERE example_id=? ORDER BY position LIMIT 1 OFFSET ?',
                       (rid,i)).fetchone()
        if not row or row['unit_key'] is None:raise ValueError('语素关联已变化')
        independent_links.remove(db,rid,[row['position']])
        return {'ok':True}
    i=b.get('word')
    if type(i) is not int or i<0:raise ValueError('请选择当前词')
    _,raw=independent_links.word(db,rid,i)
    if raw is None:raise ValueError('请选择当前词')
    word,_,active=gloss_inheritance.independent_word(db,rid,raw)
    unit=link_unit(word,b);ref=reference(word,i,unit)
    x=independent_links.identity(db,b['lexeme_id'])
    if not x or x['language_id']!=lid or x['revision']!=b.get('lexeme_revision'):
        raise ValueError('词条已修改或语言不一致，请重新选择')
    usage,sense,form=(b.get(key) or None for key in ('usage_id','sense_id','form_id'))
    independent_links.validate_selection(db,x['id'],usage,sense,form)
    features=morphology.check_features(db,lid,b.get('features',[]))
    value=dict(lexeme_id=x['id'],usage_id=usage,sense_id=sense,form_id=form,features=features,
               segmentation_ref=ref,notes=str(b.get('notes','')))
    matches=[]
    for row in db.execute('SELECT * FROM independent_links WHERE example_id=? AND word_position=? AND unit_key=?',
                          (rid,i,b.get('key'))):
        prior=independent_links.target(independent_links.image(db,row));saved=prior['segmentation_ref']
        binding=active.get(prior.get('gloss_binding_id'))
        if not saved.get('detached') and binding and binding['unit_key']==b.get('key'):saved=ref
        if saved==ref or (not saved.get('detached') and all(saved[k]==word[k] for k in ('form','gloss')) and
                          script_reprojection(dict(key=saved['key'],form=saved['unit_form'],gloss=saved['unit_gloss'],fragments=saved['fragments']),unit)):
            matches.append((row['position'],prior))
    if len(matches)>1:raise ValueError('此语素存在多个关联，请先在独立例句编辑器中核对')
    position,prior=matches[0] if matches else (None,{})
    if 'component_selection' in b:
        from corporium.dictionary_targets import common
        choice=b['component_selection']
        value['component_ref']=morphology.component_links.choose(common(db,x['id']),choice) if choice else None
    elif prior.get('lexeme_id')==x['id']:
        value['component_ref']=prior.get('component_ref')
    independent_links.replace(db,rid,position,value)
    return {'ok':True}


def save(db,b,lid):
    from corporium.corpus import analyze
    import json
    d=get(db,b['kind'],b['id'])
    if b.get('revision')!=d['revision']:raise ValueError('例句已修改，请重新打开形态分析')
    body=d['body'];action=b.get('action');index=b.get('word')
    if action in ('redup-save','redup-delete'):
        from corporium import reduplication
        reduplication.apply(body,b)
    elif action=='discard-orphan':
        n=b.get('orphan')
        if not isinstance(n,int) or not 0<=n<len(body.get('orphaned_morphology',[])):raise ValueError('旧分析已变化')
        body['orphaned_morphology'].pop(n)
    else:
        if not isinstance(index,int) or not 0<=index<len(body['words']):raise ValueError('请选择一个词')
        w=body['words'][index]
        if w.get('unit_type')=='phonological_boundary' and action!='delete':raise ValueError('音系边界不是语素')
        if action=='confirm-infix':w['infix_confirmation']={k:w[k] for k in ('form','gloss')}
        elif action=='delete':
            groups=w.get('morph_groups',[])
            if not any(g['id']==b.get('group_id') for g in groups):raise ValueError('组合已不存在')
            w['morph_groups']=[g for g in groups if g['id']!=b['group_id']]
        elif action=='save':
            if w.get('infix_ambiguous'):raise ValueError('请先确认中缀括号的解析')
            members=b.get('members',[]);valid={u['key']:u for u in w.get('segments',[])}
            if not isinstance(members,list) or any(not isinstance(k,str) for k in members) or len(set(members))<2 or len(set(members))!=len(members) or any(k not in valid for k in members):raise ValueError('请选择至少两个不同的语素片段')
            if b.get('type') not in TYPES:raise ValueError('组合类型无效')
            if not isinstance(b.get('gloss'),str) or not b['gloss'].strip():raise ValueError('请填写共同标注')
            groups=w.get('morph_groups',[]);gid=b.get('group_id')
            if gid and not any(g['id']==gid for g in groups):raise ValueError('待修改组合已不存在')
            for g in groups:
                if g['id']!=gid and g not in w.get('group_reviews',[]) and set(g['members'])&set(members):raise ValueError('片段已属于另一个组合，请先调整或解除该组合')
            if not isinstance(b.get('notes',''),str):raise ValueError('说明必须是文本')
            group=dict(id=gid or str(uuid.uuid4()),members=members,type=b['type'],gloss=b['gloss'].strip(),notes=b.get('notes',''),snapshot={k:w[k] for k in ('form','gloss')})
            from corporium.manual_status import clean
            group=clean({**group,'status':b.get('status')})
            w['morph_groups']=[g for g in groups if g['id']!=gid]+[group]
        else:raise ValueError('未知形态分析操作')
    analyze(body)
    # Source text and raw Typst stay untouched: this operation only adds analysis.
    cleanup_links(body)
    if b['kind']=='independent':
        from corporium.independent_links import write_body
        write_body(db,b['id'],body)
    else:
        from corporium import sentence_rows
        sentence_rows.write(db,'corpus',b['id'],body)
    return {'ok':True}
