"""Same 20261016 synthetic fixtures, atomic writes and cooperative-cancel measurements."""

# Shared test baselines: restore only referenced retired inputs, as independent copies.
from importlib import import_module
import pathlib as _fixture_pathlib, sys as _fixture_sys
_fixture_root=next(p for p in _fixture_pathlib.Path(__file__).resolve().parents if (p/'tools/test_materials.py').is_file())
_fixture_sys.path.insert(0,str(_fixture_root/'tools'))
from test_materials import enable_legacy as _enable_legacy_materials
_enable_legacy_materials(__file__)

import sys,os,json,time,hashlib,shutil,threading,gc
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
os.environ['TEMP']=os.environ['TMP']=str(ROOT/'build/performance-temp')
from corporium import server, long_tasks, grammar, corpus_statistics
from unittest.mock import patch
OUT=ROOT/'build/long-task-writes-20261018'

def digest():
    h=hashlib.sha256()
    with server.connect(audit=False) as db:
        assert db.execute('PRAGMA quick_check').fetchone()[0]=='ok'
        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
            h.update(table.encode())
            for row in db.execute('SELECT * FROM "'+table+'" ORDER BY rowid'):h.update(json.dumps(tuple(row),ensure_ascii=False).encode())
    return h.hexdigest()

def wait(jid):
    job=long_tasks.JOBS[jid];job['future'].result(timeout=300)
    state=long_tasks.view(server.DB,jid)
    if state['state'] not in ('done','cancelled'):raise RuntimeError(state)
    return state

def operation(name,body):return wait(long_tasks.submit(server.DB,'operation',dict(language='ordos',operation=name,body=body)))

def measure(label,fn):
    peak=[0];stop=threading.Event()
    def sample():
        while not stop.wait(.01):peak[0]=max(peak[0],long_tasks.working_set() or 0)
    t=threading.Thread(target=sample);t.start();start=time.perf_counter()
    try:result=fn()
    finally:stop.set();t.join()
    row=dict(operation=label,seconds=round(time.perf_counter()-start,4),sampled_rss_mib=round(peak[0]/1048576,2));rows.append(row);print(row,flush=True)
    return result

if __name__=='__main__':
    n=int(sys.argv[1]) if len(sys.argv)>1 else 10000
    if n not in (1000,10000,50000):raise ValueError('Use an existing synthetic fixture size')
    OUT.mkdir(exist_ok=True);server.DB=OUT/f'work-{n}.sqlite3'
    if server.DB.exists():raise ValueError('Choose a fresh work database; existing test evidence is retained')
    shutil.copyfile(ROOT/f'build/performance-20261016/backup-{n}.sqlite3',server.DB);server.init();rows=[]
    q=dict(language='ordos',source='all',lower='true')
    def audit():
        with server.connect(audit=False) as db:return grammar.audit(db,q)
    gold=measure('audit_legacy',audit)
    result=measure('audit_task',lambda:wait(long_tasks.submit(server.DB,'grammar-audit',q)))
    assert result['result']==gold;del gold,result;gc.collect()
    scope=corpus_statistics.normalize({'mode':'language'})
    def stats():
        with server.connect(audit=False) as db:return corpus_statistics.calculate(db,'ordos',scope)
    gold=measure('counts_legacy',stats)
    result=measure('counts_task',lambda:wait(long_tasks.submit(server.DB,'statistics',dict(language='ordos',scope=scope))))
    assert result['result']==gold;del gold,result;gc.collect()
    before=digest();sync=server.lexicon.sync_entry;calls=[0];cancelled_at=[None]
    def stop_after_writes(db,*args,**kwargs):
        r=sync(db,*args,**kwargs);calls[0]+=1
        if calls[0]==100:
            job=long_tasks.CURRENT.get();cancelled_at[0]=time.perf_counter();long_tasks.cancel(job['project'],job['id']);long_tasks.checkpoint()
        return r
    body=dict(title='Large import',content='\n'.join(f'#pass([ipa{i}], (([new-n],[new-GEN]),([word],[word])), [translation])' for i in range(2000)))
    with patch('corporium.lexicon.sync_entry',stop_after_writes):result=measure('import_cancel_after_100_writes',lambda:operation('import',body))
    latency=time.perf_counter()-cancelled_at[0];assert result['state']=='cancelled';assert before==digest()
    result=measure('import_2000_commit',lambda:operation('import',body));assert result['state']=='done'
    tid=result['result']['id']
    with server.connect(audit=False) as db:assert db.execute('SELECT COUNT(*) FROM entries WHERE text_id=?',(tid,)).fetchone()[0]==2000
    before=digest();args=dict(text_id=tid,field='translation',find='translation',replacement='changed')
    plan=operation('text-replace-preview',args)['result'];args.update(token=plan['token'],keys=[c['key'] for c in plan['changes']])
    dispatch=import_module('corporium.task_operations').dispatch
    def abort(db,*args):
        r=dispatch(db,*args);job=long_tasks.CURRENT.get();long_tasks.cancel(job['project'],job['id']);return r
    with patch('corporium.task_operations.dispatch',abort):result=measure('replace_2000_cancel',lambda:operation('text-replace-apply',args))
    assert result['state']=='cancelled';assert before==digest()
    result=measure('replace_2000_commit',lambda:operation('text-replace-apply',args));assert result['state']=='done'
    with server.connect(audit=False) as db:
        assert all(json.loads(r[0])['translation']=='changed' for r in db.execute('SELECT body FROM entries WHERE text_id=?',(tid,)))
    report=dict(n=n,rows=rows,cancel_latency_seconds=latency,all_table_digest_before_cancel=before,atomic_rollback_verified=True,equivalence=True,linked_media_only=True)
    (OUT/f'benchmark-{n}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print('VERIFIED',flush=True)
