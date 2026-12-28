"""Per-language gloss inventory and read-only consistency audit."""
from corporium import long_tasks
import json
from corporium import gloss_inheritance
import re
import uuid
from corporium import segmentation
from collections import Counter,OrderedDict,defaultdict
from corporium import corpus
from corporium import grammar_audit_cache
from corporium import grammar_reference
from functools import lru_cache
from corporium.corpus import plain,analyze,gloss_chunks

TABLES=('grammar_tags',)

def initialize(db):
    existed=db.execute("SELECT 1 FROM sqlite_master WHERE name='grammar_tags'").fetchone()
    db.execute('CREATE TABLE IF NOT EXISTS grammar_tags(id TEXT PRIMARY KEY,language_id TEXT NOT NULL,symbol TEXT NOT NULL,description TEXT NOT NULL DEFAULT \'\',category TEXT NOT NULL DEFAULT \'\',aliases TEXT NOT NULL DEFAULT \'[]\',notes TEXT NOT NULL DEFAULT \'\',revision INTEGER NOT NULL DEFAULT 1)')
    db.execute('CREATE INDEX IF NOT EXISTS grammar_language ON grammar_tags(language_id)')
    if not existed:
        for r in db.execute('SELECT id,metadata FROM languages').fetchall():
            migrated={}
            for symbol,description in json.loads(r['metadata']).get('glossary',{}).items():
                key=symbol.casefold()
                if key in migrated:
                    db.execute("UPDATE grammar_tags SET notes=notes||? WHERE id=?",('\n旧缩写表另有 '+symbol+'：'+description,migrated[key]))
                else:
                    xid=str(uuid.uuid4());migrated[key]=xid
                    db.execute('INSERT INTO grammar_tags VALUES(?,?,?,?,?,?,?,1)',(xid,r['id'],symbol,description,'','[]','从旧缩写表迁入'))

def listing(db,lid='all'):
    return [{**dict(r),'aliases':json.loads(r['aliases'])} for r in db.execute("SELECT * FROM grammar_tags WHERE ?='all' OR language_id=? ORDER BY symbol COLLATE NOCASE,id",(lid,lid))]

def definition_page(db,lid,q):
    term=q.get('tag_q','').lower()
    where=[];args=[]
    if lid!='all':where.append('language_id=?');args.append(lid)
    if term:
        db.create_function('grammar_lower',1,str.lower)
        where.append("""instr(grammar_lower(symbol||' '||description||' '||category||COALESCE(
            (SELECT ' '||group_concat(value,' ') FROM json_each(grammar_tags.aliases)),'')),?)>0""")
        args.append(term)
    source=' FROM grammar_tags'+(' WHERE '+' AND '.join(where) if where else '')
    total=db.execute('SELECT count(*)'+source,args).fetchone()[0]
    pages=max(1,(total+49)//50)
    page=min(pages,max(1,int(q.get('tag_page',1))))
    rows=db.execute('SELECT *'+source+' ORDER BY symbol COLLATE NOCASE,id LIMIT 50 OFFSET ?',[*args,(page-1)*50])
    return dict(tags=[{**dict(r),'aliases':json.loads(r['aliases'])} for r in rows],tag_page=page,tag_pages=pages,tag_total=total)


def index(rows):
    result={}
    for r in rows:
        for name in [r['symbol'],*r['aliases']]:result[(r['language_id'],name.casefold())]=r
    return result

def recognized(token,lid,lookup,explicit=False):
    row=lookup.get((lid,token.casefold()))
    if not row:return False
    if explicit or token.casefold() not in grammar_reference.LEXICAL:return True
    # ALL/all, ART/art and PASS/pass can be English words. Preserve explicitly
    # saved spellings and aliases; do not invent ambiguous lower-case aliases.
    return token in [row['symbol'],*row.get('aliases',[])] or token.isupper()

def validate(db):
    known=set();languages={r[0] for r in db.execute('SELECT id FROM languages')}
    for r in listing(db):
        if r['language_id'] not in languages:raise ValueError('标签所属语言不存在')
        for name in [r['symbol'],*r['aliases']]:
            key=(r['language_id'],name.casefold())
            if key in known:raise ValueError('标签或别名重复：'+name)
            known.add(key)

def publish(db,lid):
    row=db.execute('SELECT metadata FROM languages WHERE id=?',(lid,)).fetchone();meta=json.loads(row[0])
    meta['glossary']={name:r['description'] for r in listing(db,lid) for name in [r['symbol'],*r['aliases']]}
    db.execute('UPDATE languages SET metadata=?,revision=revision+1 WHERE id=?',(json.dumps(meta,ensure_ascii=False),lid))

def mutate(db,action,b,lid,*,lookup=None,publish_result=True):
    old=db.execute('SELECT * FROM grammar_tags WHERE id=?',(b.get('id'),)).fetchone()
    if b.get('id') and (not old or old['revision']!=b.get('revision')):raise ValueError('标签已修改或删除，请重新打开')
    if action=='grammar-delete':
        if not old or b.get('confirmed') is not True:raise ValueError('请确认删除标签定义；原句标注不会被删除')
        db.execute('DELETE FROM grammar_tags WHERE id=?',(old['id'],));publish(db,lid);return {'ok':True}
    if not isinstance(b.get('symbol',''),str):raise ValueError('标签须为文本')
    symbol=b.get('symbol','').strip();aliases=b.get('aliases',[])
    if not isinstance(aliases,list) or any(not isinstance(a,str) for a in aliases):raise ValueError('别名格式不正确')
    aliases=[a.strip() for a in aliases if a.strip()];names=[symbol,*aliases]
    def valid_symbol(n):
        base=re.sub(r'#(?:sub|super|sup)\[[A-Za-z0-9]+\]','',n)
        return bool(base) and not re.search(r'[\s.\-=:+~/;\\,!?，。；：！？\[\](){}<>#]',base)
    if any(not valid_symbol(n) for n in names):raise ValueError('单个标签不能包含分隔符；上下标可写为 #sub[POT] 或 #super[2]')
    if len({n.casefold() for n in names})!=len(names):raise ValueError('标签和别名不能重复（不区分大小写）')
    lookup=index([r for r in listing(db,lid) if r['id']!=b.get('id')]) if lookup is None else lookup
    if any((lid,n.casefold()) in lookup for n in names):raise ValueError('此标签或别名已被其他定义使用')
    fields=[b.get(k,'') for k in ('description','category','notes')]
    if any(not isinstance(v,str) for v in fields):raise ValueError('标签说明、分类和备注须为文本')
    fields[1]=fields[1].strip()
    from corporium import categories
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='category_classes'").fetchone():categories.ensure(db,lid,'grammar',fields[1])
    xid=b.get('id') or str(uuid.uuid4())
    db.execute('INSERT INTO grammar_tags VALUES(?,?,?,?,?,?,?,1) ON CONFLICT(id) DO UPDATE SET symbol=excluded.symbol,description=excluded.description,category=excluded.category,aliases=excluded.aliases,notes=excluded.notes,revision=grammar_tags.revision+1',(xid,lid,symbol,fields[0],fields[1],json.dumps(aliases,ensure_ascii=False),fields[2]))
    if old and old['symbol']!=symbol:
        from corporium import grammar_rename
        grammar_rename.rename(db,old,symbol)
    if publish_result:publish(db,lid)
    return {'ok':True,'id':xid}


IGNORED='grammar_ignored_candidates'

def ignored_values(metadata):
    values=metadata.get(IGNORED,[])
    if not isinstance(values,list) or len(values)>10000 or any(not isinstance(v,str) or not v.strip() or len(v)>200 for v in values):
        raise ValueError('忽略候选须为不超过 10000 个标签的列表')
    return list(dict.fromkeys(values))

def reference():
    return dict(version=grammar_reference.VERSION,source=grammar_reference.SOURCE,items=grammar_reference.ROWS)

def batch(db,action,b,lid):
    """Caller owns one transaction and journal step; never overwrite definitions."""
    items=b.get('items')
    if not isinstance(items,list) or not 1<=len(items)<=200 or any(not isinstance(r,dict) for r in items):
        raise ValueError('每次请选择 1–200 个候选')
    if any(r.get('language_id',lid)!=lid or r.get('id') for r in items):raise ValueError('请一次处理同一语言的新候选')
    lookup=index(listing(db,lid));seen=set()
    for item in items:
        symbol=item.get('symbol')
        if not isinstance(symbol,str) or not symbol.strip() or len(symbol)>200:raise ValueError('候选标签格式不正确')
        if symbol in seen:raise ValueError('候选重复：'+symbol)
        seen.add(symbol)
    if action=='grammar-register-batch':
        ids=[]
        for item in items:
            r=mutate(db,'grammar-save',item,lid,lookup=lookup,publish_result=False);ids.append(r['id'])
            for name in [item['symbol'],*item.get('aliases',[])]:lookup[(lid,name.strip().casefold())]=r
        publish(db,lid)
        return dict(ok=True,count=len(ids),ids=ids)
    row=db.execute('SELECT metadata FROM languages WHERE id=?',(lid,)).fetchone();meta=json.loads(row[0]);old=ignored_values(meta)
    if action=='grammar-ignore':
        # Ignore only discovery hints, never a registered definition or its use.
        if any((lid,s.casefold()) in lookup for s in seen):raise ValueError('已登记标签不能作为候选忽略；原定义与别名保持不变')
        new=list(dict.fromkeys([*old,*(r['symbol'] for r in items)]))
    elif action=='grammar-unignore':new=[s for s in old if s not in seen]
    else:raise ValueError('未知候选操作')
    meta[IGNORED]=new;ignored_values(meta)
    if new!=old:db.execute('UPDATE languages SET metadata=?,revision=revision+1 WHERE id=?',(json.dumps(meta,ensure_ascii=False),lid))
    return dict(ok=True,count=len(set(new)^set(old)))

def sync_legacy(db,lid,before,after):
    """Keep older clients' glossary edits compatible with the managed inventory."""
    if before==after:return
    for r in listing(db,lid):
        if r['symbol'] in before and r['symbol'] not in after:db.execute('DELETE FROM grammar_tags WHERE id=?',(r['id'],))
    for symbol,description in after.items():
        if before.get(symbol)==description:continue
        old=index(listing(db,lid)).get((lid,symbol.casefold()))
        if old:
            db.execute('UPDATE grammar_tags SET description=?,revision=revision+1 WHERE id=?',(description,old['id']))
        else:mutate(db,'grammar-save',dict(symbol=symbol,description=description),lid)
    publish(db,lid)

def import_bundle(db,bundle,mapping):
    result={}
    rows=bundle.get('grammar_tags')
    if rows is None:
        rows=[dict(language_id=bundle['language']['id'],symbol=s,description=d,aliases=[]) for s,d in json.loads(bundle['language'].get('metadata','{}')).get('glossary',{}).items()]
    for r in long_tasks.steps(rows):
        lid=mapping[r['language_id']];row={**r,'aliases':json.loads(r['aliases']) if isinstance(r.get('aliases'),str) else r.get('aliases',[])}
        existing=index(listing(db,lid)).get((lid,r['symbol'].casefold()))
        if existing:
            if any(existing.get(k,'')!=row.get(k,'') for k in ('symbol','description','category','notes')) or existing['aliases']!=row['aliases']:raise ValueError('导入标签与目标语言冲突：'+r['symbol']+'。请先核对定义，或导入到新语言。')
        else:existing=mutate(db,'grammar-save',{k:v for k,v in row.items() if k not in ('id','revision')},lid)
        if r.get('id'):result[r['id']]=existing['id']
    return result

def tokens(gloss,lid,lookup,lower=False,*,candidates=False):
    # Formal recognition and discovery share parsing, not authority. Neither a
    # Latin spelling nor grammatical brackets register a tag implicitly.
    # Protect script runs before looking for grammatical brackets. An underscore
    # connects the entire atom, including text on either side of a script run.
    script=r'#(?:sub|super|sup)\[([^\[\]]*)\]';saved=[];marker='\ue000'
    while marker in gloss:marker+='\ue000'
    def hide(match):
        saved.append(match[0]);return marker+str(len(saved)-1)+marker
    raw=plain(re.sub(script,hide,gloss));chunks=[];cursor=0
    try:groups,_=segmentation.angles(raw,True)
    except ValueError:groups=[]
    for start,end,content in groups:
        chunks.append((raw[cursor:start],False));chunks.append((content,True));cursor=end
    chunks.append((raw[cursor:],False))
    for chunk, bracketed in [(part,forced or square) for value,forced in chunks for part,square in gloss_chunks(value)]:
        for token in re.split(r'[\s.\-=:+~/;\\,!?，。；：！？(){}<>]+',chunk):
            token=token.strip('«»“”"')
            token=re.sub(re.escape(marker)+r'(\d+)'+re.escape(marker),lambda m:saved[int(m[1])],token)
            if re.search(script,token):
                base=re.sub(script,'',token)
                if not base:
                    yield from tokens(re.sub(script,r'\1',token),lid,lookup,lower,candidates=candidates)
                elif recognized(token,lid,lookup,bracketed) or candidates and lower and re.fullmatch(r'[A-Za-z0-9_]+',base):yield token
                continue
            if not token or '#' in token:continue
            if recognized(token,lid,lookup,bracketed):yield token;continue
            person=re.fullmatch(r'([123])([A-Za-z]+)',token)
            if person and (recognized(person[2],lid,lookup,bracketed) or person[2].upper() in ('SG','PL','DU')):
                for piece in person.groups():
                    if recognized(piece,lid,lookup,bracketed) or candidates and (lower or grammar_reference.candidate(piece)):yield piece
                continue
            if (lid,token.casefold()) in lookup:continue
            if candidates and (grammar_reference.candidate(token) or lower and re.fullmatch(r'[A-Za-z][A-Za-z0-9]*|[123]',token)):yield token


@lru_cache(maxsize=64)
def warning_policy(metadata,lid):
    meta=json.loads(metadata)
    # Include all explicit spellings in the same record for case-folded keys.
    groups={}
    for s in meta.get('glossary',{}):
        row=groups.setdefault((lid,s.casefold()),dict(symbol=s,aliases=[]))
        if row['symbol']!=s:row['aliases'].append(s)
    return groups,frozenset(ignored_values(meta))

def unknown_for_warning(gloss,lid,metadata):
    lookup,ignored=warning_policy(metadata,lid)
    return sorted({t for t in tokens(gloss,lid,lookup,candidates=True) if (lid,t.casefold()) not in lookup and t not in ignored})

class AuditAnalysisCache:
    """Private read-only projections, never used for returned sentence cards."""
    def __init__(self,limit=8*1024**2,items=4096):
        self.values=OrderedDict();self.bytes=0;self.limit=limit;self.items=items
        self.facts=OrderedDict();self.fact_bytes=0

    fields=('form','gloss','punctuation','punctuation_form','morph_groups','infix_confirmation','_legacy_tilde')

    def key(self,word):
        from corporium.native_projection import freeze
        return (word['form'],word['gloss'],bool(word.get('punctuation')),word.get('punctuation_form'),
             freeze(word['morph_groups']) if 'morph_groups' in word else None,
             freeze(word['infix_confirmation']) if 'infix_confirmation' in word else None,
             bool(word.get('_legacy_tilde')))

    def details(self,word,key):
        saved=self.values.get(key)
        if saved is None:
            source={k:word[k] for k in self.fields if k in word}
            fresh=corpus._analyze(dict(ipa='',translation='',words=[source]))
            derived={k:v for k,v in source.items() if k not in self.fields or k=='punctuation'}
            warnings=tuple(fresh['warnings'])
            # Derived units share their fragments. Charge for both lists
            # without serializing an analysis just to budget the cache.
            units=(*derived.get('segments',()),*derived.get('morphemes',()))
            cost=2048+32*sum(len(v) for v in key if isinstance(v,str))+sum(4*len(w) for w in warnings)
            cost+=sum(1536+512*(len(u.get('fragments',()))+len(u.get('gloss_fragments',()))) for u in units)
            saved=(derived,warnings,cost)
            if cost<=self.limit and self.items>0:
                while self.values and (self.bytes+cost>self.limit or len(self.values)>=self.items):self.bytes-=self.values.popitem(last=False)[1][2]
                self.values[key]=saved;self.bytes+=cost
        else:self.values.move_to_end(key)
        return saved

    def apply(self,word,position):
        saved=self.details(word,self.key(word))
        word.update(saved[0])
        return [w.replace('第 1 ',f'第 {position+1} ',1) for w in saved[1]]

    @staticmethod
    def summarize(word):
        if word['unit_type'] in ('phonological_boundary','punctuation'):
            return None
        labels=[]
        for n,unit in enumerate(word['morphemes'] or [word]):
            if n and n%64==0:long_tasks.checkpoint()
            label=unit.get('display_gloss',unit['gloss'])
            labels.append('<'+label+'>' if unit.get('kind')=='infix' else label)
        review=bool(word['group_reviews'] or word['infix_ambiguous'])
        blank=not word['morphemes'] and segmentation.blank_gloss_row(word)
        # Review code 2 is a single pending event, never a mismatch.
        if not review and (blank or (len(word['segments'])>1 and any(
                m['form'].strip() and not m['gloss'].strip() for m in word['morphemes']))):
            review=2
        return (corpus.is_word(word),review,not word['morphemes'] and not blank,tuple(labels))

    def fact(self,word):
        key=self.key(word)
        fact_key=(*key,word.get('display_gloss'),word.get('kind')=='infix')
        saved=self.facts.get(fact_key)
        if saved is not None:
            self.facts.move_to_end(fact_key)
            return saved[0]
        value=self.summarize(word | self.details(word,key)[0])
        cost=512+4*sum(len(v) for v in fact_key if isinstance(v,str))
        if value is not None:cost+=sum(64+4*len(label) for label in value[3])
        if cost<=self.limit:
            while self.facts and (self.fact_bytes+cost>self.limit or len(self.facts)>=self.items):
                self.fact_bytes-=self.facts.popitem(last=False)[1][1]
            self.facts[fact_key]=(value,cost);self.fact_bytes+=cost
        return value


def audit_word_facts(body,cache):
    """Only structured references and reduplication need a decorated sentence."""
    from corporium.grammar_native import TOKEN
    if body.get('_audit_bulk_owner') is TOKEN:return iter(())
    decorated=(body.get('reduplications') or any('~' in word['form'] for word in body['words'])
               or any(target.get('segmentation_ref') for target in body.get('targets',())))
    if decorated:
        analyze(body,cache=cache)
        return map(cache.summarize,body['words'])
    body.pop('reduplication_info',None)
    return map(cache.fact,body['words'])


def classify_audit(db,q,facts):
    """Re-evaluate every label under the current inventory without rereading sources."""
    lid=q.get('language','all');lower=q.get('lower')=='true';tags=listing(db,lid);lookup=index(tags)
    usage=Counter();unknown=Counter();issues=[];token_cache=OrderedDict();token_bytes=0
    ignored={(r['id'],s) for r in db.execute('SELECT id,metadata FROM languages') for s in ignored_values(json.loads(r['metadata'])) if lid=='all' or r['id']==lid}
    def label_tokens(value,lang):
        nonlocal token_bytes
        key=(value,lang);cached=token_cache.get(key)
        if cached is not None:token_cache.move_to_end(key);return cached[0]
        result=tuple(t for t in tokens(value,lang,lookup,lower,candidates=True) if (lang,t.casefold()) in lookup or (lang,t) not in ignored);cost=256+4*(len(value)+len(lang)+sum(map(len,result)))
        if cost<=4*1024**2:
            while token_cache and (token_bytes+cost>4*1024**2 or len(token_cache)>=4096):token_bytes-=token_cache.popitem(last=False)[1][1]
            token_cache[key]=(result,cost);token_bytes+=cost
        return result
    # A label pattern has the same verdict at every occurrence in this pinned
    # snapshot. Compile its identities and counts once, while still emitting
    # every finding in the original sentence/word/label order.
    patterns=OrderedDict();pattern_bytes=0
    def count_pattern(value):
        uses,missing,_,number,_=value
        for key,n in uses:usage[key]+=n*number
        for key,n in missing:unknown[key]+=n*number
    def verdict(labels,lang):
        nonlocal pattern_bytes
        key=(lang,tuple(labels));saved=patterns.get(key)
        if saved is not None:
            patterns.move_to_end(key);saved[3]+=1;return saved[2]
        uses=Counter();missing=Counter();notes=[]
        for mi,label in enumerate(labels):
            if mi and mi%64==0:long_tasks.checkpoint()
            seen=set()
            for ti,token in enumerate(label_tokens(label,lang)):
                if ti and ti%256==0:long_tasks.checkpoint()
                tag=lookup.get((lang,token.casefold()));identity=tag['id'] if tag else token.casefold()
                if identity in seen:continue
                seen.add(identity)
                if tag:
                    uses[tag['id']]+=1
                    if q.get('tag')==tag['id']:notes.append(dict(issue='usage',message='标签用例',token=token,canonical=tag['symbol'],body=True))
                    if token!=tag['symbol']:notes.append(dict(issue='alias',message='使用别名或大小写变体；不一定是错误',token=token,canonical=tag['symbol']))
                else:
                    missing[lang,token]+=1;notes.append(dict(issue='unknown',message='未登记的标签候选，请人工确认',token=token))
        cost=512+4*(len(lang)+sum(map(len,labels)))+512*(len(uses)+len(missing)+len(notes))
        value=[tuple(uses.items()),tuple(missing.items()),tuple(notes),1,cost]
        if cost<=8*1024**2:
            while patterns and (pattern_bytes+cost>8*1024**2 or len(patterns)>=4096):
                old=patterns.popitem(last=False)[1];pattern_bytes-=old[4];count_pattern(old)
            patterns[key]=value;pattern_bytes+=cost
        else:count_pattern(value)
        return notes
    for event in long_tasks.steps(facts['events']):
        if event[0]==1:issues.append(event[1]);continue
        _,bi,position,number,form,gloss,labels=event;base=facts['bases'][bi];lang=base['language_id']
        notes=verdict(labels,lang)
        if notes:
            detail=dict(word=position,word_number=number,form=form,gloss=gloss)
            issues.extend(dict(base,**note,**detail) for note in notes)
    for value in patterns.values():count_pattern(value)
    counts=dict(Counter(i['issue'] for i in issues))
    if 'usage' in counts:counts['usage']=len({(i['kind'],i['id']) for i in issues if i['issue']=='usage'})
    return dict(tags=[{**t,'uses':usage[t['id']]} for t in tags],unknown=[dict(language_id=k[0],symbol=k[1],uses=v,reference=grammar_reference.find(k[1])) for k,v in sorted(unknown.items(),key=lambda x:(-x[1],x[0]))],ignored=[dict(language_id=lang,symbol=s) for lang,s in sorted(ignored)],counts=counts,sentences=facts['sentences'],issues=issues)


def audit(db,q):
    if q.get('view')=='registry':
        from corporium import grammar_usage
        result=grammar_usage.library(db,q)
        if 'tag_page' in q:
            page=definition_page(db,q.get('language','all'),q)
            uses={t['id']:t['uses'] for t in result['tags']}
            for t in page['tags']:t['uses']=uses[t['id']]
            result.update(page)
        return result
    if q.get('reuse')=='1':
        from corporium import grammar_persistent
        persistent=grammar_persistent.audit(db,q)
        if persistent is not None:return persistent
    cached=grammar_audit_cache.load(db,q)
    if cached is not None:return audit_page(db,q,cached)
    facts=grammar_audit_cache.load_facts(db,q)
    if facts is not None:
        data=classify_audit(db,q,facts);grammar_audit_cache.remember(db,q,data)
        return audit_page(db,q,data)
    facts=collect_audit_facts(db,q)
    grammar_audit_cache.remember_facts(db,q,facts)
    data=classify_audit(db,q,facts)
    grammar_audit_cache.remember(db,q,data)
    return audit_page(db,q,data)


def collect_audit_facts(db,q,owners=None,*,_native_reader=False):
    """The complete audit rules, optionally limited to changed stable owners."""
    lid=q.get('language','all');source=q.get('source','all');sentences=0;bases=[];events=[];orders={}
    from corporium import record_sources
    from corporium import dictionary_rows
    from corporium import sentence_rows
    from corporium import independent_links
    from corporium import word_values
    from corporium.dictionary_targets import IDENTITIES
    native=record_sources.native(db)
    if owners is not None:
        db.execute('CREATE TEMP TABLE IF NOT EXISTS grammar_selected_owners(kind TEXT,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID')
        db.execute('DELETE FROM temp.grammar_selected_owners')
        db.executemany('INSERT OR IGNORE INTO temp.grammar_selected_owners VALUES(?,?)',owners)
    if owners is None:identities={r[0] for r in db.execute('SELECT id FROM '+IDENTITIES)}
    else:
        # Complete checks of changed owners require the referenced targets,
        # including missing ones; unrelated dictionary identities add no rule.
        referenced={r[0] for r in db.execute("SELECT l.lexeme_id FROM temp.grammar_selected_owners o CROSS JOIN corpus_units u ON u.entry_id=o.id CROSS JOIN lexical_links l ON l.unit_id=u.id WHERE o.kind='corpus' UNION SELECT l.lexeme_id FROM temp.grammar_selected_owners o CROSS JOIN independent_links l ON l.example_id=o.id WHERE o.kind='independent'")}
        identities=set();referenced=list(referenced)
        for start in range(0,len(referenced),400):
            batch=referenced[start:start+400]
            identities.update(r[0] for r in db.execute('SELECT id FROM '+IDENTITIES+' WHERE id IN ('+','.join('?' for _ in batch)+')',batch))
    analysis_cache=AuditAnalysisCache()
    if _native_reader is True:
        from corporium.grammar_native import Cold
        _native_reader=Cold(db,q,full=owners is None)
    target_cache=OrderedDict();target_bytes=0;target_batch={}
    def target_body(xid):
        nonlocal target_bytes
        if xid in target_batch:return target_batch[xid]
        if xid in target_cache:
            target_cache.move_to_end(xid);return target_cache[xid][0]
        if native:
            row=dictionary_rows.targets(db,[xid],prepare=False).get(xid)
            value=row['body'] if row else None
            cost=512+(16*len(repr(value)) if value else 0)
        else:
            row=db.execute('SELECT body FROM dictionary_targets WHERE id=?',(xid,)).fetchone()
            value=json.loads(row['body']) if row else None
            cost=512+(16*len(row['body']) if row else 0)
        if cost<=8*1024**2:
            while target_cache and (target_bytes+cost>8*1024**2 or len(target_cache)>=256):
                _,(_,old)=target_cache.popitem(last=False);target_bytes-=old
            target_cache[xid]=(value,cost);target_bytes+=cost
        return value
    def target_rows(cursor):
        nonlocal target_batch
        if not native:
            yield from cursor;return
        from itertools import islice
        try:
            while batch:=list(islice(cursor,32)):
                long_tasks.checkpoint()
                ids={r['lexeme_id'] for r in batch if r['lexeme_id'] in identities}
                loaded=dictionary_rows.targets(db,list(ids),prepare=False) if ids else {}
                target_batch={xid:(loaded[xid]['body'] if xid in loaded else None) for xid in ids}
                yield from batch
        finally:target_batch={}
    def component_refs(cursor):
        nonlocal target_batch
        from itertools import islice
        try:
            while batch:=list(islice(cursor,32)):
                long_tasks.checkpoint()
                rows=[(r,json.loads(r['body'])) for r in batch]
                if native:
                    ids={r['lexeme_id'] for r,ref in rows if r['lexeme_id'] in identities
                         and isinstance(ref,dict) and 'analysis_id' in ref and 'component_id' in ref}
                    loaded=dictionary_rows.targets(db,list(ids),prepare=False) if ids else {}
                    target_batch={xid:(loaded[xid]['body'] if xid in loaded else None) for xid in ids}
                yield from rows
        finally:target_batch={}
    def add(base,issue,message,*,into=None,phase=0,sequence=0,**extra):
        (events if into is None else into).append([1,{**base,'issue':issue,'message':message,**extra},phase,sequence])
    records={}
    direct=bool(_native_reader and getattr(_native_reader,'stage',db) is not db)
    if direct:
        from corporium import grammar_direct
        sentences+=grammar_direct.headers(_native_reader)
        records=grammar_direct.Records(_native_reader,orders)
    if native and not _native_reader:
        db.execute('PRAGMA cache_size=-32768')
    queries=[('corpus','SELECT e.id,e.position,e.text_id,t.title,t.language_id,t.rowid text_order,e.rowid source_order FROM texts t CROSS JOIN entries e ON t.id=e.text_id ORDER BY t.rowid,e.position'),('independent','SELECT id,language_id,rowid source_order FROM dictionary_examples ORDER BY rowid')]
    if native and lid!='all':
        queries=[('corpus',"""SELECT e.id,e.position,e.text_id,t.title,t.language_id,t.rowid text_order,e.rowid source_order FROM texts t CROSS JOIN entries e ON t.id=e.text_id
          JOIN sentence_text_rows s ON s.kind='corpus' AND s.owner_id=e.id WHERE COALESCE(NULLIF(s.language_id,''),t.language_id)=? ORDER BY t.rowid,e.position"""),
          ('independent',"""SELECT e.id,e.language_id,e.rowid source_order FROM dictionary_examples e JOIN sentence_text_rows s ON s.kind='independent' AND s.owner_id=e.id
          WHERE COALESCE(NULLIF(s.language_id,''),e.language_id)=? ORDER BY e.rowid""")]
    if owners is not None:
        queries=[('corpus',"""SELECT e.id,e.position,e.text_id,t.title,t.language_id,t.rowid text_order,e.rowid source_order
          FROM temp.grammar_selected_owners o CROSS JOIN entries e ON e.id=o.id JOIN texts t ON t.id=e.text_id
          WHERE o.kind='corpus' ORDER BY t.rowid,e.position"""),
          ('independent',"""SELECT e.id,e.language_id,e.rowid source_order FROM temp.grammar_selected_owners o
            CROSS JOIN dictionary_examples e ON e.id=o.id WHERE o.kind='independent' ORDER BY e.rowid""")]
    for kind,sql in long_tasks.steps(queries):
        if source not in ('all',kind):continue
        def inputs():
            if not native:
                yield from enumerate(gloss_inheritance.iter_rows(db,db.execute(sql),kind,lightweight=True,relational=True,
                                                                 independent_targets=True))
                return
            # Native source rows are clustered by stable ID. Read in that order
            # and put audit results back in the public text/library order.
            source_rows=grammar_direct.fallback_rows(_native_reader,kind) if direct else db.execute(sql,() if lid=='all' or owners is not None else (lid,))
            rows=sorted(enumerate(source_rows),key=lambda item:item[1]['id'])
            for start in range(0,len(rows),400):
                batch=rows[start:start+400]
                ids=[row['id'] for _,row in batch]
                bodies=(_native_reader.read(kind,ids) if _native_reader else sentence_rows.audit_inputs(db,kind,ids))
                if kind=='independent':
                    independent_links.source_bodies(db,bodies)
                    if _native_reader and hasattr(_native_reader,'prepare_refs'):
                        _native_reader.prepare_refs(kind,bodies)
                if _native_reader:
                    from corporium.grammar_native import TOKEN
                    binding_ids=[rid for rid in ids if bodies[rid].get('_audit_bulk_owner') is not TOKEN]
                else:binding_ids=ids
                if binding_ids:gloss_inheritance.prefetch(db,kind,binding_ids,changed_only=True)
                yield from ((i,dict(row,body=bodies[row['id']])) for i,row in batch)
        ordered={}
        for order,row in long_tasks.steps(inputs()):
            # Resolve all changed words fully, including independent references;
            # unchanged baseline bindings need no display metadata for the audit.
            from corporium.grammar_native import TOKEN
            b=(row['body'] if row['body'].get('_audit_bulk_owner') is TOKEN else
               gloss_inheritance.load(db,kind,row['id'],row['body'],metadata=False,changed_only=True))
            lang=b.get('language_id') or row['language_id']
            if lid!='all' and lang!=lid:continue
            sentences+=1;bulk=b.get('_audit_bulk_owner') is TOKEN
            word_facts=() if bulk else audit_word_facts(b,analysis_cache)
            base=dict(kind=kind,id=row['id'],language_id=lang,owner_language=row['language_id'],title=row['title'] if kind=='corpus' else b.get('source') or '独立例句',title_default=kind=='independent' and not bool(b.get('source')),text_id=row['text_id'] if kind=='corpus' else None,position=row['position'] if kind=='corpus' else None,lexeme_id=None if kind=='corpus' else (b['targets'][0]['lexeme_id'] if b.get('targets') else None))
            records[(kind,row['id'])]=base
            orders[(kind,row['id'])]=(0 if kind=='corpus' else 1,row.get('text_order',0) or 0,row['position'] if kind=='corpus' else row['source_order'],row['source_order'])
            local=[]
            if not bulk:ordered[order]=(base,local)
            if b.get('orphaned_morphology'):add(base,'pending','旧形态分析待核对',into=local)
            for relation in b.get('reduplication_info',{}).get('relations',[]):
                if relation['review']:
                    add(base,'pending','重叠关系待核对：'+relation['source']['form']+' → '+relation['base']['form'],into=local)
            if kind=='independent':
                from corporium import component_links, segmentation
                for target in long_tasks.steps(b.get('targets',[])):
                    xid=target['lexeme_id'];ref=target.get('component_ref')
                    if xid not in identities or ref and component_links.review(target_body(xid),ref):add(base,'pending','独立例句关联的词条组分已变化，待核对',into=local)
                    if target.get('review_reason'):add(base,'pending',target['review_reason'],into=local)
                    if target.get('segmentation_review'):add(base,'pending','独立例句的词或语素已变化，旧关联待核对',into=local)
            if bulk:
                # Native words are staged independently. Owner ordering is
                # carried in typed order columns, so no empty local-event
                # list needs to survive until the corpus/library sort.
                bases.append(base);events.extend(local);continue
            number=0
            for i,(w,fact) in enumerate(zip(b['words'],word_facts)):
                if i%64==0:long_tasks.checkpoint()
                if fact is None:continue
                lexical,review,boundary,labels=fact
                number+=lexical
                word_number=number if lexical else None
                if review or boundary:
                    detail=dict(word=i+1,word_number=word_number,form=w['form'],gloss=w['gloss'])
                    if review:add(base,'pending','尚有语素未填写标注' if review==2 else '语素组合或中缀分析待核对',into=local,**detail)
                    if boundary:add(base,'boundary','语素数量或连接符不一致',into=local,**detail)
                local.append([0,0,i+1,word_number,w['form'],w['gloss'],labels])
        for _,(base,local) in sorted(ordered.items()):
            bi=len(bases);bases.append(base)
            for event in local:
                if event[0]==0:event[1]=bi
            events.extend(local)
    corpus_filter=" WHERE u.entry_id IN (SELECT id FROM temp.grammar_selected_owners WHERE kind='corpus')" if owners is not None else ''
    for r in long_tasks.steps(db.execute('SELECT r.rowid audit_sequence,r.reason,u.entry_id,u.form,u.gloss FROM lexical_reviews r JOIN lexical_links l ON l.id=r.id JOIN corpus_units u ON u.id=l.unit_id'+corpus_filter)):
        base=records.get(('corpus',r['entry_id']))
        if base:add(base,'pending',r['reason'],form=r['form'],gloss=r['gloss'],phase=1,sequence=r['audit_sequence'])
    from corporium import component_links
    for r in long_tasks.steps(target_rows(db.execute('SELECT c.rowid audit_sequence,c.body ref,l.lexeme_id,u.entry_id,u.form,u.gloss FROM component_links c JOIN lexical_links l ON l.id=c.id JOIN corpus_units u ON u.id=l.unit_id'+corpus_filter))):
        base=records.get(('corpus',r['entry_id']))
        if base and r['lexeme_id'] in identities and component_links.review(target_body(r['lexeme_id']),json.loads(r['ref'])):add(base,'pending','关联的词条形态组分已变化，待核对',form=r['form'],gloss=r['gloss'],phase=2,sequence=r['audit_sequence'])
    uncertain=set()
    from corporium import morpheme_registry
    target_filter=''
    if owners is not None:
        db.execute('CREATE TEMP TABLE IF NOT EXISTS grammar_selected_targets(id TEXT PRIMARY KEY) WITHOUT ROWID')
        db.execute('DELETE FROM temp.grammar_selected_targets')
        db.execute("""INSERT OR IGNORE INTO temp.grammar_selected_targets
          SELECT l.lexeme_id FROM temp.grammar_selected_owners o CROSS JOIN corpus_units u ON u.entry_id=o.id
            CROSS JOIN lexical_links l ON l.unit_id=u.id WHERE o.kind='corpus'
          UNION SELECT l.lexeme_id FROM temp.grammar_selected_owners o CROSS JOIN independent_links l ON l.example_id=o.id WHERE o.kind='independent'""")
        target_filter=' WHERE c.lexeme_id IN (SELECT id FROM temp.grammar_selected_targets)'
    for r,ref in long_tasks.steps(component_refs(db.execute('SELECT c.* FROM morpheme_components c JOIN morphemes m ON m.id=c.morpheme_id'+target_filter))):
        if r['lexeme_id'] in identities:
            missing=native and (not isinstance(ref,dict) or 'analysis_id' not in ref or 'component_id' not in ref)
            if missing or morpheme_registry.current_component_ref(target_body(r['lexeme_id']),ref)[1]:uncertain.add(r['lexeme_id'])
    if uncertain:
        if direct:grammar_direct.uncertain(_native_reader,uncertain)
        if _native_reader:
            rows=_native_reader.uncertain(uncertain,{key[1] for key in records if key[0]=='corpus' and (not direct or key not in records.native)})
            for owner,sequence in rows:
                base=records.get(('corpus',owner))
                if base:add(base,'pending','关联词条的原语素组分已删除',phase=3,sequence=sequence)
        else:
            reported=set()
            for r in long_tasks.steps(db.execute('SELECT l.rowid audit_sequence,l.lexeme_id,u.entry_id FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id'+corpus_filter+' ORDER BY l.rowid')):
                key=('corpus',r['entry_id']);base=records.get(key)
                if base and r['lexeme_id'] in uncertain and key not in reported:add(base,'pending','关联词条的原语素组分已删除',phase=3,sequence=r['audit_sequence']);reported.add(key)
        from corporium import evidence_owners
        for rid in evidence_owners.independent_ids(db,uncertain):
            base=records.get(('independent',rid))
            if base:
                sequence=orders['independent',rid][3]
                add(base,'pending','关联词条的原语素组分已删除',phase=4,sequence=sequence)
    cell_filter=' WHERE EXISTS(SELECT 1 FROM temp.grammar_selected_owners o WHERE o.kind=c.owner_kind AND o.id=c.record_id)' if owners is not None else ''
    if native and word_values.enabled(db):
        # Probe only actual annotation anchors. Building sets of every live
        # word in the project defeats a cold audit's narrow source reads.
        unit_scope=" AND u.entry_id IN (SELECT id FROM temp.grammar_selected_owners WHERE kind='corpus')" if owners is not None else ''
        if direct:cells=grammar_direct.annotation_rows(_native_reader,records)
        else:cells=db.execute("""SELECT c.rowid audit_sequence,c.*,l.language_id layer_language,
          (c.unit_id='@sentence' OR CASE WHEN c.owner_kind='corpus' THEN EXISTS(
              SELECT 1 FROM corpus_units u WHERE u.id=c.unit_id AND u.active=1 AND u.kind='word'"""+unit_scope+""")
            ELSE EXISTS(SELECT 1 FROM word_value_profiles p CROSS JOIN sentence_word_rows w
              ON w.extra=p.id AND w.kind='independent' AND w.owner_id=c.record_id
              WHERE p.annotation_id=c.unit_id) END) audit_live
          FROM annotation_cells c JOIN annotation_layers l ON l.id=c.layer_id"""+cell_filter)
        for c in long_tasks.steps(cells):
            base=records.get((c['owner_kind'],c['record_id']))
            if base and (c['layer_language']!=base['language_id'] or not c['audit_live']):
                add(base,'annotation','附加标注的原词或所属语言已变化',form=c['value'],phase=5,sequence=c['audit_sequence'])
    else:
        cells=db.execute('SELECT c.rowid audit_sequence,c.*,l.language_id layer_language FROM annotation_cells c JOIN annotation_layers l ON l.id=c.layer_id'+cell_filter)
        first=cells.fetchone()
        if first is not None:
            from itertools import chain
            unit_filter=" AND entry_id IN (SELECT id FROM temp.grammar_selected_owners WHERE kind='corpus')" if owners is not None else ''
            live={r['id'] for r in db.execute("SELECT id FROM corpus_units WHERE active=1 AND kind='word'"+unit_filter)}
            independent=defaultdict(set)
            from corporium import association_rows
            if association_rows.enabled(db):
                identity_sql="SELECT w.owner_id example_id,p.annotation_id word_id FROM sentence_word_rows w JOIN word_value_profiles p ON p.id=w.extra WHERE w.kind='independent'"
                if owners is not None:identity_sql+=" AND w.owner_id IN (SELECT id FROM temp.grammar_selected_owners WHERE kind='independent')"
            else:
                identity_sql='SELECT example_id,word_id FROM independent_words'
                if owners is not None:identity_sql+=" WHERE example_id IN (SELECT id FROM temp.grammar_selected_owners WHERE kind='independent')"
            for row in db.execute(identity_sql):
                independent[row['example_id']].add(row['word_id'])
            for c in long_tasks.steps(chain((first,),cells)):
                base=records.get((c['owner_kind'],c['record_id']))
                if base and (c['layer_language']!=base['language_id'] or c['unit_id']!='@sentence' and c['unit_id'] not in (live if c['owner_kind']=='corpus' else independent.get(c['record_id'],set()))):add(base,'annotation','附加标注的原词或所属语言已变化',form=c['value'],phase=5,sequence=c['audit_sequence'])
    facts=dict(bases=bases,events=events,sentences=sentences,orders=orders)
    if _native_reader and hasattr(_native_reader,'write'):facts['_native_bulk']=_native_reader
    return facts


def audit_page(db,q,data,analysis_cache=None):
    from corporium import audit_result_index
    if isinstance(data,audit_result_index.Result):
        result=data.page(q)
        return enrich_audit_page(db,result,analysis_cache)
    issues=data['issues'];kind_filter=q.get('issue','all');query=q.get('q','').casefold()
    analysis_cache=analysis_cache or corpus.WordAnalysisCache()
    filtered=[i for i in issues if (kind_filter=='all' or i['issue']==kind_filter) and (not q.get('candidate') or i.get('token')==q['candidate'] and i['language_id']==q.get('candidate_language',i['language_id'])) and (not query or query in ' '.join(str(i.get(k,'')) for k in ('message','token','canonical','title','form','gloss')).casefold())]
    if kind_filter=='usage':
        filtered=list({(i['kind'],i['id']):i for i in filtered}.values())
    pages=max(1,(len(filtered)+19)//20);page=max(1,min(int(q.get('page',1)),pages))
    items=filtered[(page-1)*20:page*20]
    result={k:data[k] for k in ('tags','unknown','ignored','counts','sentences')}|dict(total=len(filtered),page=page,pages=pages,items=items)
    return enrich_audit_page(db,result,analysis_cache)


def enrich_audit_page(db,result,analysis_cache=None):
    analysis_cache=analysis_cache or corpus.WordAnalysisCache()
    from corporium import annotations
    from corporium import record_sources
    for item in long_tasks.steps(result['items']):
        if 'body' in item:
            table='entries' if item['kind']=='corpus' else 'dictionary_examples'
            body=record_sources.read(db,table,item['id'])
            item['body']=analyze(gloss_inheritance.load(db,item['kind'],item['id'],body),cache=analysis_cache)
            annotations.enrich(db,item['body'],item['kind'],item['id'])
    return result
