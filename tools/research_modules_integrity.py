"""Validate the last replace/undo database and the immutable baseline."""

# Shared test baselines: restore only referenced retired inputs, as independent copies.
import pathlib as _fixture_pathlib, sys as _fixture_sys
_fixture_root=next(p for p in _fixture_pathlib.Path(__file__).resolve().parents if (p/'tools/test_materials.py').is_file())
_fixture_sys.path.insert(0,str(_fixture_root/'tools'))
from test_materials import enable_legacy as _enable_legacy_materials
_enable_legacy_materials(__file__)

import hashlib,json,os,sqlite3,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];LAB=ROOT/'build/modules-scale-20261021'
os.environ['TEMP']=os.environ['TMP']=str(ROOT/'build/q');sys.path.insert(0,str(ROOT))
from corporium import lexicon, timeline, manual_status
def open_db(name):
    db=sqlite3.connect((LAB/name).as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row;return db
def digest(db,table):
    h=hashlib.sha256();count=0
    for source in db.execute('SELECT * FROM "'+table+'" ORDER BY id'):
        row=manual_status.row(table,dict(source));row.pop('revision',None)
        if 'body' in row:
            try:row['body']=json.loads(row['body'])
            except (TypeError,ValueError):pass
        h.update(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8'));h.update(b'\n');count+=1
    return dict(sha256=h.hexdigest(),rows=count)
base=open_db('baseline.sqlite3');restored=open_db('work-after.sqlite3')
result=dict(integrity=restored.execute('PRAGMA integrity_check').fetchone()[0],tables={})
lexicon.validate_links(restored);timeline.hierarchy.validate(restored);result['full_reference_checks']='ok'
# Undo advances revisions and analysis versions/history. Compare linguistic tables
# by stable content; use the already-established retired-status compatibility rule.
for table in ('entries','dictionary_examples','lexemes','morphemes','corpus_units','lexical_links','unit_segments','component_links','lexical_reviews','annotation_layers','annotation_cells','grammar_tags','timeline_sessions','timeline_tracks','timeline_intervals'):
    a=digest(base,table);b=digest(restored,table);result['tables'][table]=dict(baseline=a,restored=b,equal=a==b)
result['baseline_unchanged']=hashlib.file_digest((LAB/'baseline.sqlite3').open('rb'),'sha256').hexdigest()==json.loads((LAB/'baseline-hash.json').read_text())['sha256']
base.close();restored.close();(LAB/'integrity-final.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False),flush=True)
assert result['integrity']=='ok' and result['baseline_unchanged'] and all(r['equal'] for r in result['tables'].values())
