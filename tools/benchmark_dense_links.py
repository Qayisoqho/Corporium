"""Dense 10k-sentence performance lab. Every write is confined to build/."""

# Shared test baselines: restore only referenced retired inputs, as independent copies.
import pathlib as _fixture_pathlib, sys as _fixture_sys
_fixture_root=next(p for p in _fixture_pathlib.Path(__file__).resolve().parents if (p/'tools/test_materials.py').is_file())
_fixture_sys.path.insert(0,str(_fixture_root/'tools'))
from test_materials import enable_legacy as _enable_legacy_materials
_enable_legacy_materials(__file__)

import argparse
import copy
import cProfile
import io
import json
import os
from pathlib import Path
import pstats
import shutil
import sqlite3
import statistics
import subprocess
import sys
import time
import threading
import faulthandler
import uuid
from urllib.parse import urlencode

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build'/os.environ.get('DENSE_LAB','dense-links-20261021')
assert OUT.resolve().is_relative_to((ROOT/'build').resolve())
TEMP=ROOT/'build/q'
TEMP.mkdir(exist_ok=True);os.environ['TEMP']=os.environ['TMP']=str(TEMP)
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
archived_source = OUT/'before-source'
use_archive = '--old' in sys.argv
if use_archive:
    sys.path.insert(0, str(archived_source))
if use_archive and not (archived_source/'corporium'/'__init__.py').is_file():
    # Benchmarks can still load a flat snapshot captured before the package move.
    import server, corpus, lexicon, segmentation, long_tasks
else:
    from corporium import server, corpus, lexicon, segmentation, long_tasks
from benchmark_corpus import Bench
# The shared benchmark helper prepends ROOT. Keep lazy imports on the same
# captured implementation as eagerly imported modules during control runs.
if '--old' in sys.argv:sys.path.insert(0,str(OUT/'before-source'))

def dump(name,value):
    (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')

def connect(path):
    db=sqlite3.connect(path);db.row_factory=sqlite3.Row;return db

def seed():
    OUT.mkdir(exist_ok=True)
    dest=OUT/'baseline.sqlite3'
    if dest.exists() and (OUT/'fixture.json').exists():raise ValueError('Baseline exists; keep previous evidence')
    source=ROOT/'build/performance-20261016/backup-10000.sqlite3'
    with sqlite3.connect(source.as_uri()+'?mode=ro',uri=True) as src,sqlite3.connect(dest) as db:src.backup(db)
    server.DB=dest;server.init()
    with server.connect(audit=False) as db:
        # Stable whole-word IDs and all existing morpheme associations survive.
        forms={r['form']:r['gloss'] for r in db.execute("SELECT DISTINCT form,gloss FROM corpus_units WHERE kind='word' AND active=1 AND form<>'。'")}
        targets={}
        for form,gloss in forms.items():
            xid='dense-'+str(uuid.uuid4());body=lexicon.normalize(dict(usages=[dict(pos='N',senses=[dict(short_gloss=gloss or '测试')])]))
            db.execute('INSERT INTO lexemes VALUES(?,?,?,?,1)',(xid,'ordos',form,json.dumps(body,ensure_ascii=False)))
            u=body['usages'][0];targets[form]=dict(id=xid,usage_id=u['id'],sense_id=u['senses'][0]['id'])
        additions=[];analyses=[]
        for row in db.execute("SELECT u.*,l.id link_id FROM corpus_units u LEFT JOIN lexical_links l ON l.unit_id=u.id WHERE u.kind='word' AND u.active=1 AND u.form<>'。'").fetchall():
            x=targets[row['form']];lid=row['link_id'] or str(uuid.uuid4())
            if row['link_id']:
                db.execute('UPDATE lexical_links SET lexeme_id=?,usage_id=?,sense_id=? WHERE id=?',(x['id'],x['usage_id'],x['sense_id'],lid))
                db.execute("UPDATE morphology_analyses SET form_id=NULL,features='[]' WHERE id=?",(lid,))
                db.execute('DELETE FROM component_links WHERE id=?',(lid,))
            else:
                additions.append((lid,row['id'],x['id'],x['usage_id'],x['sense_id'],'合成逐词关联','ordos',1));analyses.append((lid,None,'[]'))
        db.executemany('INSERT INTO lexical_links(id,unit_id,lexeme_id,usage_id,sense_id,notes,language_id,revision) VALUES(?,?,?,?,?,?,?,?)',additions)
        db.executemany('INSERT INTO morphology_analyses VALUES(?,?,?)',analyses)
        for row in db.execute('SELECT * FROM dictionary_examples').fetchall():
            body=json.loads(row['body']);corpus.analyze(body);body['targets']=[]
            for i,w in enumerate(body['words']):
                if w.get('punctuation') or not w['form'].strip():continue
                x=targets[corpus.clean(w['form'])]
                body['targets'].append(dict(lexeme_id=x['id'],usage_id=x['usage_id'],sense_id=x['sense_id'],features=[],notes='合成逐词关联',segmentation_ref=segmentation.reference(w,i,dict(key='@word',form=w['form'],gloss=w['gloss'],fragments=[]))))
            db.execute('UPDATE dictionary_examples SET body=? WHERE id=?',(json.dumps(body,ensure_ascii=False),row['id']))
        # All lookup/validation evidence must be current before timing.
        lexicon.validate_links(db)
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        missing=db.execute("SELECT count(*) FROM corpus_units u LEFT JOIN lexical_links l ON l.unit_id=u.id WHERE u.kind='word' AND u.active=1 AND u.form<>'。' AND l.id IS NULL").fetchone()[0]
        assert missing==0
        old=json.loads((ROOT/'build/performance-20261016/fixture-10000.json').read_text(encoding='utf-8'))
        f={k:old[k] for k in ('eid','texts','survey','session','interval','morpheme','lexeme')}
        f.update(common=targets['bi']['id'],targets=targets,independent=db.execute('SELECT id FROM dictionary_examples LIMIT 1').fetchone()[0],
                 counts={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('entries','corpus_units','lexical_links','lexemes','morphemes','dictionary_examples','morphology_analyses')},
                 whole_word_links=db.execute("SELECT count(*) FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id WHERE u.kind='word'").fetchone()[0],
                 independent_targets=(db.execute('SELECT count(*) FROM independent_links').fetchone()[0]
                                      if db.execute("SELECT 1 FROM sqlite_master WHERE name='independent_links'").fetchone()
                                      else sum(len(json.loads(r[0])['targets']) for r in db.execute('SELECT body FROM dictionary_examples'))),
                 missing_whole_word_links=missing)
        dump('fixture.json',f)
    print(json.dumps(f['counts']),flush=True)

READS=['home','entries','deep_page','text_page','corpus_search','dictionary_page','picker','dictionary_all_search','dictionary_form_search','dictionary_detail','evidence_common','evidence_sparse','library','library_search','segmentation','unit','survey','survey_detail','timeline','counts','gloss_preview']
WRITES=['sentence_notes','sentence_word','independent_notes','create_text','create_sentence','create_lexeme','lexeme_notes','lexeme_gloss_common','lexeme_form_common','link_save','intake','delete_sentence','delete_independent','delete_unused_lexeme','delete_referenced_lexeme','replace_translation','replace_form']

def worker(phase,name,profile=False):
    if os.environ.get('DENSE_STAGES'):
        from corporium import journal, dictionary_gloss_sync, dictionary_form_sync
        for module,method in ((dictionary_gloss_sync,'sync'),(dictionary_form_sync,'sync'),(lexicon,'validate_changes'),(journal,'record')):
            original=getattr(module,method)
            def measured(*args,_fn=original,_label=module.__name__+'.'+method,**kwargs):
                started=time.perf_counter()
                print(json.dumps(dict(stage=_label,event='start',rss=long_tasks.working_set(),changes=len(args[1]))),flush=True)
                result=_fn(*args,**kwargs)
                print(json.dumps(dict(stage=_label,event='end',seconds=time.perf_counter()-started,rss=long_tasks.working_set(),changes=len(args[1]))),flush=True)
                return result
            setattr(module,method,measured)
    f=json.loads((OUT/'fixture.json').read_text(encoding='utf-8'))
    path=OUT/('work-'+phase+'.sqlite3')
    for suffix in ('','-journal','-wal','-shm'):
        target=Path(str(path)+suffix)
        assert target.resolve().is_relative_to(OUT.resolve())
        if target.exists():target.unlink()
    shutil.copyfile(OUT/'baseline.sqlite3',path);server.DB=path
    assert path.resolve().is_relative_to((ROOT/'build').resolve())
    bench=Bench(OUT);steps=[]
    def api(route,body=None,expected=200):
        if (phase=='after' or os.environ.get('DENSE_TASKS')=='1') and route in ('lexeme-save','morpheme-save') and body and body.get('id'):
            start=time.perf_counter()
            jid=api('task-start',dict(kind='operation',request=dict(language='ordos',operation=route,body=body)))['id']
            long_tasks.JOBS[jid]['future'].result(timeout=350)
            state=api('task-status?id='+jid)
            if state['state']!='done':raise RuntimeError(state)
            value=state['result'];steps.append(dict(route=route,s=time.perf_counter()-start,bytes=len(json.dumps(value,ensure_ascii=False).encode()),code=200,transport='task'))
            print(json.dumps(steps[-1]),flush=True);return value
        h=object.__new__(server.Handler);h.path='/api/'+route
        payload=json.dumps(body,ensure_ascii=False).encode();h.headers={'Content-Type':'application/json','Content-Length':str(len(payload)),'Host':'localhost'};h.rfile=io.BytesIO(payload);result=[]
        h.send=lambda data,code=200,mime=None:result.append((code,data,len(json.dumps(data,ensure_ascii=False).encode())))
        start=time.perf_counter();(h.do_GET if body is None else h.do_POST)();elapsed=time.perf_counter()-start
        code,data,size=result[0];steps.append(dict(route=route.split('?')[0],s=elapsed,bytes=size,code=code));print(json.dumps(steps[-1]),flush=True)
        if code!=expected:raise RuntimeError((route,code,data))
        return data
    def url(route,**q):return route+'?'+urlencode(dict(language='ordos',**q))
    def undo():
        state=api(url('undo-state'));api('undo',dict(generation=state['generation'],_language='ordos'))
        with server.connect(audit=False) as db:
            for table,count in f['counts'].items():assert db.execute('SELECT count(*) FROM '+table).fetchone()[0]==count,(name,table)
            assert json.loads(db.execute('SELECT body FROM entries WHERE id=?',(f['eid'],)).fetchone()[0])==first['body']
    routes=dict(home='home',entries=url('entries',page_size=20),deep_page=url('entries',page=500,page_size=20),text_page=url('entries',text=f['texts'][0],page_size=20),corpus_search=url('entries',q='GEN',field='gloss'),dictionary_page=url('lexemes',summary=1),dictionary_all_search=url('lexemes',q='lemma42'),dictionary_form_search=url('lexemes',q='lemma42',search=json.dumps(dict(field='headword'))),dictionary_detail=url('lexeme',id=f['common']),evidence_common=url('lexeme-examples',id=f['common']),evidence_sparse=url('lexeme-examples',id=f['lexeme']),library=url('example-library',source='independent'),library_search=url('example-library',source='independent',q='合成'),segmentation=url('segmentation',kind='corpus',id=f['eid']),survey=url('survey'),survey_detail=url('survey-detail',id=f['survey']),timeline=url('timeline-detail',id=f['session'],start=0,end=60000))
    with server.connect(audit=False) as db:
        first=dict(db.execute('SELECT * FROM entries WHERE id=?',(f['eid'],)).fetchone());first['body']=json.loads(first['body'])
        uid=db.execute("SELECT id FROM corpus_units WHERE entry_id=? AND kind='word' AND active=1 ORDER BY position LIMIT 1",(f['eid'],)).fetchone()[0]
    routes['unit']=url('unit-dictionary',id=uid)
    routes['picker']=url('lexemes',targets='all',counts='0')
    def work():
        if name in routes:return api(routes[name])
        if name=='counts':return api('analysis-run',dict(query=dict(kind='counts'),_language='ordos'))
        if name=='gloss_preview':return api('sentence-gloss-preview',dict(kind='corpus',id=f['eid'],revision=first['revision'],_language='ordos'))
        if name.startswith('replace_'):
            field='translation' if name=='replace_translation' else 'form';find='旧术语' if field=='translation' else 'benchold'
            b=dict(text_id=f['texts'][0],field=field,find=find,replacement='新术语' if field=='translation' else 'benchnew',_language='ordos')
            p=api('text-replace-preview',b);r=api('text-replace-apply',{**b,'token':p['token'],'keys':[c['key'] for c in p['changes']]});assert r['replacements']==120;undo();return r
        if name in ('sentence_notes','sentence_word'):
            b=api(url('entries',text=f['texts'][0]))['items'][0]
            if name=='sentence_notes':b['notes']+=' 编辑'
            else:b['words'][1]['form']='bi-test'
            r=api('save',{**b,'_language':'ordos'});undo();return r
        if name=='independent_notes':
            with server.connect(audit=False) as db:r=dict(db.execute('SELECT * FROM dictionary_examples WHERE id=?',(f['independent'],)).fetchone())
            b=json.loads(r['body']);b['notes']+=' 编辑';r=api('example-save',dict(id=r['id'],revision=r['revision'],body=b,_language='ordos'));undo();return r
        if name in ('create_lexeme','delete_unused_lexeme'):
            x=api('lexeme-save',dict(headword='dense-unused-new',body=dict(usages=[dict(senses=[dict(short_gloss='新增')])]),_language='ordos'))
            if name=='delete_unused_lexeme':api('lexeme-delete',dict(id=x['id'],revision=x['revision'],confirmed=True,_language='ordos'))
            return x
        if name in ('lexeme_notes','lexeme_gloss_common','lexeme_form_common','delete_referenced_lexeme'):
            x=api(url('lexeme',id=f['common']))
            if name=='delete_referenced_lexeme':return api('lexeme-delete',dict(id=x['id'],revision=x['revision'],confirmed=True,_language='ordos'),expected=400)
            if name=='lexeme_notes':x['body']['notes']+=' 测试备注'
            elif name=='lexeme_form_common':x['headword']='bii'
            else:x['body']['usages'][0]['senses'][0]['short_gloss']='我测试'
            r=api('lexeme-save',{**x,'_language':'ordos'})
            if name in ('lexeme_gloss_common','lexeme_form_common'):
                column,value=('gloss','我测试') if name=='lexeme_gloss_common' else ('form','bii')
                with server.connect(audit=False) as db:
                    assert db.execute("SELECT count(*) FROM corpus_units WHERE kind='word' AND active=1 AND "+column+'=?',(value,)).fetchone()[0]==10000
                    assert db.execute("SELECT count(*) FROM dictionary_examples WHERE json_extract(body,'$.words[1]."+column+"')=?",(value,)).fetchone()[0]==1000
                print('VERIFIED 10000 corpus + 1000 independent updates',flush=True)
            undo();return r
        if name=='create_text':return api('new-text',dict(title='密集测试新文本',_language='ordos'))
        if name=='create_sentence':
            d=api(url('annotations',kind='corpus',id=f['eid']))
            return api('sentence-create',dict(kind='corpus',text_id=f['texts'][0],before=[],layers=d['layers'],cells=[],slot_ids=['new:dense'],body=dict(ipa='new',translation='新增',words=[dict(form='new',gloss='新')]),_language='ordos'))
        if name=='delete_sentence':return api('delete-entry',dict(id=f['eid'],text_id=first['text_id'],revision=first['revision'],confirmed=True,_language='ordos'))
        if name=='delete_independent':
            with server.connect(audit=False) as db:revision=db.execute('SELECT revision FROM dictionary_examples WHERE id=?',(f['independent'],)).fetchone()[0]
            r=api('example-delete',dict(id=f['independent'],revision=revision,confirmed=True,_language='ordos'));undo();return r
        if name in ('intake','link_save'):
            d=api(url('segmentation',kind='corpus',id=f['eid']))
            b=dict(kind='corpus',id=f['eid'],revision=d['revision'],word=0,key='@word',_language='ordos')
            if name=='intake':
                b.update(mode='new',target_kind='lexeme',form='dense-intake-new',gloss='新增',include_items=False,replace_link=True)
                p=api('sentence-dictionary-preview',b);r=api('sentence-dictionary-apply',{**b,'token':p['token']})
            else:
                x=api(url('lexeme',id=f['common']));u=x['body']['usages'][0]
                unit=api(url('unit-dictionary',id=uid))
                r=api('segmentation-link',{**b,'link_revision':unit['link']['revision'],'lexeme_id':x['id'],'lexeme_revision':x['revision'],'usage_id':u['id'],'sense_id':u['senses'][0]['id']})
            undo();return r
        raise ValueError(name)
    profiler=cProfile.Profile() if profile else None
    peak=[long_tasks.working_set() or 0];sampling=threading.Event()
    def memory_sample():
        while not sampling.wait(.1):
            peak[0]=max(peak[0],long_tasks.working_set() or 0)
            if peak[0]>1536*1048576:
                print(json.dumps(dict(status='resource_limit',peak_bytes=peak[0])),flush=True);os._exit(75)
    threading.Thread(target=memory_sample,daemon=True).start()
    if profiler:
        profiler.enable()
        def snapshot():
            with (OUT/(phase+'-'+name+'-partial-profile.txt')).open('w',encoding='utf-8') as log:pstats.Stats(profiler,stream=log).strip_dirs().sort_stats('cumulative').print_stats(55)
        timer=threading.Timer(25,snapshot);timer.daemon=True;timer.start()
        faulthandler.dump_traceback_later(30,repeat=True)
    times=[]
    for _ in range(2 if name in READS else 1):
        start=time.perf_counter();data=work();times.append(time.perf_counter()-start)
        if times[-1]>15:break
    if profiler:
        profiler.disable()
        with (OUT/(phase+'-'+name+'-profile.txt')).open('w',encoding='utf-8') as log:pstats.Stats(profiler,stream=log).strip_dirs().sort_stats('cumulative').print_stats(65)
    sampling.set()
    if phase=='after' and name in ('lexeme_gloss_common','lexeme_form_common'):
        shutil.copyfile(path,OUT/(phase+'-'+name+'-restored.sqlite3'))
    row=dict(operation=name,status='ok',seconds=times,median_s=statistics.median(times),steps=steps,profiled=profile,working_set_bytes=long_tasks.working_set(),sampled_peak_bytes=peak[0])
    dump(phase+'-'+name+'.json',row);print(json.dumps(row,ensure_ascii=False),flush=True)

def run(phase,ops):
    report=OUT/(phase+'-results.json')
    rows=json.loads(report.read_text(encoding='utf-8')) if report.exists() else []
    rows=[r for r in rows if r['operation'] not in ops]
    for op in ops:
        start=time.perf_counter();log=OUT/(phase+'-'+op+'.log')
        with log.open('w',encoding='utf-8') as stream:
            p=subprocess.Popen([sys.executable,__file__,'--worker',op,'--phase',phase,*(['--old'] if '--old' in sys.argv else [])],stdout=stream,stderr=subprocess.STDOUT)
            try:rc=p.wait(timeout=360 if op in ('lexeme_gloss_common','lexeme_form_common') and phase!='before' else 150);status='ok' if rc==0 else 'resource_limit' if rc==75 else 'error'
            except subprocess.TimeoutExpired:p.kill();p.wait();status='timeout'
        row=dict(operation=op,status=status,wall_s=time.perf_counter()-start)
        result=OUT/(phase+'-'+op+'.json')
        if status=='ok' and result.exists():row.update(json.loads(result.read_text(encoding='utf-8')))
        if status!='ok':row['error']=log.read_text(encoding='utf-8')[-1800:]
        rows.append(row);dump(phase+'-results.json',rows)
        print(json.dumps({k:v for k,v in row.items() if k not in ('steps','seconds')},ensure_ascii=False),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seed',action='store_true');p.add_argument('--worker');p.add_argument('--profile',action='store_true');p.add_argument('--old',action='store_true');p.add_argument('--phase',default='before');p.add_argument('--ops',nargs='+');a=p.parse_args()
    if a.seed:seed()
    elif a.worker:worker(a.phase,a.worker,a.profile)
    else:run(a.phase,a.ops or READS+WRITES)
