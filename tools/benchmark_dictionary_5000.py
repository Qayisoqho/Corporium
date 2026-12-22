"""Isolated dictionary benchmarks; never opens the project's real database."""
import sys,json,time,sqlite3,cProfile,pstats,io,statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from corporium import server, lexicon, dictionary_search, dictionary_data, morpheme_registry, morpheme_search, morphology
OUT=ROOT/'build/dictionary-performance-20261019';OUT.mkdir(parents=True,exist_ok=True)
server.DB=OUT/'synthetic.sqlite3'
def seed():
 if server.DB.exists():return
 server.init()
 with sqlite3.connect(server.DB) as db:
  db.execute("INSERT INTO writing_types VALUES('han','ordos','汉字','Junicode',0,1)")
  for i in range(5000):
   b=lexicon.normalize({'notes':'调查备注 '+str(i),'orthographies':[{'type_id':'han','label':'汉字','font':'Junicode','text':'书写'+str(i)}],'usages':[{'pos':'名词' if i%2 else '动词','senses':[{'short_gloss':'释义'+str(i),'definition':'详细释义 '+('田野记录 '*8)}]}]})
   db.execute('INSERT INTO lexemes VALUES(?,?,?,?,1)',(f'x{i}','ordos',f'form-{i:05}',json.dumps(b,ensure_ascii=False)))
   db.execute('INSERT INTO morphemes VALUES(?,?,?,?,?,1)',(f'm{i}','ordos',f'part-{i:05}',1,json.dumps({'gloss':'语素'+str(i),'readings':['ma55'],'writings':[{'type_id':'han','text':'形'+str(i)}],'notes':''},ensure_ascii=False)))
  for i in range(1000):
   db.execute('INSERT INTO dictionary_examples VALUES(?,?,?,1)',(f'e{i}','ordos',json.dumps({'ipa':'ma55','translation':'关联例句 '+str(i),'notes':'','words':[],'targets':[{'lexeme_id':f'x{i}','usage_id':None,'sense_id':None}]})))
def run(label):
 summary=label!='before'
 operations={
  'page30':lambda db:lexicon.list_lexemes(db,'ordos',**({'summary':True} if summary else {})),
  'all5000':lambda db:lexicon.list_lexemes(db,'ordos',page_size='all',**({'summary':True} if summary else {})),
  'catalog':lambda db:dictionary_search.catalog(db,'ordos'),
  'writing_types':lambda db:dictionary_data.types(db,'ordos',catalog_only=summary),
  'morpheme30':lambda db:morpheme_registry.listing(db,'ordos'),
  'morpheme_catalog':lambda db:morpheme_search.catalog(db,'ordos'),
  'headword_search':lambda db:lexicon.list_lexemes(db,'ordos','form-049',search={'field':'headword'}),
  'detail_options_full':lambda db:morphology.options(db,'ordos'),
  'detail_options_scoped':lambda db:morphology.options(db,'ordos','x0'),
 }
 result={}
 for name,fn in operations.items():
  samples=[];queries=[];size=0
  for _ in range(3):
   count=[0];start=time.perf_counter()
   with server.connect(audit=False) as db:
    db.set_trace_callback(lambda sql:count.__setitem__(0,count[0]+1))
    data=fn(db);size=len(json.dumps(data,ensure_ascii=False).encode())
   samples.append((time.perf_counter()-start)*1000);queries.append(count[0])
  result[name]={'ms':samples,'median_ms':statistics.median(samples),'sql_statements':queries,'response_bytes':size}
 with server.connect(audit=False) as db:
  p=cProfile.Profile();p.enable();operations['catalog'](db);operations['all5000'](db);p.disable()
 stream=io.StringIO();pstats.Stats(p,stream=stream).sort_stats('cumulative').print_stats(35)
 (OUT/(label+'-profile.txt')).write_text(stream.getvalue(),encoding='utf8')
 (OUT/(label+'.json')).write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result),flush=True)
if __name__=='__main__':seed();run(sys.argv[1] if len(sys.argv)>1 else 'before')
