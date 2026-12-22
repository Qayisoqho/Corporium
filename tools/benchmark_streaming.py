"""Read the original benchmark snapshots; never copy linked test_media."""

# Shared test baselines: restore only referenced retired inputs, as independent copies.
import pathlib as _fixture_pathlib, sys as _fixture_sys
_fixture_root=next(p for p in _fixture_pathlib.Path(__file__).resolve().parents if (p/'tools/test_materials.py').is_file())
_fixture_sys.path.insert(0,str(_fixture_root/'tools'))
from test_materials import enable_legacy as _enable_legacy_materials
_enable_legacy_materials(__file__)

import sys,os,time,json,sqlite3,threading,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
os.environ['TEMP']=os.environ['TMP']=str(ROOT/'build/performance-temp')
from benchmark_modules import memory
from corporium import language_exchange, project_backup
from contextlib import closing
OUT=Path(os.environ.get('CORPORIUM_BENCH_OUTPUT',str(ROOT/'build/performance-streaming-20261016'))).resolve()
if not OUT.is_relative_to(ROOT/'build'):raise ValueError('Benchmark output must stay under build/')
OUT.mkdir(parents=True,exist_ok=True)

def worker(n,kind):
    def guard():
        while True:
            if memory()['rss_mib']>1536:os._exit(75)
            time.sleep(.1)
    threading.Thread(target=guard,daemon=True).start()
    source=ROOT/f'build/performance-20261016/backup-{n}.sqlite3'
    start=time.perf_counter()
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row;db.execute('PRAGMA temp_store=FILE');db.execute('PRAGMA cache_size=-8192');db.execute('BEGIN')
        if kind=='backup':result=project_backup.prepare(db,source)
        else:result=language_exchange.prepare(db,source,'ordos',json_only=kind=='json')
    elapsed=time.perf_counter()-start;metrics=memory()
    (OUT/f'{n}-{kind}-export.json').write_text(json.dumps(dict(n=n,kind=kind,seconds=elapsed,bytes=result['size'],**metrics),indent=2),encoding='utf8')
    path=language_exchange.staged(source,result['token'],'project-backup' if kind=='backup' else 'language-json' if kind=='json' else 'export')
    if kind=='backup':
        target=OUT/f'restored-{n}.sqlite3'
        if target.exists():raise RuntimeError('Choose a fresh benchmark output directory')
        project_backup.restore(path,target)
        with closing(sqlite3.connect(source)) as before,closing(sqlite3.connect(target)) as after:
            for (table,) in before.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                assert before.execute('SELECT COUNT(*) FROM "'+table+'"').fetchone()==after.execute('SELECT COUNT(*) FROM "'+table+'"').fetchone(),table
        verified='restored, all table counts match'
    else:
        doc=language_exchange.read(path)
        try:
            assert language_exchange.info(doc)['sentences']==n
            assert len(doc['corpus_units'])==n*26+n//5
        finally:doc.close()
        verified='disk-backed parse, sentence and unit counts match'
    row=dict(n=n,kind=kind,seconds=elapsed,bytes=result['size'],**metrics,verification=verified,verify_seconds=time.perf_counter()-start-elapsed,total_peak_mib=memory()['peak_mib'])
    (OUT/f'{n}-{kind}.json').write_text(json.dumps(row,indent=2),encoding='utf8');print(row,flush=True)

if __name__=='__main__':
    if len(sys.argv)>1:worker(int(sys.argv[1]),sys.argv[2])
    else:
        for n in (10000,50000):
            for kind in ('backup','json','package'):
                with (OUT/f'{n}-{kind}.log').open('w',encoding='utf8') as log:
                    p=subprocess.Popen([sys.executable,__file__,str(n),kind],stdout=log,stderr=subprocess.STDOUT)
                    try:rc=p.wait(timeout=600)
                    except subprocess.TimeoutExpired:p.kill();p.wait();rc=-1
                print(n,kind,rc,flush=True)
