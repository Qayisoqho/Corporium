
# Shared test baselines: restore only referenced retired inputs, as independent copies.
import pathlib as _fixture_pathlib, sys as _fixture_sys
_fixture_root=next(p for p in _fixture_pathlib.Path(__file__).resolve().parents if (p/'tools/test_materials.py').is_file())
_fixture_sys.path.insert(0,str(_fixture_root/'tools'))
from test_materials import enable_legacy as _enable_legacy_materials
_enable_legacy_materials(__file__)

import shutil,json,subprocess,sys,time
from pathlib import Path
root=Path.cwd();before=root/'build/performance-20261016';out=root/'build/performance-after-20261016'
results=[]
for n in (1000,10000,50000):
 if not (out/f'synthetic-{n}.sqlite3').exists():shutil.copy2(before/f'backup-{n}.sqlite3',out/f'synthetic-{n}.sqlite3')
 shutil.copy2(before/f'fixture-{n}.json',out/f'fixture-{n}.json')
 for op in ('dictionary','timeline','timeline_seek','timeline_complete','auto_match'):
  with (out/f'{n}-{op}.log').open('w',encoding='utf8') as log:
   p=subprocess.Popen([sys.executable,'tools/benchmark_modules.py','--output',str(out),'--size',str(n),'--worker',op],stdout=log,stderr=subprocess.STDOUT)
   try:rc=p.wait(timeout=150);status='ok' if rc==0 else 'error'
   except subprocess.TimeoutExpired:p.kill();p.wait();status='timeout'
  file=out/f'{n}-{op}.json';r=json.loads(file.read_text(encoding='utf8')) if file.exists() else {};r.update(n=n,operation=op,status=r.get('status',status));results.append(r)
  (out/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8');print(n,op,status,flush=True)
