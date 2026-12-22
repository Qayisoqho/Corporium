"""Use one stress baseline and one comprehensive functional project.

The baseline is never opened by the application. Every run has its own writable
copy, and check runs remove their temporary copy after recording their results.
"""
import argparse
import copy
import importlib
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time
from urllib.parse import urlencode

try:
    from . import test_materials as materials, preview
except ImportError:
    import test_materials as materials
    import preview

ROOT = Path(__file__).resolve().parents[1]
VALIDATORS = [('lexicon', 'validate_links'), ('lexicon', 'validate_unit_references')]
VALIDATORS += [(name, 'validate') for name in (
    'dictionary_data', 'morpheme_registry', 'morphology', 'annotations', 'grammar',
    'grammaticality', 'grammar_survey', 'timeline_hierarchy', 'timeline_text_order',
    'code_switching', 'collaborators', 'homonyms', 'fieldwork_notes', 'object_media')]


def checkout(profile, directory):
    state = materials.build_path(Path(directory) / 'ui.sqlite3').parent
    if state.exists() and any(state.iterdir()):
        raise ValueError('Use an empty working directory; existing work is never replaced')
    path = materials.checkout(profile, state / 'ui.sqlite3')
    metadata = dict(format=preview.FORMAT, seeded=True, profile=profile,
                    baseline_sha256=materials.catalog()['profiles'][profile]['sha256'])
    (state / preview.MARKER).write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    return state, metadata


def stable(value):
    if isinstance(value, list):
        return [stable(v) for v in value]
    if isinstance(value, dict):
        return {k: stable(v) for k, v in value.items() if k not in (
            'revision', 'gloss_revision', 'version', 'generation', 'token', 'elapsed_ms')}
    return value


def check(server, profile, *, full=False):
    report = dict(profile=profile, source=str(ROOT), python=sys.version, timings={}, assertions=[])
    print('CHECK integrity and fixture counts',profile,flush=True)
    def api(route, body=None, **query):
        return preview.call(server, '/api/' + route + ('?' + urlencode(dict(language='ordos', **query)) if body is None else ''),
                            None if body is None else dict(_language='ordos', **body))
    def measure(name, function, rounds=3):
        samples=[]
        for _ in range(rounds):
            start=time.perf_counter();result=function();samples.append(round((time.perf_counter()-start)*1000,3))
        report['timings'][name]=dict(samples_ms=samples, median_ms=statistics.median(samples))
        print(name, samples, flush=True)
        return result
    with server.connect(audit=False) as db:
        report['integrity_mode']='integrity_check' if full else 'quick_check'
        report['integrity']=db.execute('PRAGMA '+report['integrity_mode']).fetchone()[0]
        assert report['integrity']=='ok'
        assert not list(db.execute('PRAGMA foreign_key_check'))
        report['counts']={t:db.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in (
            'entries','dictionary_examples','lexemes','morphemes','lexical_links','independent_links',
            'gloss_bindings','object_media','timeline_sessions','timeline_intervals','annotation_cells')}
        if profile=='stress':
            assert report['counts']['entries']>=60000 and report['counts']['dictionary_examples']>=51000
            assert report['counts']['independent_links']>=11000 and report['counts']['lexical_links']>=269934
        first=dict(db.execute("SELECT e.id,e.text_id FROM entries e JOIN texts t ON e.text_id=t.id WHERE t.language_id='ordos' ORDER BY e.rowid LIMIT 1").fetchone())
        example=db.execute("SELECT id FROM dictionary_examples WHERE language_id='ordos' ORDER BY rowid LIMIT 1").fetchone()[0]
        word=db.execute("SELECT id FROM lexemes WHERE language_id='ordos' ORDER BY rowid LIMIT 1").fetchone()[0]
        morph=db.execute("SELECT id FROM morphemes WHERE language_id='ordos' ORDER BY rowid LIMIT 1").fetchone()[0]
        timeline=db.execute("SELECT id FROM timeline_sessions WHERE language_id='ordos' ORDER BY rowid LIMIT 1").fetchone()
    reads=[('texts',{}),('entries',dict(text=first['text_id'],page_size=20)),
           ('entries',dict(q='GEN',field='all',page_size=20)),
           ('example-library',dict(source='independent',page_size=20)),
           ('lexemes',dict(summary=1,counts=0,page_size=30)),('lexeme',dict(id=word)),
           ('morpheme',dict(id=morph)),('analysis-records',{}),('grammar-tags',dict(tag_page=1)),
           ('example-groups-library',{}),('dictionary-examples',dict(id=word,paged=1))]
    if timeline:reads.append(('timeline-detail',dict(id=timeline[0],start=0,end=60000)))
    for i,(route,query) in enumerate(reads):measure(str(i)+'.'+route,lambda r=route,q=query:api(r,**q))
    def undo(route='undo'):
        return api(route,dict(generation=api('undo-state')['generation']))
    # Compare complete authoritative sentence bodies and annotation cells after
    # each transition, ignoring only increasing revision counters.
    for kind,rid in (('corpus',first['id']),('independent',example)):
        def snapshot():
            d=api('annotations',kind=kind,id=rid)
            return stable(dict(body=d['body'],cells=d['cells']))
        before=snapshot();data=api('annotations',kind=kind,id=rid)
        data['body']['translation'] += ' [shared fixture undo probe]'
        data.update(before=data['cells'],slot_ids=[w['id'] for w in data['words']])
        measure(kind+'.save',lambda:api('inline-save',data),1)
        edited=snapshot();assert edited!=before
        measure(kind+'.undo',undo,1);assert snapshot()==before
        measure(kind+'.redo',lambda:undo('redo'),1);assert snapshot()==edited
        undo();assert snapshot()==before
        report['assertions'].append(kind+' save/undo/redo/undo exact body and annotations')
    # Dictionary metadata uses the same application undo path as sentence edits.
    original=api('lexeme',id=word);data=copy.deepcopy(original)
    data['body']['notes']=data['body'].get('notes','')+' [shared fixture dictionary probe]'
    measure('dictionary.save',lambda:api('lexeme-save',data),1)
    assert stable(api('lexeme',id=word))!=stable(original)
    measure('dictionary.undo',undo,1)
    assert stable(api('lexeme',id=word))==stable(original)
    report['assertions'].append('dictionary edit/undo exact detail')
    if profile=='functional':
        with server.connect(audit=False) as db:
            assets=[r[0] for r in db.execute("SELECT path FROM timeline_media WHERE storage='link'")]
            assert assets and all(Path(p).is_file() for p in assets)
            assert db.execute('SELECT COUNT(*) FROM object_media').fetchone()[0]>=3
        report['assertions'].append('existing audio/video references resolve; three object-media scopes present')
    if profile=='stress':
        def relation_rows(table):
            with server.connect(audit=False) as db:
                rows=[]
                for row in db.execute('SELECT * FROM '+table+' ORDER BY id'):
                    value=dict(row)
                    if 'payload' in value:value['payload']=json.loads(value['payload'])
                    rows.append(stable(value))
                return rows
        for table in ('lexical_links','independent_links'):
            before=relation_rows(table)
            with server.connect(audit=False) as db:
                if table=='lexical_links':
                    items=[dict(r) for r in db.execute("SELECT id,revision FROM lexical_links WHERE language_id='ordos' ORDER BY id LIMIT 100")]
                    route='lexeme-unlink';body=dict(items=items)
                else:
                    target=db.execute('SELECT lexeme_id FROM independent_links GROUP BY lexeme_id ORDER BY COUNT(*) DESC LIMIT 1').fetchone()[0]
                    items=[dict(r) for r in db.execute('SELECT DISTINCT d.id,d.revision FROM independent_links l JOIN dictionary_examples d ON d.id=l.example_id WHERE l.lexeme_id=? ORDER BY d.id LIMIT 20',(target,))]
                    route='dictionary-examples-unlink';body=dict(lexeme_id=target,items=items)
            measure(table+'.batch-unlink',lambda:api(route,body),1)
            assert len(relation_rows(table))<len(before)
            measure(table+'.batch-undo',undo,1)
            assert relation_rows(table)==before,table+' batch undo changed an association'
            report['assertions'].append(table+' batch unlink/undo exact relations')
        from corporium import long_tasks
        def analysis():
            job=api('task-start',dict(kind='operation',request=dict(operation='analysis-run',body=dict(query=dict(kind='counts',scope=dict(mode='language'))))))['id']
            try:
                long_tasks.JOBS[job]['future'].result(timeout=300)
                result=api('task-status',id=job)
                assert result['state']=='done',result
                return result['result']
            finally:api('task-forget',dict(id=job))
        analyzed=measure('analysis.counts',analysis,1)
        report['analysis_summary']=analyzed['summary']
    if full:
        report['validation_seconds']={}
        with server.connect(audit=False) as db:
            for module,method in VALIDATORS:
                print('VALIDATE',module+'.'+method,flush=True);started=time.perf_counter()
                getattr(importlib.import_module(f'corporium.{module}'),method)(db)
                report['validation_seconds'][module+'.'+method]=round(time.perf_counter()-started,3)
                report['assertions'].append(module+'.'+method)
    report['ok']=True
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['checkout','check','serve'])
    parser.add_argument('--profile',choices=['stress','functional'],default='functional')
    parser.add_argument('--directory',type=Path)
    parser.add_argument('--port',type=int,default=8916)
    parser.add_argument('--full',action='store_true',help='Validate every relation family')
    args=parser.parse_args()
    if not 1<=args.port<=65535:parser.error('Invalid port')
    if args.command=='check':
        if args.directory:parser.error('check always uses a temporary independent working copy')
        parent=materials.build_path(ROOT/'build/shared-test-runs/.guard').parent;parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=args.profile+'-',dir=parent) as temporary:
            print('CHECKOUT',args.profile,'into an independent temporary project',flush=True)
            state,metadata=checkout(args.profile,temporary)
            print('INITIALIZE',state,flush=True)
            server=preview.prepare(state,metadata)
            report=check(server,args.profile,full=args.full)
            folder=ROOT/'build/shared-test-results';folder.mkdir(exist_ok=True)
            output=folder/(args.profile+'-'+time.strftime('%Y%m%d-%H%M%S')+'.json')
            output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            print('PASS',output,flush=True)
    else:
        state,metadata=checkout(args.profile,args.directory or ROOT/('build/shared-'+args.profile))
        if args.command=='checkout':print(state);return
        server=preview.prepare(state,metadata)
        with server.ThreadingHTTPServer(('127.0.0.1',args.port),server.Handler) as listener:
            print('READY http://127.0.0.1:'+str(args.port)+'/?ui=zh-CN',flush=True)
            try:listener.serve_forever()
            except KeyboardInterrupt:pass


if __name__=='__main__':main()
