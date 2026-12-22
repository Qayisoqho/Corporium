"""Media-only benchmark, strictly links source files; generates compact wave caches only."""
import sys,time,json,statistics
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from benchmark_modules import ROOT,dump,memory,size
from corporium import media_engine
out=Path(sys.argv[1]).resolve();assert out.is_relative_to(ROOT/'build')
db=out/'media-test'/'corpus.sqlite3';db.parent.mkdir(exist_ok=True)
results=[];assets=[]
for p in sorted((ROOT/'test_media').iterdir()):
 if p.suffix.lower() not in media_engine.EXTENSIONS:continue
 t=time.perf_counter()
 try:
  job=media_engine.import_media(db,{'path':str(p),'storage':'link'})['job']
  while (j:=media_engine.job_view(db,job))['state'] not in ('done','error'):time.sleep(.02)
  if j['state']=='error':raise ValueError(j['message'])
  a=media_engine.imported(db,job);assert a['storage']=='link' and Path(a['path']).resolve()==p.resolve();assets.append(a)
  row=dict(file=p.name,kind='link_probe',seconds=time.perf_counter()-t,bytes=p.stat().st_size,duration_s=a['metadata']['duration_ms']/1000,streams=a['metadata']['streams'])
 except Exception as e:row=dict(file=p.name,error=str(e))
 results.append(row);dump(out/'media-results.json',results)
# WAV, compressed music, compressed speech, and one video with audio. No media copies/proxies.
chosen=[]
for ext in ('.wav','.flac','.m4a','.mp4'):
 candidates=[a for a in assets if Path(a['path']).suffix.lower()==ext and a['metadata']['duration_ms']<=1800000 and any(s['type']=='audio' for s in a['metadata']['streams'])]
 if candidates:chosen.append(min(candidates,key=lambda a:a['metadata']['duration_ms']) if ext=='.mp4' else max(candidates,key=lambda a:a['metadata']['duration_ms']))
for a in chosen:
 t=time.perf_counter();p=media_engine.prepare(db,a,'wave');job=p['job']
 while (j:=media_engine.job_view(db,job))['state'] not in ('done','error'):
  if time.perf_counter()-t>180:media_engine.cancel(db,job)
  time.sleep(.05)
 row=dict(file=a['name'],kind='wave_prepare',seconds=time.perf_counter()-t,state=j['state'],duration_s=a['metadata']['duration_ms']/1000,**memory());results.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
 if j['state']=='done':
  before=size(db.parent);samples=[];payloads=[]
  for i in range(60):
   start=max(0,a['metadata']['duration_ms']-30000)*i/60;t=time.perf_counter();d=media_engine.wave_data(db,a,start,start+30000,1600);samples.append(time.perf_counter()-t);payloads.append(len(json.dumps(d)));assert d['ready']
  results.append(dict(file=a['name'],kind='wave_pan_60',median_s=statistics.median(samples),p95_s=sorted(samples)[56],max_s=max(samples),payload_max_bytes=max(payloads),cache_before=before,cache_after=size(db.parent),**memory()))
  assert size(db.parent)==before
 dump(out/'media-results.json',results)
assert not (db.parent/'media').exists()
assert not list(db.parent.rglob('*.mp4'))
dump(out/'media-storage.json',dict(source_total_bytes=sum(Path(a['path']).stat().st_size for a in assets),generated_cache_bytes=size(db.parent),copied_media=0,assets=len(assets),wave_assets=len(chosen)))
print('MEDIA DONE',flush=True)
