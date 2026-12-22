"""Mutating collaboration scenarios, on the generated isolated fixture only."""
import sys,time,json,base64,cProfile,pstats,io
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from benchmark_modules import ROOT,Bench,dump,memory,encode,uid
from corporium import server, phonology, categories, timeline, object_media, lexicon, grammar_survey
out=Path(sys.argv[1]).resolve();n=int(sys.argv[2]);assert out.is_relative_to(ROOT/'build')
server.DB=out/f'synthetic-{n}.sqlite3';f=json.loads((out/f'fixture-{n}.json').read_text(encoding='utf8'));bench=Bench(out);rows=[]
def api(path,b=None):return bench.call(path,b)[0]
def undo():
 s=api('/api/undo-state?language=ordos');return api('/api/undo',{'generation':s['generation'],'_language':'ordos'})
def measure(name,fn):
 t=time.perf_counter()
 try:r=fn();row=dict(operation=name,status='ok',seconds=time.perf_counter()-t,result=r,**memory())
 except Exception as e:row=dict(operation=name,status='error',seconds=time.perf_counter()-t,error=str(e))
 rows.append(row);dump(out/f'extra-{n}.json',rows);print(encode(row),flush=True)
measure('startup',lambda:server.init())
# Populated management and phonology, using domain-level validation.
with server.connect(audit=False) as db:
 for k in ('pos','morph','grammar'):
  for i in range(30):categories.ensure(db,'ordos',k,'性能类'+str(i))
 for i in range(100):timeline.hierarchy.catalog_mutate(db,'speaker-save',dict(name='测试发言人'+str(i),metadata={}))
 config={axis:[dict(id=value,label=value,matches=[value]) for value in values] for axis,values in [('initials',['m','p','t','k']),('finals',['a','i','u','ai']),('tones',['55','21','35','51'])]}
 phonology.mutate(db,'ordos',dict(action='settings',token=phonology.get(db,'ordos')['token'],**config))
 asset=next(dict(r) for r in db.execute('SELECT * FROM timeline_media') if Path(r['path']).suffix.lower()=='.wav');asset['metadata']=json.loads(asset['metadata'])
 ex=db.execute('SELECT id FROM dictionary_examples LIMIT 1').fetchone()[0]
 for kind,rid in [('lexeme',f['lexeme']),('independent',ex)]:
  owner=object_media.owner(db,kind,rid);body=object_media.validate_body(db,dict(start_ms=0,end_ms=1000),asset,owner,kind)
  db.execute('INSERT INTO object_media VALUES(?,?,?,?,?,?,?,1)',(uid(),'ordos',kind,rid,asset['id'],encode(body),0))
measure('management_populated',lambda:dict(classes=len(api('/api/classes?language=ordos')),people=len(api('/api/collaborators')['speakers'])))
measure('independent_library_search',lambda:dict(total=api('/api/example-library?language=ordos&source=independent&q=合成')['total']))
measure('object_media_shared_asset',lambda:dict(lexeme=len(api('/api/object-media?kind=lexeme&id='+f['lexeme'])['items']),independent=len(api('/api/object-media?kind=independent&id='+ex)['items'])))
def phon():
 before=api('/api/homophone-phonology?language=ordos');r=api('/api/homophone-phonology-save',dict(action='confirm_unique',all=True,token=before['token'],_language='ordos'));table=api('/api/homophones?language=ordos&view=phonology');assert table['blocks'];undo();return dict(assignments=len(r['assignments']),blocks=len(table['blocks']))
measure('phonology_confirm_table_undo',phon)
def morph():
 b=dict(headword='perf-new-unique',body={'word_structure':{'analyses':[{'id':'a','title':'性能新增分析','components':[{'id':'c','form':'perf-unique-morph','gloss':'性能新增义','readings':['ma55']}]}]}},_language='ordos')
 p=api('/api/morpheme-save-preview',b);r=api('/api/lexeme-save',{**b,'morpheme_confirmation':p['token']});links=api('/api/morpheme-components?language=ordos&id='+r['id']);assert links['items'][0]['link'];undo();return dict(auto_linked=True)
measure('lexeme_component_morpheme_undo',morph)
def edit_stats():
 query={'conditions':[{'field':'form','value':'benchold'}]};before=api('/api/analysis-run',{'query':query,'_language':'ordos'})
 e=api('/api/entries?language=ordos&page_size=20')['items'][0];old=e['words'][0]['form'];e['words'][0]['form']='perf-edited'
 api('/api/save',{**e,'_language':'ordos'});after=api('/api/analysis-run',{'query':query,'_language':'ordos'});audit=api('/api/grammar-audit?language=ordos&issue=pending');api('/api/survey-detail?language=ordos&id='+f['survey']);api('/api/timeline-detail?language=ordos&id='+f['session']);undo()
 assert before['summary']['hits']==after['summary']['hits']+1
 return dict(before_hits=before['summary']['hits'],after_hits=after['summary']['hits'],pending=audit['total'],cache_invalidated=not after['cached'])
measure('word_edit_check_stats_survey_timeline_undo',edit_stats)
def excel():
 u=api('/api/excel-inspect',dict(data=base64.b64encode((ROOT/'test_media/珠巾蔑儿干.xlsx').read_bytes()).decode(),_language='ordos'))
 c=dict(index=0,title='性能Excel导入',start=2,mappings=[dict(column=4,target='ipa'),dict(column=5,target='form'),dict(column=6,target='gloss'),dict(column=7,target='notes')])
 p=api('/api/excel-preview',dict(token=u['token'],sheets=[c],_language='ordos'));r=api('/api/excel-import',dict(token=u['token'],sheets=[c],signature=p['signature'],_language='ordos'))
 exported=api('/api/excel-export',dict(ids=[*r['ids'],f['texts'][0]],_language='ordos'));undo();return dict(imported=r['count'],xlsx_bytes=len(base64.b64decode(exported['data'])),sheets=2)
measure('excel_import_export_undo',excel)
def isolation():
 lang=api('/api/save-language',{'name':'性能隔离语言','metadata':{}})['id'];counts=api('/api/dictionary-counts?language='+lang);entries=api('/api/entries?language='+lang);assert entries['total']==0 and counts=={'lexemes':0,'morphemes':0};return dict(other_language_empty=True)
measure('language_isolation',isolation)
with server.connect(audit=False) as db:
 assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';lexicon.validate_links(db);grammar_survey.validate(db)
print('EXTRA DONE',flush=True)
