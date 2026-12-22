import sys,json,sqlite3,cProfile,pstats
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from benchmark_modules import ROOT,Bench,dump
from corporium import server
out=Path(sys.argv[1]).resolve();assert out.is_relative_to(ROOT/'build');server.DB=out/'synthetic-10000.sqlite3';b=Bench(out)
for name,path in [('dictionary','/api/lexemes?language=ordos&q=lemma42'),('audit','/api/grammar-audit?language=ordos&lower=true')]:
 p=cProfile.Profile();p.enable();b.call(path);p.disable();p.dump_stats(str(out/(name+'.prof')))
 with (out/(name+'-profile.txt')).open('w',encoding='utf8') as f:pstats.Stats(p,stream=f).strip_dirs().sort_stats('cumulative').print_stats(30)
with server.connect(audit=False) as db:
 plans=dict(independent_join=[list(r) for r in db.execute("EXPLAIN QUERY PLAN SELECT i.id,d.body FROM timeline_intervals i LEFT JOIN dictionary_examples d ON i.entry_id='independent:'||d.id WHERE i.session_id=?",('probe',))])
dump(out/'timeline-join-plan.json',plans)
print('PROFILES DONE',flush=True)
