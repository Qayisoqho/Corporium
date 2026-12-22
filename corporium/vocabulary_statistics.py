"""Occurrence-based vocabulary profiles; never infer roots by stripping strings."""
import json
import math
import unicodedata
from collections import defaultdict
from corporium import corpus
from corporium import component_links
from corporium import long_tasks
from corporium import record_sources
from corporium import sense_gloss


def category(body,role=''):
    kind=body.get('entry_type','unspecified')
    if kind in ('infix','circumfix'):return 'affix'
    if kind!='unspecified':return kind
    return {'词根':'root','多部分词根':'root','root':'root','词干':'stem','复合词干':'stem','stem':'stem',
            '派生词缀':'affix','屈折词缀':'affix','中缀':'affix','环缀':'affix','affix':'affix',
            '连接成分':'connector','connector':'connector','multipart root':'root','discontinuous root':'root',
            'compound stem':'stem','derivational affix':'affix','inflectional affix':'affix','infix':'affix',
            'circumfix':'affix','linking element':'connector'}.get((role or body.get('role','')).strip().casefold(),'unspecified')


class Collector:
    def __init__(self,db,case=True,selection=None,*,prepared=False,native_ids=None):
        self.selection=selection
        self.db=db;self.case=case;self.hits=[];self.forms={};self.morphemes={};self.row_types=defaultdict(set)
        self.native={}
        self.morpheme_words=set();self.root_words=set()
        if prepared:return
        def selected_native():
            if native_ids is None:
                yield from db.execute('SELECT id,language_id,form FROM morphemes')
            else:
                ids=list(native_ids)
                for start in range(0,len(ids),400):
                    part=ids[start:start+400]
                    yield from db.execute('SELECT id,language_id,form FROM morphemes WHERE id IN ('+','.join('?' for _ in part)+')',part)
        rows=record_sources.with_bodies(db,'morphemes',selected_native())
        for r in long_tasks.steps(rows):
            raw=r['body']
            m={**r,'body':{key:raw.get(key) or default for key,default in
                          (('entry_type','unspecified'),('role',''),('gloss',''),('variants',[]))}}
            m['body']['gloss']=sense_gloss.effective(raw,'gloss')
            usages=raw.get('usages') or []
            m['senses']={u['id']:{s['id'] for s in u.get('senses',[])} for u in usages} if usages else {'@morpheme':{'@main',*(s['id'] for s in (raw.get('senses') or []))}}
            for table in raw.get('paradigms') or []:
                for row in table.get('rows',[]):
                    if row.get('state')=='filled':
                        for form in row.get('realizations',[]):m['senses'].setdefault(table['usage_id'],set()).update(s['id'] for s in form.get('meanings',[]))
            self.native[r['id']]=m
        self.targets={};self.components={};self.links=defaultdict(list);self.morpheme_words=set();self.root_words=set()
        self.analysis_cache=corpus.WordAnalysisCache()
        # Whole-lexeme citations do not contribute to the ordinary morpheme
        # profile. Skip unit lookups if no corpus link can resolve to a native
        # morpheme or an adopted component. Custom profiles keep all links.
        self.corpus_links_required=bool(selection is not None or
            db.execute('SELECT 1 FROM morphemes m JOIN lexical_links l ON l.lexeme_id=m.id LIMIT 1').fetchone() or
            db.execute('SELECT 1 FROM component_links LIMIT 1').fetchone())

    def load_batch(self,ids):
        self.links.clear()
        if not ids or not self.corpus_links_required:return
        sql='''SELECT l.*,u.entry_id,u.kind,COALESCE(p.position,u.position) word_position,
                 c.body component_ref_json,a.form_id
          FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id
          LEFT JOIN corpus_units p ON p.id=u.parent_id
          LEFT JOIN lexical_reviews v ON v.id=l.id
          LEFT JOIN component_links c ON c.id=l.id
          LEFT JOIN morphology_analyses a ON a.id=l.id
          WHERE u.active=1 AND v.id IS NULL AND u.entry_id IN ('''+','.join('?' for _ in ids)+')'
        for r in self.db.execute(sql,ids):
            link=dict(r);link['component_ref']=json.loads(r['component_ref_json']) if r['component_ref_json'] else None
            link['key']='@word' if r['kind']=='word' else r['unit_id'];link['word']=r['word_position']
            self.links[r['entry_id']].append(link)

    def resolve(self,link,language):
        if link.get('review_reason') or link.get('component_review') or link.get('segmentation_review'):return None
        owner=link.get('lexeme_id');ref=link.get('component_ref');mid=owner;role=''
        if ref:
            if owner not in self.targets:
                row=self.db.execute('SELECT body FROM dictionary_targets WHERE id=?',(owner,)).fetchone()
                self.targets[owner]=json.loads(row[0]) if row else None
            body=self.targets[owner]
            if body is None or component_links.review(body,ref):return None
            key=(owner,ref['analysis_id'],ref['component_id'])
            if key not in self.components:
                row=self.db.execute('SELECT morpheme_id FROM morpheme_components WHERE lexeme_id=? AND analysis_id=? AND component_id=?',key).fetchone()
                self.components[key]=row[0] if row else None
            mid=self.components[key];role=ref['snapshot']['component'].get('role','')
        m=self.native.get(mid)
        if not m or m['language_id']!=language:return None
        if not ref and link.get('usage_id'):
            senses=m['senses'].get(link['usage_id'])
            if senses is None or link.get('sense_id') and link['sense_id'] not in senses:return None
        if not ref and link.get('form_id') and not any(v['id']==link['form_id'] for v in m['body'].get('variants',[])):return None
        return m,category(m['body'],role)

    def record(self,rid,body,language,text_id,is_word,*,facts_only=False):
        # A per-record fact needs positions and morpheme occurrences, not a
        # complete vocabulary report and its per-form sets/JSON identities.
        facts_only=facts_only and self.selection is None
        positions={}
        for pos,word in enumerate(body.get('words',[])):
            if not is_word(word):continue
            form=unicodedata.normalize('NFC',word['form'].strip())
            index=len(self.hits);positions[pos]=index
            self.hits.append(dict(word=pos,form=form) if facts_only else
                             dict(entry_id=rid,word=pos,form=form,value=form,unit_id=''))
            if not facts_only:
                key=(language,form if self.case else form.casefold())
                self.row_types[text_id or '@independent'].add(key)
                row=self.forms.get(key)
                if row is None:
                    row=dict(key=json.dumps(key,ensure_ascii=False),form=key[1],language_id=language,indices=[],sentences=set(),texts=set())
                    self.forms[key]=row
                row['indices'].append(index);row['sentences'].add(rid)
                if text_id:row['texts'].add(text_id)
        if rid.startswith('independent:'):
            from corporium import segmentation
            # Sentence-level citations cannot produce word/morpheme occurrences.
            # Only structural references need parsing and detachment checks.
            targets=body.get('targets',[]);links=[]
            if any(t.get('segmentation_ref') for t in targets):
                from corporium.word_values import _copy
                parsed=corpus.analyze(_copy(body),cache=self.analysis_cache)
                segmentation.decorate_refs(parsed)
            else:parsed={'targets':[]}
            for target in parsed.get('targets',[]):
                ref=target.get('segmentation_ref')
                if not ref or ref.get('detached') or target.get('segmentation_review'):continue
                links.append({**target,'word':ref['word'],'key':ref['key']})
        else:links=self.links.get(rid,[])
        candidates=[]
        selected=[]
        for link in links:
            index=positions.get(link.get('word'))
            if index is None:continue
            if self.selection and self.selection.value['target']=='lexeme':
                target=self.selection.resolve(link,language)
                if target:selected.append((index,link['key'],target))
            resolved=self.resolve(link,language)
            if resolved:
                m,kind=resolved;candidates.append((index,link['key'],m,kind))
                if self.selection and self.selection.value['target']=='morpheme' and m['id'] in self.selection.eligible:selected.append((index,link['key'],self.selection.eligible[m['id']]))
        if self.selection:self.selection.record(selected,self.hits,rid,text_id)
        # An unsegmented word and its identical single-morpheme link denote one
        # occurrence. Distinct repeated morpheme units remain separate tokens.
        children={(i,m['id']) for i,key,m,kind in candidates if key!='@word'};seen=set()
        for index,unit,m,kind in candidates:
            if unit=='@word' and (index,m['id']) in children:continue
            identity=(index,unit,m['id'])
            if identity in seen:continue
            seen.add(identity)
            if not facts_only:
                self.morpheme_words.add(index)
                if kind=='root':self.root_words.add(index)
            key=(m['id'],kind)
            row=self.morphemes.get(key)
            if row is None:
                row=dict(key=json.dumps(key),id=m['id'],form=m['form'],gloss=m['body'].get('gloss',''),language_id=language,kind=kind,count=0,indices=set(),sentences=set(),texts=set(),forms=set())
                self.morphemes[key]=row
            row['count']+=1;row['indices'].add(index)
            if not facts_only:
                row['sentences'].add(rid)
                form=self.hits[index]['form'];row['forms'].add(form if self.case else form.casefold())
                if text_id:row['texts'].add(text_id)
        return len(positions)

    def record_facts(self,rid,facts,language,text_id):
        """Merge prevalidated record facts using the ordinary profile identities."""
        indices=[]
        for position,form in facts['words']:
            index=len(self.hits);indices.append(index)
            self.hits.append(dict(entry_id=rid,word=position,form=form,value=form,unit_id=''))
            key=(language,form if self.case else form.casefold())
            self.row_types[text_id or '@independent'].add(key)
            row=self.forms.get(key)
            if row is None:
                row=dict(key=json.dumps(key,ensure_ascii=False),form=key[1],language_id=language,indices=[],sentences=set(),texts=set())
                self.forms[key]=row
            row['indices'].append(index);row['sentences'].add(rid)
            if text_id:row['texts'].add(text_id)
        for source in facts['morphemes']:
            positions={indices[index] for index in source['indices']}
            self.morpheme_words.update(positions)
            if source['kind']=='root':self.root_words.update(positions)
            key=(source['id'],source['kind'])
            row=self.morphemes.get(key)
            if row is None:
                row=dict(key=source['key'],id=source['id'],form=source['form'],gloss=source['gloss'],language_id=language,kind=source['kind'],count=0,indices=set(),sentences=set(),texts=set(),forms=set())
                self.morphemes[key]=row
            row['count']+=source['count'];row['indices'].update(positions);row['sentences'].add(rid)
            row['forms'].update(self.hits[index]['form'] if self.case else self.hits[index]['form'].casefold() for index in positions)
            if text_id:row['texts'].add(text_id)
        return len(indices)

    def finish(self,stats):
        for row in stats['rows']:row['types']=len(self.row_types[row['id'] if row['kind']!='independent' else '@independent'])
        stats.update(types=len(self.forms),morpheme_words=len(self.morpheme_words),root_words=len(self.root_words),case=self.case)
        def finish(row):
            indices=sorted(row['indices']);result={k:v for k,v in row.items() if k not in ('indices','sentences','texts','forms')}
            result.update(indices=indices,count=row.get('count',len(indices)),words=len(indices),sentences=len(row['sentences']),texts=len(row['texts']))
            if 'forms' in row:result['types']=len(row['forms'])
            return result
        return dict(forms=[finish(r) for r in self.forms.values()],morphemes=[finish(r) for r in self.morphemes.values()],**({'selection':self.selection.finish()} if self.selection else {}))


def page(result,request):
    view=request.get('vocabulary_view','overview')
    if view not in ('overview','forms','morphemes','roots','stems','affixes','custom'):raise ValueError('词汇统计视图无效')
    order=request.get('vocabulary_order','frequency')
    if order not in ('frequency','form'):raise ValueError('词汇统计排序无效')
    data=result['vocabulary'];rows=data['forms'] if view in ('overview','forms') else data['morphemes']
    selection=data.get('selection')
    if view=='custom':
        if not selection:raise ValueError('此结果没有自定义条目统计，请重新运行')
        rows=selection['rows']
    kind={'roots':'root','stems':'stem','affixes':'affix'}.get(view)
    if kind:rows=[r for r in rows if r['kind']==kind]
    denominator=selection['occurrences'] if view=='custom' else sum(r['count'] for r in rows)
    query=request.get('vocabulary_query','')
    if not isinstance(query,str) or len(query)>2000:raise ValueError('词频筛选内容无效')
    def norm(value):
        value=unicodedata.normalize('NFC',value)
        return value if result['statistics'].get('case',True) else value.casefold()
    needle=norm(query.strip())
    if needle:rows=[r for r in rows if needle in norm(r['form']) or view not in ('overview','forms') and needle in norm(r.get('gloss',''))]
    rows=sorted(rows,key=(lambda r:(-r['count'],r['form'],r['language_id'],r['key'])) if order=='frequency' else (lambda r:(r['form'],r['language_id'],r['key'])))
    total=len(rows);pages=max(1,math.ceil(total/100))
    try:requested_page=int(request.get('vocabulary_page',1))
    except (ValueError,TypeError):raise ValueError('词频页码无效')
    p=max(1,min(requested_page,pages));selected=None;indices=[]
    if request.get('vocabulary_item'):
        selected=next((r for r in rows if r['key']==request['vocabulary_item']),None)
        if selected is None:raise ValueError('词频项目已不存在于当前结果中')
        indices=selected['indices'];pages=max(1,math.ceil(len(indices)/30));p=max(1,min(requested_page,pages));indices=indices[(p-1)*30:p*30]
    def public(row):return {k:v for k,v in row.items() if k!='indices'}
    return dict(view=view,order=order,total=total,denominator=denominator,page=p,pages=pages,rows=[] if selected or view=='overview' else [public(r) for r in rows[(p-1)*100:p*100]],selected=public(selected) if selected else None,example_total=len(selected['indices']) if selected else 0,**({'selection':{k:v for k,v in selection.items() if k!='rows'}} if selection else {})),indices
