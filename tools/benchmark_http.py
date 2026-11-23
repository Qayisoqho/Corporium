"""Small concurrent read burst against the isolated performance preview only."""
import json,time,statistics,urllib.request,concurrent.futures
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];out=ROOT/'build/performance-20261016'
f=json.loads((out/'fixture-50000.json').read_text(encoding='utf8'))
paths=['/api/entries?language=ordos&page_size=20','/api/lexeme?language=ordos&id='+f['lexeme'],'/api/timeline-detail?language=ordos&start=0&end=60000&id='+f['session'],'/api/morphemes?language=ordos&page_size=30']*3
def request(path):
 start=time.perf_counter()
 try:
  with urllib.request.urlopen('http://127.0.0.1:8790'+path,timeout=60) as response:data=response.read();status=response.status
  json.loads(data);return dict(path=path,status=status,seconds=time.perf_counter()-start,bytes=len(data))
 except Exception as e:return dict(path=path,status='error',seconds=time.perf_counter()-start,error=str(e))
start=time.perf_counter()
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(request,paths))
result=dict(clients=4,requests=len(rows),elapsed=time.perf_counter()-start,median_s=statistics.median(r['seconds'] for r in rows),max_s=max(r['seconds'] for r in rows),errors=sum(r['status']!=200 for r in rows),rows=rows)
(out/'http-concurrency.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(result,ensure_ascii=False))
