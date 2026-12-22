"""Bounded form/registered-variant lookup through the existing typed search.

Near spellings are advisory. They never become automatic link decisions.
"""
import unicodedata
from corporium import corpus
from corporium import languages
from corporium import lexicon


def spelling(value):return unicodedata.normalize('NFC',corpus.plain(value)).strip()


def distance(a,b,limit):
    if abs(len(a)-len(b))>limit:return limit+1
    previous=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        current=[i]
        for j,y in enumerate(b,1):current.append(min(current[-1]+1,previous[j]+1,previous[j-1]+(x!=y)))
        if min(current)>limit:return limit+1
        previous=current
    return previous[-1]


def lookup(db,q,lid):
    languages.require(db,lid);form=spelling(q.get('form',''))
    if not form or len(form)>500:return dict(items=[],total=0,expanded=False,more_similar=False)
    gloss=spelling(q.get('gloss',''));pool={};expanded=q.get('similar')=='1'
    def search(values,op='exact',case=True,size=50):
        conditions=[dict(field=field,op=op,value=value) for value in values for field in ('headword','variants.form')]
        result=lexicon.list_lexemes(db,lid,page_size=size,targets=True,counts=False,search=dict(scope='entry',combine='any',case=case,conditions=conditions))
        for row in result['items']:pool.setdefault(row['id'],row)
        return result['total']
    total=search([form]);exact_total=total
    if expanded or not total:
        expanded=True;search([form],case=False)
        bare=form.strip('-=+~.<>')
        if bare:
            search(list(dict.fromkeys([bare,'-'+bare,'='+bare,'+'+bare,'~'+bare,bare+'-',bare+'=',bare+'.','<'+bare+'>'])),case=False)
            if len(bare)>=3:search([bare[:2]],op='prefix',case=False,size=100)
            if len(bare)>=5:search([bare[-2:]],op='suffix',case=False,size=50)
    ranked=[]
    for row in pool.values():
        forms=[(spelling(row['headword']),False),*[(spelling(v.get('form','')),True) for v in row['body'].get('variants',[]) if v.get('form')]]
        best=None
        for value,variant in forms:
            rank=0 if value==form and not variant else 1 if value==form else 2 if value.casefold()==form.casefold() else 3 if value.strip('-=+~.<>').casefold()==form.strip('-=+~.<>').casefold() else None
            if rank is None and len(form)>=3 and len(value)>=3:
                limit=1 if len(form)<8 else 2
                if distance(form.casefold(),value.casefold(),limit)<=limit:rank=4
                elif len(form)>=4 and (form.casefold() in value.casefold() or value.casefold() in form.casefold()):rank=5
            if rank is not None and (best is None or rank<best[0]):best=(rank,value)
        if best is None:continue
        rank,value=best;meanings=[s for u in row['body'].get('usages',[]) for s in u.get('senses',[])]
        same_gloss=bool(gloss) and any(spelling(s.get('short_gloss',''))==gloss for s in meanings)
        row={**row,'link_match':dict(kind=('exact','variant','case','boundary','near','contains')[rank],form=value,gloss_match=same_gloss)}
        ranked.append(((rank,not same_gloss,row['headword'],row['id']),row))
    ranked.sort(key=lambda item:item[0]);items=[row for _,row in ranked[:30]]
    return dict(items=items,total=exact_total if not expanded else len(ranked),expanded=expanded,more_similar=not expanded)
