import os,sys,json,importlib.util,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ['TEMP']=os.environ['TMP']=str(ROOT/'build/performance-temp')
from corporium import server, lexicon, dictionary_search, timeline, dictionary_data
out=ROOT/'build/performance-after-20261016';server.DB=out/'synthetic-1000.sqlite3'
def old(name):
 spec=importlib.util.spec_from_file_location('before_'+name,out/(name+'.py'));mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
oldlex=old('lexicon');oldsearch=old('dictionary_search');oldt=old('timeline');f=json.loads((out/'fixture-1000.json').read_text(encoding='utf8'))
checks=[]
with server.connect(audit=False) as db:
 # Roll back every synthetic mutation after comparing implementations on the same snapshot.
 db.execute('SAVEPOINT compare')
 before=oldlex.auto_link_plan(db,'ordos');after=lexicon.auto_link_plan(db,'ordos');assert before==after;checks.append('auto plan including token identical')
 word=db.execute("SELECT form,gloss FROM corpus_units WHERE kind='word' AND active=1 AND form NOT LIKE '%-%' LIMIT 1").fetchone()
 xid=f['lexeme'];r=db.execute('SELECT body FROM lexemes WHERE id=?',(xid,)).fetchone();b=json.loads(r[0]);b['usages'][0]['senses'][0]['short_gloss']=word['gloss'];db.execute('UPDATE lexemes SET headword=?,body=? WHERE id=?',(word['form'],json.dumps(b,ensure_ascii=False),xid))
 before=oldlex.auto_link_plan(db,'ordos');after=lexicon.auto_link_plan(db,'ordos');assert before==after;assert before['matches'] or before['already_linked'];checks.append('dense matching plan, order and token identical')
 rows=[{**dict(r),'body':dictionary_data.resolve(db,json.loads(r['body']))} for r in db.execute('SELECT * FROM lexemes')]
 a=oldsearch.SearchIndex(db,'ordos',rows);b=dictionary_search.SearchIndex(db,'ordos',rows)
 assert a.fields==b.fields, {k:(a.fields.get(k),b.fields.get(k)) for k in set(a.fields)|set(b.fields) if a.fields.get(k)!=b.fields.get(k)}
 for r in rows:assert {k:set(v) for k,v in a.documents[r['id']].items()}=={k:set(v) for k,v in b.documents[r['id']].items()},r['id']
 checks.append('all dictionary field values and catalog identical')
 for q in ({'id':f['session'],'start':0,'end':60000},{'id':f['session'],'complete':'1'}):
  assert oldt.detail(db,'ordos',q)==timeline.detail(db,'ordos',q)
 checks.append('timeline window and complete payload identical')
 db.execute('ROLLBACK TO compare');db.execute('RELEASE compare')
(out/'equivalence.json').write_text(json.dumps(checks,indent=2),encoding='utf8');print(checks)


