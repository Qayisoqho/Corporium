"""Isolated timeline, research and tag lab. All writes stay beneath build/."""

# Shared test baselines: restore only referenced retired inputs, as independent copies.
import pathlib as _fixture_pathlib, sys as _fixture_sys
_fixture_root=next(p for p in _fixture_pathlib.Path(__file__).resolve().parents if (p/'tools/test_materials.py').is_file())
_fixture_sys.path.insert(0,str(_fixture_root/'tools'))
from test_materials import enable_legacy as _enable_legacy_materials
_enable_legacy_materials(__file__)

import argparse,copy,hashlib,io,json,os,shutil,sqlite3,statistics,subprocess,sys,threading,time,wave
from pathlib import Path
from urllib.parse import urlencode

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/modules-scale-20261021'
TEMP=ROOT/'build/q';TEMP.mkdir(exist_ok=True);os.environ['TEMP']=os.environ['TMP']=str(TEMP)
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
archived_source = OUT/'before-source'
use_archive = '--old' in sys.argv or ('--phase' in sys.argv and sys.argv[sys.argv.index('--phase')+1] == 'before')
if use_archive:
    sys.path.insert(0, str(archived_source))
if use_archive and not (archived_source/'corporium'/'__init__.py').is_file():
    # Benchmarks can still load a flat snapshot captured before the package move.
    import server, analysis_workspace, grammar, timeline, media_engine, long_tasks, corpus, lexicon
else:
    from corporium import server, analysis_workspace, grammar, timeline, media_engine, long_tasks, corpus, lexicon

READS=['timeline_list','timeline_window','timeline_seek','timeline_complete','timeline_pending','timeline_independent',
       'analysis_fields','analysis_records','analysis_page','analysis_frequency','analysis_left','analysis_right','analysis_group_page',
       'tags_list','tags_audit','tags_page','tags_filter','tags_usage','tags_browse']
WRITES=['timeline_create','timeline_rename','timeline_track','timeline_interval','timeline_child','timeline_delete_parent','timeline_split_merge','timeline_duplicate','timeline_delete',
        'analysis_form','analysis_combined','analysis_scope','analysis_all','analysis_counts','analysis_snapshot','analysis_export','analysis_saved','analysis_group',
        'tag_create','tag_edit','tag_delete','annotation_save','text_replace']

def dump(name,value):
    (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')

def dbconnect(path):
    db=sqlite3.connect(path);db.row_factory=sqlite3.Row;return db

def seed():
    OUT.mkdir(exist_ok=True);(OUT/'before-source').mkdir(exist_ok=True)
    target=OUT/'baseline.sqlite3'
    if target.exists():raise ValueError('Keep the previous baseline and captured source')
    snapshot = OUT/'before-source'
    shutil.copytree(ROOT/'corporium', snapshot/'corporium', ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('desktop.py', 'server.py'):
        shutil.copyfile(ROOT/name, snapshot/name)
    for name in ('grammar.js','timeline.js','analysis-workspace.js'):shutil.copyfile(ROOT/'web'/name,OUT/'before-source'/name)
    shutil.copyfile(ROOT/'build/dense-links-algorithms-20261021/baseline.sqlite3',target)
    fixture=json.loads((ROOT/'build/dense-links-algorithms-20261021/fixture.json').read_text(encoding='utf-8'))
    # New synthetic silence, never a copy of original media. Accurate PCM metadata.
    audio=OUT/'synthetic-84-minutes.wav'
    with wave.open(str(audio),'wb') as out:
        out.setnchannels(1);out.setsampwidth(2);out.setframerate(8000)
        block=b'\0'*(8000*2*60)
        for _ in range(84):out.writeframesraw(block)
    server.DB=target
    with server.connect(audit=False) as db:
        sid=fixture['session'];mid=db.execute('SELECT media_id FROM timeline_sessions WHERE id=?',(sid,)).fetchone()[0]
        db.execute('UPDATE timeline_media SET name=?,path=?,storage=?,metadata=? WHERE id=?',(audio.name,str(audio),'link',json.dumps(media_engine.probe(audio)),mid))
        tracks=list(db.execute('SELECT * FROM timeline_tracks WHERE session_id=? ORDER BY position',(sid,)))
        db.executemany('INSERT INTO timeline_speakers VALUES(?,?,?,1)',[(f'scale-person-{i}',f'合成发言人 {i:03}','{}') for i in range(200)])
        db.execute("INSERT INTO timeline_codes VALUES('scale-code','合成语言标记','{}',1)")
        for i,t in enumerate(tracks):
            db.execute('UPDATE timeline_tracks SET speaker_id=? WHERE id=?',(f'scale-person-{i}',t['id']))
            for kind,prefix in [('event','event'),('language','code')]:
                db.execute('INSERT INTO timeline_tracks(id,session_id,name,kind,position,parent_id) VALUES(?,?,?,?,?,?)',(prefix+'-'+t['id'],sid,'合成'+kind,kind,20+i*2+(kind=='language'),t['id']))
        parents=list(db.execute('SELECT * FROM timeline_intervals WHERE session_id=? ORDER BY start_ms,id',(sid,)))
        for p in parents:
            for prefix,label,a,z in [('event','合成事件',100,600),('code','合成语言标记',1000,1600)]:
                db.execute('INSERT INTO timeline_intervals(id,session_id,track_id,label,start_ms,end_ms,parent_id,code_id) VALUES(?,?,?,?,?,?,?,?)',(prefix+'-'+p['id'],sid,prefix+'-'+p['track_id'],label,p['start_ms']+a,p['start_ms']+z,p['id'],'scale-code' if prefix=='code' else None))
        db.executemany('INSERT INTO grammar_tags VALUES(?,?,?,?,?,?,?,1)',[(f'scale-tag-{i}','ordos',f'T{i:04}','合成标签解释 '+str(i),'合成类'+str(i%20),json.dumps([f'TAG{i:04}']),'性能夹具') for i in range(1000)])
        grammar.publish(db,'ordos');grammar.validate(db);timeline.hierarchy.validate(db)
        f=fixture;f.update(interval=parents[0]['id'],event='event-'+parents[0]['id'],code='code-'+parents[0]['id'],track=parents[0]['track_id'],text=parents[0]['entry_id'])
        f['tag']=db.execute("SELECT id FROM grammar_tags WHERE symbol='GEN'").fetchone()[0]
        print('Preparing baseline research results',flush=True)
        run=analysis_workspace.run(db,'ordos',dict(query=dict(conditions=[dict(field='form',value='bi')],scope=dict(source='all'))))
        f['run']=run['id'];db.commit()
        group=analysis_workspace.mutate(db,'ordos','group',dict(name='合成研究分组'))['id'];f['group']=group;db.commit()
        for i in range(300):
            # Same valid frozen example, with distinct occurrence research notes.
            if not i:
                evidence=analysis_workspace.mutate(db,'ordos','evidence',dict(group_id=group,run_id=run['id'],index=0))['id']
                db.commit()
                row=dict(db.execute('SELECT * FROM analysis_evidence WHERE id=?',(evidence,)).fetchone())
            else:db.execute('INSERT INTO analysis_evidence VALUES(?,?,?,?,?,?,?)',('scale-evidence-'+str(i),group,row['entry_id'],row['word_position'],'合成研究笔记 '+str(i),row['created'],row['payload']))
        f['counts']={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('entries','dictionary_examples','corpus_units','lexical_links','annotation_cells','timeline_intervals','timeline_tracks','grammar_tags','analysis_evidence')}
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    dump('fixture.json',f);dump('baseline-hash.json',dict(sha256=hashlib.file_digest(target.open('rb'),'sha256').hexdigest()))
    print(json.dumps(f['counts']),flush=True)


def worker(phase,name):
    f=json.loads((OUT/'fixture.json').read_text(encoding='utf-8'));path=OUT/('work-'+phase+'.sqlite3')
    for suffix in ('','-journal','-wal','-shm'):
        p=Path(str(path)+suffix);assert p.resolve().parent==OUT.resolve();p.unlink(missing_ok=True)
    shutil.copyfile(OUT/'baseline.sqlite3',path);server.DB=path
    peak=[long_tasks.working_set() or 0];stop=threading.Event();steps=[]
    def guard():
        while not stop.wait(.2):
            peak[0]=max(peak[0],long_tasks.working_set() or 0)
            if peak[0]>1536*1048576:print('RESOURCE LIMIT',flush=True);os._exit(75)
    threading.Thread(target=guard,daemon=True).start()
    def api(route,body=None,expected=200):
        h=object.__new__(server.Handler);h.path='/api/'+route;raw=json.dumps(body,ensure_ascii=False).encode()
        h.headers={'Host':'localhost','Content-Type':'application/json','Content-Length':str(len(raw))};h.rfile=io.BytesIO(raw);got=[]
        h.send=lambda data,code=200,mime=None:got.append((code,data,len(json.dumps(data,ensure_ascii=False).encode())))
        t=time.perf_counter();(h.do_GET if body is None else h.do_POST)();elapsed=time.perf_counter()-t
        code,data,size=got[0];steps.append(dict(route=route.split('?')[0],request=route,seconds=elapsed,bytes=size,code=code))
        print(json.dumps(steps[-1]),flush=True)
        if code!=expected:raise ValueError((route,code,str(data)[:500]))
        return data
    def url(route,**args):return route+'?'+urlencode(dict(language='ordos',**args))
    def undo():
        state=api(url('undo-state'));api('undo',dict(_language='ordos',generation=state['generation']))
    def tl(action,**args):
        with server.connect(audit=False) as db:revision=db.execute('SELECT revision FROM timeline_sessions WHERE id=?',(f['session'],)).fetchone()[0]
        return api('timeline-'+action,dict(id=f['session'],revision=revision,_language='ordos',**args))
    def interval(iid,**edits):
        with server.connect(audit=False) as db:r=dict(db.execute('SELECT * FROM timeline_intervals WHERE id=?',(iid,)).fetchone())
        return tl('interval',**{**{k:r[k] for k in ('track_id','entry_id','label','status','start_ms','end_ms','parent_id','code_id')},'interval_id':iid,**edits})
    def analyze(conditions,scope=None):return api('analysis-run',dict(_language='ordos',query=dict(conditions=conditions,scope=scope or dict(source='all'))))
    routes=dict(timeline_list=url('timeline-list'),timeline_window=url('timeline-detail',id=f['session'],start=0,end=60000),timeline_seek=url('timeline-detail',id=f['session'],start=2000000,end=2060000),timeline_complete=url('timeline-detail',id=f['session'],complete=1),timeline_pending=url('timeline-pending',id=f['session']),timeline_independent=url('timeline-pending',id=f['session'],text_id='@independent'),analysis_fields=url('analysis-fields'),analysis_records=url('analysis-records'),analysis_page=url('analysis-result',id=f['run'],page=200),analysis_frequency=url('analysis-result',id=f['run'],view='frequency',dimension='tag'),analysis_left=url('analysis-result',id=f['run'],sort='left'),analysis_right=url('analysis-result',id=f['run'],sort='right'),analysis_group_page=url('analysis-group',id=f['group'],page=8),tags_list=url('grammar-tags'),tags_audit=url('grammar-audit',lower='true'),tags_page=url('grammar-audit',lower='true',page=20),tags_filter=url('grammar-audit',lower='true',q='GEN'),tags_usage=url('grammar-audit',issue='usage',tag=f['tag'],page=50,lower='true'))
    def work():
        if name=='tags_browse':
            api(url('grammar-audit',lower='true',reuse='1'))
            api(url('grammar-audit',lower='true',reuse='1',page=20))
            return api(url('grammar-audit',lower='true',reuse='1',q='GEN'))
        if name in routes:return api(routes[name])
        if name=='timeline_create':
            r=api('timeline-create',dict(_language='ordos',name='合成新建'));undo();return r
        if name=='timeline_rename':r=tl('rename',name='合成重命名');undo();return r
        if name=='timeline_track':
            r=tl('track',name='新增事件轨道',kind='event');undo();return r
        if name=='timeline_interval':r=interval(f['interval'],start_ms=50,end_ms=3550);undo();return r
        if name=='timeline_child':r=interval(f['event'],label='修改后的合成事件');undo();return r
        if name=='timeline_delete_parent':r=tl('delete-interval',interval_id=f['interval'],confirmed=True,include_children=True);undo();return r
        if name=='timeline_split_merge':
            r=tl('split',interval_id=f['interval'],at_ms=2000)
            with server.connect(audit=False) as db:new=db.execute('SELECT id FROM timeline_intervals WHERE track_id=? AND start_ms=2000',(f['track'],)).fetchone()[0]
            tl('merge',interval_id=f['interval'],other_id=new);undo();undo();return r
        if name=='timeline_duplicate':r=tl('duplicate',name='合成复制');undo();return r
        if name=='timeline_delete':r=tl('delete',confirmed=True);undo();return r
        if name=='analysis_form':return analyze([dict(field='form',value='ger')])
        if name=='analysis_combined':return analyze([dict(field='morpheme',value='n'),dict(field='tag',value='GEN',relation='same_word')])
        if name=='analysis_scope':return analyze([dict(field='form',value='bi')],dict(source='all',text_id=f['texts'][0]))
        if name=='analysis_all':return analyze([dict(field='form',value='')])
        if name=='analysis_counts':return api('analysis-run',dict(_language='ordos',query=dict(kind='counts')))
        if name=='analysis_snapshot':return api('analysis-save',dict(_language='ordos',kind='snapshot',name='合成快照',run_id=f['run']))
        if name=='analysis_frozen':
            r=api('analysis-save',dict(_language='ordos',kind='snapshot',name='读取快照验证',run_id=f['run']))
            api(url('analysis-result',id=r['id'],snapshot='true'))
            return api(url('analysis-result',id=r['id'],snapshot='true',sort='left'))
        if name=='analysis_export':return api(url('analysis-export',id=f['run']))
        if name=='analysis_saved':
            r=api('analysis-save',dict(_language='ordos',kind='query',name='合成收藏',query=dict(conditions=[dict(field='form',value='bi')])));api('analysis-rename',dict(_language='ordos',id=r['id'],name='修改收藏'));api('analysis-delete',dict(_language='ordos',id=r['id'],kind='saved',confirmed=True));return r
        if name=='analysis_group':
            r=api('analysis-group',dict(_language='ordos',name='新增研究分组'));e=api('analysis-evidence',dict(_language='ordos',group_id=r['id'],run_id=f['run'],index=0));api('analysis-evidence-note',dict(_language='ordos',id=e['id'],notes='修改笔记'));api('analysis-evidence-delete',dict(_language='ordos',id=e['id'],confirmed=True));api('analysis-delete',dict(_language='ordos',id=r['id'],kind='group',confirmed=True));return r
        if name.startswith('tag_'):
            with server.connect(audit=False) as db:t=dict(db.execute('SELECT * FROM grammar_tags WHERE id=?',(f['tag'] if name=='tag_edit_existing' else 'scale-tag-0',)).fetchone());t['aliases']=json.loads(t['aliases'])
            t.update(_language='ordos')
            if name=='tag_create':r=api('grammar-save',dict(_language='ordos',symbol='TESTNEW',description='合成新标签'))
            elif name in ('tag_edit','tag_edit_existing'):r=api('grammar-save',{**t,'description':'修改定义','aliases':['TESTALIAS']})
            else:r=api('grammar-delete',{**t,'confirmed':True})
            undo();return r
        if name=='annotation_save':
            d=api(url('annotations',kind='corpus',id=f['eid']))
            cells=copy.deepcopy(d['cells']);cells[0]['value']='合成修改附加标注'
            r=api('annotation-save',dict(_language='ordos',kind='corpus',id=f['eid'],revision=d['revision'],before=d['cells'],layers=d['layers'],cells=cells));undo();return r
        if name=='text_replace':
            b=dict(_language='ordos',text_id=f['texts'][0],field='gloss',find='GEN',replacement='POSS',owner_kind='corpus')
            p=api('text-replace-preview',b);r=api('text-replace-apply',{**b,'token':p['token'],'keys':[c['key'] for c in p['changes']],'confirm_conflicts':True});undo();return r
        raise ValueError(name)
    times=[];summary={}
    if '--profile' in sys.argv:
        import cProfile,pstats
        profile=cProfile.Profile();profile.enable();work();profile.disable()
        profile.dump_stats(str(OUT/(phase+'-'+name+'.prof')))
        with (OUT/(phase+'-'+name+'-profile.txt')).open('w',encoding='utf-8') as stream:pstats.Stats(profile,stream=stream).sort_stats('cumtime').print_stats(65)
        return
    for _ in range(2 if name in READS else 1):
        started=time.perf_counter();result=work();times.append(time.perf_counter()-started)
        if isinstance(result,dict):summary={k:result[k] for k in ('total','count','sentences','summary','truncated','cached') if k in result}
        if times[-1]>45:break
    stop.set();row=dict(operation=name,status='ok',seconds=times,median_s=statistics.median(times),steps=steps,peak_bytes=peak[0],summary=summary)
    dump(phase+'-'+name+'.json',row);print(json.dumps({k:v for k,v in row.items() if k!='steps'},ensure_ascii=False),flush=True)


def run(phase,ops,old=False):
    resultfile=OUT/(phase+'-results.json');rows=json.loads(resultfile.read_text()) if resultfile.exists() else []
    rows=[r for r in rows if r['operation'] not in ops]
    for op in ops:
        log=OUT/(phase+'-'+op+'.log');started=time.perf_counter()
        with log.open('w',encoding='utf-8') as stream:
            p=subprocess.Popen([sys.executable,__file__,'--phase',phase,'--worker',op,*(['--old'] if old else [])],stdout=stream,stderr=subprocess.STDOUT)
            try:code=p.wait(timeout=240);status='ok' if code==0 else 'resource_limit' if code==75 else 'error'
            except subprocess.TimeoutExpired:p.kill();p.wait();status='timeout'
        row=dict(operation=op,status=status,wall_s=time.perf_counter()-started)
        if status=='ok':row.update(json.loads((OUT/(phase+'-'+op+'.json')).read_text()))
        else:row['error']=log.read_text(encoding='utf-8')[-1800:]
        rows.append(row);dump(phase+'-results.json',rows);print(json.dumps({k:v for k,v in row.items() if k!='steps'},ensure_ascii=False),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seed',action='store_true');p.add_argument('--old',action='store_true');p.add_argument('--profile',action='store_true');p.add_argument('--phase',default='before');p.add_argument('--worker');p.add_argument('--ops',nargs='+');a=p.parse_args()
    if a.seed:seed()
    elif a.worker:worker(a.phase,a.worker)
    else:run(a.phase,a.ops or READS+WRITES,a.old)
