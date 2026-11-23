"""Sequential follow-ups; waits for base run to finish to avoid competing workloads."""
import sys,json,time,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];out=ROOT/'build/performance-20261016'
while True:
 try:
  rows=json.loads((out/'results.json').read_text(encoding='utf8'))
  if any(r['n']==50000 and r['operation']=='backup' for r in rows):break
 except (ValueError,FileNotFoundError):pass
 time.sleep(10)
steps=[]
def run(label,args,limit):
 with (out/(label+'.log')).open('w',encoding='utf8') as f:
  start=time.perf_counter();p=subprocess.Popen([sys.executable,*args],stdout=f,stderr=subprocess.STDOUT)
  try:rc=p.wait(timeout=limit);status='ok' if rc==0 else 'error'
  except subprocess.TimeoutExpired:p.kill();p.wait();status='timeout'
 steps.append(dict(task=label,status=status,wall_s=time.perf_counter()-start));(out/'followups.json').write_text(json.dumps(steps,indent=2),encoding='utf8');print(steps[-1],flush=True)
for n in (1000,10000,50000):run('backup-json-'+str(n),['tools/benchmark_modules.py','--output',str(out),'--size',str(n),'--worker','full_backup'],120)
for n in (1000,10000,50000):run('collaboration-'+str(n),['tools/benchmark_collaboration.py',str(out),str(n)],300)
run('media',['tools/benchmark_media.py',str(out)],300)
run('profiles',['tools/benchmark_profiles.py',str(out)],300)
print('FOLLOWUPS DONE',flush=True)
