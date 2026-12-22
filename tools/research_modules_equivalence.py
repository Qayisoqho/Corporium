"""Compare old/new read semantics on the immutable synthetic baseline."""

# Shared test baselines: restore only referenced retired inputs, as independent copies.
import pathlib as _fixture_pathlib, sys as _fixture_sys
_fixture_root=next(p for p in _fixture_pathlib.Path(__file__).resolve().parents if (p/'tools/test_materials.py').is_file())
_fixture_sys.path.insert(0,str(_fixture_root/'tools'))
from test_materials import enable_legacy as _enable_legacy_materials
_enable_legacy_materials(__file__)

import hashlib,json,os,sqlite3,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];LAB=ROOT/'build/modules-scale-20261021'
os.environ['TEMP']=os.environ['TMP']=str(ROOT/'build/q')
sys.path.insert(0,str(ROOT))
old='--old' in sys.argv
archived_source = LAB/'before-source'
use_archive = old
if use_archive:
    sys.path.insert(0, str(archived_source))
if use_archive and not (archived_source/'corporium'/'__init__.py').is_file():
    # Benchmarks can still load a flat snapshot captured before the package move.
    import analysis_workspace as analysis, analysis_fields, corpus_statistics, grammar, morpheme_colors, timeline
else:
    from corporium import analysis_workspace as analysis, analysis_fields, corpus_statistics, grammar, morpheme_colors, timeline

f=json.loads((LAB/'fixture.json').read_text(encoding='utf-8'));db=sqlite3.connect((LAB/'baseline.sqlite3').as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row;db.execute('BEGIN')
results={}
def retain(name,value):
    raw=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')
    results[name]=dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
    print(name,results[name],flush=True)
for name,conditions,scope in [
    ('form',[dict(field='form',value='ger')],dict(source='all')),
    ('combined',[dict(field='morpheme',value='n'),dict(field='tag',value='GEN',relation='same_word')],dict(source='corpus',text_id=f['texts'][0])),
    ('independent',[dict(field='form',value='bi',mode='contains')],dict(source='independent'))]:
    q=analysis_fields.prepare(db,'ordos',analysis.normalize(dict(conditions=conditions,scope=scope)))
    result=analysis.calculate(db,'ordos',q);retain(name,result)
    if name=='form':hits=result['hits'][:60]
    elif name=='independent':hits+=result['hits'][:20]
for source in ('all','independent'):
    retain('audit-'+source,grammar.audit(db,dict(language='ordos',source=source,lower='true',issue='usage',tag=f['tag'],page='2')))
retain('cards',analysis.materialize(db,hits))
retain('timeline',timeline.detail(db,'ordos',dict(id=f['session'],start='0',end='60000')))
retain('statistics',corpus_statistics.calculate(db,'ordos',corpus_statistics.normalize(dict(mode='language'))))
assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close()
expected=json.loads((LAB/'baseline-hash.json').read_text())['sha256']
assert hashlib.file_digest((LAB/'baseline.sqlite3').open('rb'),'sha256').hexdigest()==expected
(LAB/('equivalence-before.json' if old else 'equivalence-after.json')).write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
if not old:
    before=json.loads((LAB/'equivalence-before.json').read_text(encoding='utf-8'));assert before==results,(before,results)
    print('All old/new payloads match, baseline hash unchanged.',flush=True)
