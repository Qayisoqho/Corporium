"""Check compiled label verdicts against the independent per-occurrence algorithm."""
import random
import unittest
from corporium import grammar
from corporium import server
import test_grammar

REFERENCE = 'def classify_audit(db,q,facts):\n    """Re-evaluate every label under the current inventory without rereading sources."""\n    lid=q.get(\'language\',\'all\');lower=q.get(\'lower\')==\'true\';tags=listing(db,lid);lookup=index(tags)\n    usage=Counter();unknown=Counter();issues=[];token_cache=OrderedDict();token_bytes=0\n    ignored={(r[\'id\'],s) for r in db.execute(\'SELECT id,metadata FROM languages\') for s in ignored_values(json.loads(r[\'metadata\'])) if lid==\'all\' or r[\'id\']==lid}\n    def label_tokens(value,lang):\n        nonlocal token_bytes\n        key=(value,lang);cached=token_cache.get(key)\n        if cached is not None:token_cache.move_to_end(key);return cached[0]\n        result=tuple(t for t in tokens(value,lang,lookup,lower,candidates=True) if (lang,t.casefold()) in lookup or (lang,t) not in ignored);cost=256+4*(len(value)+len(lang)+sum(map(len,result)))\n        if cost<=4*1024**2:\n            while token_cache and (token_bytes+cost>4*1024**2 or len(token_cache)>=4096):token_bytes-=token_cache.popitem(last=False)[1][1]\n            token_cache[key]=(result,cost);token_bytes+=cost\n        return result\n    for event in long_tasks.steps(facts[\'events\']):\n        if event[0]==1:issues.append(event[1]);continue\n        _,bi,position,number,form,gloss,labels=event;base=facts[\'bases\'][bi];lang=base[\'language_id\']\n        detail=dict(word=position,word_number=number,form=form,gloss=gloss)\n        for mi,label in enumerate(labels):\n            if mi and mi%64==0:long_tasks.checkpoint()\n            seen=set()\n            for ti,token in enumerate(label_tokens(label,lang)):\n                if ti and ti%256==0:long_tasks.checkpoint()\n                tag=lookup.get((lang,token.casefold()));identity=tag[\'id\'] if tag else token.casefold()\n                if identity in seen:continue\n                seen.add(identity)\n                if tag:\n                    usage[tag[\'id\']]+=1\n                    if q.get(\'tag\')==tag[\'id\']:issues.append(dict(base,issue=\'usage\',message=\'标签用例\',token=token,canonical=tag[\'symbol\'],body=True,**detail))\n                    if token!=tag[\'symbol\']:issues.append(dict(base,issue=\'alias\',message=\'使用别名或大小写变体；不一定是错误\',token=token,canonical=tag[\'symbol\'],**detail))\n                else:\n                    unknown[(lang,token)]+=1;issues.append(dict(base,issue=\'unknown\',message=\'未登记的标签候选，请人工确认\',token=token,**detail))\n    counts=dict(Counter(i[\'issue\'] for i in issues))\n    if \'usage\' in counts:counts[\'usage\']=len({(i[\'kind\'],i[\'id\']) for i in issues if i[\'issue\']==\'usage\'})\n    return dict(tags=[{**t,\'uses\':usage[t[\'id\']]} for t in tags],unknown=[dict(language_id=k[0],symbol=k[1],uses=v,reference=grammar_reference.find(k[1])) for k,v in sorted(unknown.items(),key=lambda x:(-x[1],x[0]))],ignored=[dict(language_id=lang,symbol=s) for lang,s in sorted(ignored)],counts=counts,sentences=facts[\'sentences\'],issues=issues)'

class GrammarAlgorithmTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','tag'):
        locals()[name]=getattr(test_grammar.GrammarTests,name)

    def test_pattern_aggregation_keeps_every_verdict_order_and_count(self):
        tag=self.tag('GEN',aliases=['GENITIVE'])
        self.tag('PL',aliases=['plural'])
        self.call('/api/grammar-ignore',dict(items=[dict(symbol='IGNORED')]))
        namespace=dict(vars(grammar));exec(REFERENCE,namespace)
        reference=namespace['classify_audit'];rng=random.Random(20261121)
        labels=['GEN.GENITIVE','gen.PL','plural','UNKNOWN.UNKNOWN','2GEN','家-GEN','IGNORED','FOO(BAR)','GEN;PL','genitive.GEN']
        base=dict(kind='corpus',id='sample',language_id='ordos',title='Fixture')
        events=[(0,0,n,n+1,'a','A',(rng.choice(labels),rng.choice(labels))) for n in range(2500)]
        # Exercise bounded-cache eviction and then repeat old patterns.
        events.extend((0,0,n,n+1,'a','A',('UNKNOWN'+str(n),)) for n in range(4300))
        events.extend(events[:300])
        events.insert(20,(1,dict(base,issue='structure',message='preserved')))
        facts=dict(bases=[base],events=events,sentences=1)
        with server.connect(audit=False) as db:
            for options in ({},{'lower':'true'},{'tag':tag['id']},{'tag':tag['id'],'lower':'true'}):
                q=dict(language='ordos',**options)
                self.assertEqual(grammar.classify_audit(db,q,facts),reference(db,q,facts))
