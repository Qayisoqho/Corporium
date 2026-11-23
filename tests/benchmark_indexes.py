"""Index-only comparison on a COPY of the synthetic benchmark database."""
import json, sqlite3, sys
from pathlib import Path
from benchmark_corpus import Bench, server

base = Path(sys.argv[1]).resolve()
assert (Path(__file__).resolve().parents[1] / 'build').resolve() in base.parents
out = base / 'index-comparison'
out.mkdir(exist_ok=False)
source = base / 'synthetic-10000.sqlite3'
target = out / source.name
with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as src, sqlite3.connect(target) as dst:
    src.backup(dst)
server.DB = target
with sqlite3.connect(target) as db:
    db.execute('CREATE INDEX bench_units_parent ON corpus_units(parent_id,active,position)')
    db.execute('CREATE INDEX bench_links_lexeme ON lexical_links(lexeme_id)')
    plans = list(db.execute('EXPLAIN QUERY PLAN SELECT * FROM corpus_units WHERE parent_id=? AND active=1 ORDER BY position', ('test',)))
(out / 'plans.json').write_text(json.dumps(plans), encoding='utf-8')
b = Bench(out)
b.measure(10000, '词典搜索', '/api/lexemes?language=ordos&q=lemma42', repeats=3)
for field, find, replacement in [('translation', '旧术语', '新术语'), ('form', 'benchold', 'benchnew')]:
    request = dict(field=field, find=find, replacement=replacement, text_id='', _language='ordos')
    p = b.measure(10000, field+'替换预览', '/api/text-replace-preview', request)
    assert len(p['changes']) == 2400 and not p['conflicts'] and not p['blocked']
    r = b.measure(10000, field+'替换应用', '/api/text-replace-apply', {**request, 'token':p['token'], 'keys':[c['key'] for c in p['changes']]})
    assert r['replacements'] == 2400
    b.undo(10000, field+'撤销批量替换')
with sqlite3.connect(target) as db:
    assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
print('DONE index comparison', flush=True)
