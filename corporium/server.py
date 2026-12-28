import json
import base64
import sqlite3
import uuid
import hashlib
import argparse
from corporium import web_assets
from contextlib import contextmanager, closing
from pathlib import Path
from corporium.paths import ASSET_ROOT
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer as BaseThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from corporium.corpus import parse, analyze, match, export_entry, compact_edited_pairs
from corporium.operations import organize
from corporium import metadata
from corporium import journal
from corporium import manual_status
from corporium import script_tags
from corporium import languages
from corporium import lexicon
from corporium import morpheme_registry
from corporium import quick_edit
from corporium import homophones
from corporium import synonyms
from corporium import phonology
from corporium import font_catalog
from corporium import dictionary_data
from corporium import homepage
from corporium import annotations
from corporium import read_views
from corporium import grammar
from corporium import grammaticality
from corporium import record_sources
from corporium import sentence_rows
from corporium import grammar_audit_cache
from corporium import grammar_usage
from corporium import save_validation
from corporium import segmentation
from corporium import categories
from corporium import long_tasks
from corporium import backup_policy
from corporium import punctuation
from corporium import text_replace
from corporium import dictionary_replace
from corporium import dictionary_batch
from corporium import sentence_dictionary
from corporium import sentence_completion
from corporium import auto_sentence_review
from corporium import dictionary_link_candidates
from corporium import corpus_search
from corporium import sentence_search_index
from corporium import gloss_search_index
from corporium import analysis_workspace
from corporium import timeline
from corporium import media_engine
from corporium import object_media
from corporium import recorder
from corporium import collaborators
from corporium import grammar_survey
from corporium import example_groups
from corporium import dictionary_expressions
from corporium import example_numbering
from corporium import survey_search
from corporium import fieldwork_notes
from corporium import code_switching
from corporium import survey_templates
from corporium import people_queries
from corporium import word_transfer
from corporium import language_exchange
from corporium import dictionary_organization
from corporium import excel_exchange
from corporium import docx_exchange
import tempfile
import shutil
from corporium import legal_notices
from corporium import ui_localization

ROOT = ASSET_ROOT
DB = ROOT / 'data' / 'corpus.sqlite3'


class ThreadingHTTPServer(BaseThreadingHTTPServer):
    # A workspace loads many scripts/fonts at once, sometimes from several windows.
    request_queue_size = 128

    def service_actions(self):
        from corporium import auto_persistent
        auto_persistent.maintain()


@contextmanager
def connect(*, audit=True, path=None, cancellable=False, observe_snapshot=False, deferred=False, restore=False, view_update=None, restore_changes=None, audit_tables=None, history_language=None, history_out=None, include_counts=False, sentence_edit=None):
    db = sqlite3.connect(DB if path is None else path, factory=record_sources.Connection)
    db.row_factory = sqlite3.Row
    record_sources.configure(db)
    from corporium import gloss_inheritance
    db.execute('PRAGMA foreign_keys=ON')
    gloss_token=gloss_inheritance.CURRENT.set(None)
    gloss_changes_token=gloss_inheritance.CHANGES.set(None)
    observer=grammar_audit_cache.Snapshot(db) if observe_snapshot else None
    observer_token=grammar_audit_cache.CURRENT.set(observer)
    sync_token = lexicon.synced_entries.set({})
    validation_token = save_validation.CURRENT.set(None)
    audit_promotion=None
    statistics_prior=None
    try:
        try:
            if cancellable:
                db.execute('PRAGMA temp_store=FILE');db.execute('PRAGMA cache_size=-8192')
                job=long_tasks.CURRENT.get()
                db.set_progress_handler(lambda:int(job['cancel'].is_set()),5000)
                db.execute('BEGIN' if deferred else 'BEGIN IMMEDIATE')
            if audit and (journal.action.get() or restore):
                # Bounded page reuse across the source, relation and history
                # writes of the same transaction.
                db.execute('PRAGMA cache_size=-65536')
                if not db.in_transaction:db.execute("BEGIN IMMEDIATE")
                save_validation.begin(db)
            if audit and restore and not journal.action.get():
                from corporium import read_views
                statistics_prior=read_views.token(db,'statistics')
                changes=restore_changes
            if audit and journal.action.get():
                if view_update is not None:view_update.begin(db)
                changes = journal.watch(db,tables=journal.TABLES if audit_tables is None or not save_validation.trusted(db) else audit_tables)
                if journal.action.get() in {journal.LABELS['/api/save'],journal.LABELS['/api/example-save']}:
                    from corporium import read_views
                    statistics_prior=read_views.token(db,'statistics')
                gloss_inheritance.CHANGES.set(changes)
                audit_promotion=grammar_audit_cache.prepare_promotion(db)
            yield db
            if db.total_changes and not example_numbering.needed(db):example_numbering.assign_missing(db)
            if audit and journal.action.get():
                association_removals=lexicon.association_removals_only(changes)
                grammaticality.normalize_rows(db,changes)
                manual_status.normalize_rows(db,changes)
                from corporium import dictionary_gloss_sync
                meaning_changes=gloss_inheritance.sync_meanings(db,changes)
                from corporium import dictionary_form_sync
                dictionary_form_sync.sync(db,changes)
                lexicon.sync_changes(db,changes,sentence_edit)
                lexicon.cleanup_retired_links(db,changes)
                gloss_inheritance.synchronize(db,changes,association_removals=association_removals)
                gloss_inheritance.validate_meaning_changes(db,meaning_changes)
                grammaticality.validate(db,changes)
                with save_validation.final_check(db):lexicon.validate_changes(db,changes,association_removals)
                collaborators.cleanup(db,changes)
                timeline.text_order.cleanup(db,changes)
                object_media.cleanup(db,changes)
                code_switching.sync_changes(db,changes)
                if any(t in object_media.SOURCES for t,_ in changes):
                    object_media.validate_pending(db,full=not save_validation.trusted(db))
                dictionary_expressions.validate_changes(db,changes)
                collaborators.validate_changes(db,changes)
                if any(t in example_groups.TABLES or t=='dictionary_examples' for t,_ in changes):example_groups.validate_changes(db,changes)
                if statistics_prior is not None:read_views.preserve_sentence_statistics(db,statistics_prior,changes)
                journal.record(db, changes, journal.action.get())
                if any(a!=b for a,b in changes.values()):analysis_workspace.invalidate(db)
                if view_update is not None:view_update.finish(db,changes)
                if history_out is not None and history_language is not None:
                    history_out['history'] = dict(journal.state(db, history_language), workspace_revision=journal.workspace_revision(db))
                    if include_counts:
                        history_out['counts'] = {
                            table: db.execute('SELECT count(*) FROM ' + table + (' WHERE language_id=?' if history_language != 'all' else ''),
                                              (history_language,) if history_language != 'all' else ()).fetchone()[0]
                            for table in ('lexemes', 'morphemes')
                        }
            elif audit and restore and statistics_prior is not None and changes is not None:
                read_views.preserve_sentence_statistics(db,statistics_prior,changes)
            save_validation.complete(db)
            if cancellable:long_tasks.committing(db)
            db.commit()
            if audit_promotion is not None:grammar_audit_cache.promote(db,audit_promotion,changes)
        except BaseException:
            # An interrupted progress handler must never interrupt the rollback.
            db.set_progress_handler(None,0)
            db.rollback()
            raise
    finally:
        save_validation.CURRENT.reset(validation_token)
        grammar_audit_cache.CURRENT.reset(observer_token)
        if observer is not None:observer.close()
        if audit_promotion is not None:audit_promotion.close()
        lexicon.synced_entries.reset(sync_token)
        gloss_inheritance.CURRENT.reset(gloss_token)
        gloss_inheritance.CHANGES.reset(gloss_changes_token)
        db.close()


def init(*, seed_default_language=True, source_mode='drop', progress=None):
    """Initialize or migrate; an example can supply its own first language."""
    from corporium import storage_optimization
    from corporium import independent_links
    from corporium import independent_annotations
    from corporium import source_schema
    from corporium import word_values
    def report(step):
        if progress is not None:progress(step,6)
    report(1)
    DB.parent.mkdir(exist_ok=True)
    validation_prior=None
    remove_word_copy=False
    # Preserve the complete pre-migration database, including old undo records.
    if DB.exists():
        with closing(sqlite3.connect(DB)) as old:
            validation_prior=save_validation.snapshot(old)
            remove_word_copy=independent_links.has_word_source(old)
            missing_languages=not old.execute("SELECT 1 FROM sqlite_master WHERE name='languages'").fetchone()
            missing_dictionary=not old.execute("SELECT 1 FROM sqlite_master WHERE name='morphology_analyses'").fetchone() or not old.execute("SELECT 1 FROM sqlite_master WHERE name='morph_class_templates'").fetchone()
            missing_class_order=categories.needed(old)
            missing_display_spacing=any(not {'space_before','space_after'}.issubset({r[1] for r in old.execute('PRAGMA table_info('+table+')')}) for table in ('writing_types','annotation_layers'))
            missing_sentence_layers='anchor' not in {r[1] for r in old.execute('PRAGMA table_info(annotation_layers)')} or not old.execute("SELECT 1 FROM sqlite_master WHERE name='category_classes'").fetchone()
            missing_track_tree=old.execute("SELECT 1 FROM sqlite_master WHERE name='timeline_tracks'").fetchone() and 'parent_id' not in {r[1] for r in old.execute('PRAGMA table_info(timeline_tracks)')}
            missing_track_color=old.execute("SELECT 1 FROM sqlite_master WHERE name='timeline_tracks'").fetchone() and 'color' not in {r[1] for r in old.execute('PRAGMA table_info(timeline_tracks)')}
            missing_session_order=old.execute("SELECT 1 FROM sqlite_master WHERE name='timeline_sessions'").fetchone() and 'position' not in {r[1] for r in old.execute('PRAGMA table_info(timeline_sessions)')}
            missing_text_order=not old.execute("SELECT 1 FROM sqlite_master WHERE name='timeline_text_orders'").fetchone()
            missing_notes=not old.execute("SELECT 1 FROM sqlite_master WHERE name='fieldwork_notes'").fetchone()
            missing_code_spans=any(not old.execute('SELECT 1 FROM sqlite_master WHERE name=?',(t,)).fetchone() for t in code_switching.TABLES)
            missing_survey=not old.execute("SELECT 1 FROM sqlite_master WHERE name='survey_nodes'").fetchone()
            missing_example_groups=example_groups.notes_needed(old) or dictionary_expressions.needed(old)
            missing_example_numbers=example_numbering.needed(old)
            missing_object_media=not old.execute("SELECT 1 FROM sqlite_master WHERE name='object_media'").fetchone()
            missing_organization=not old.execute("SELECT 1 FROM sqlite_master WHERE name='semantic_classes'").fetchone()
            missing_collaborators=not old.execute("SELECT 1 FROM sqlite_master WHERE name='collaborator_assignments'").fetchone()
            missing_inheritance=not old.execute("SELECT 1 FROM sqlite_master WHERE name='gloss_migrations'").fetchone()
            source_upgrade = record_sources.mode(old) == 'legacy' and source_mode != 'legacy'
            from corporium import association_rows
            association_upgrade=source_mode!='legacy' and association_rows.needed(old)
            if remove_word_copy or source_upgrade or association_upgrade or (source_mode!='legacy' and not word_values.enabled(old)) or independent_links.needed(old) or (source_mode!='legacy' and independent_annotations.needed(old)) or missing_display_spacing or missing_class_order or missing_example_numbers or missing_example_groups or grammaticality.corpus_rows_needed(old) or storage_optimization.needed(old) or missing_inheritance or script_tags.needed(old) or manual_status.needed(old) or missing_code_spans or missing_object_media or missing_organization or missing_survey or missing_notes or missing_collaborators or missing_languages or missing_dictionary or missing_sentence_layers or missing_track_tree or missing_track_color or missing_session_order or missing_text_order or old.execute('PRAGMA user_version').fetchone()[0]<4 or not old.execute("SELECT 1 FROM sqlite_master WHERE name='corpus_units'").fetchone():
                backup_policy.sqlite_snapshot(DB.parent/'backups',old,'languages' if missing_languages else 'lexicon')
    if remove_word_copy:
        with connect(audit=False) as db:
            independent_links.migrate_word_source(db)
            validation_prior=save_validation.snapshot(db)
    with connect() as db:
        report(2)
        word_values.install(db)
        db.executescript('''CREATE TABLE IF NOT EXISTS texts(id TEXT PRIMARY KEY,title TEXT,source TEXT,original TEXT,digest TEXT UNIQUE,errors TEXT);
        CREATE TABLE IF NOT EXISTS entries(id TEXT PRIMARY KEY,text_id TEXT,position INTEGER,body TEXT,revision INTEGER DEFAULT 1);
        CREATE INDEX IF NOT EXISTS entries_text ON entries(text_id,position);
        CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,entry_id TEXT,created TEXT,body TEXT,revision INTEGER);''')
        record_sources.views(db)
        metadata.initialize(db)
        journal.initialize(db)
        languages.initialize(db,seed_default=seed_default_language)
        code_switching.initialize(db)
        report(3)
        lexicon.initialize(db)
        independent_links.initialize(db)
        sentence_rows.initialize(db)
        from corporium import dictionary_rows
        dictionary_rows.initialize(db)
        from corporium import dictionary_relations
        dictionary_relations.initialize(db)
        report(4)
        analysis_workspace.initialize(db)
        timeline.initialize(db)
        object_media.initialize(db)
        collaborators.initialize(db)
        grammar_survey.initialize(db)
        example_groups.initialize(db)
        dictionary_expressions.initialize(db)
        fieldwork_notes.initialize(db)
        code_switching.rebuild(db)
        manual_status.migrate(db)
        script_tags.recover(db)
        from corporium import gloss_inheritance
        gloss_inheritance.initialize(db)
        gloss_inheritance.migrate(db)
        storage_optimization.migrate(db)
        from corporium import word_analysis_memory
        word_analysis_memory.initialize(db)
        if grammaticality.migrate_corpus(db):analysis_workspace.invalidate(db)
        report(5)
        sentence_search_index.initialize(db)
        homepage.home_candidates.initialize(db)
        if record_sources.native(db) and (not read_views.association_batch_ready(db) or not db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='read_view_dictionary_dictionary_expressions_INSERT'").fetchone()):read_views.initialize(db)
        save_validation.initialize(db,validation_prior)
    with connect(audit=False) as db:
        report(6)
        source_schema.migrate(db,source_mode)
        independent_annotations.migrate(db)
        word_values.migrate(db)
        from corporium import association_rows
        association_rows.migrate(db)
        dictionary_expressions.validate(db)
        from corporium import derived_state
        prior=save_validation.snapshot(db)
        derived_state.initialize(db)
        save_validation.initialize(db,prior)
        derived_state.compact(db)
    backup_policy.prune(DB.parent/'backups')


def import_text(title, source, original):
    with connect() as db:return import_into(db,title,source,original)


def import_into(db,title,source,original):
    long_tasks.checkpoint(None,'正在解析文本…')
    entries, errors = parse(original)
    if not entries:
        raise ValueError('未找到可导入的 #gloss / #pass 调用：'+json.dumps(errors, ensure_ascii=False))
    digest = hashlib.sha256(original.encode()).hexdigest()
    lid=journal.scope.get()
    languages.require(db,lid)
    scoped_digest=hashlib.sha256((lid+'\0'+original).encode()).hexdigest()
    existing = db.execute('SELECT id FROM texts WHERE language_id=? AND digest IN (?,?)', (lid,digest,scoped_digest)).fetchone()
    if existing:
        return {'id': existing['id'], 'duplicate': True}
    tid = str(uuid.uuid4())
    db.execute('INSERT INTO texts(id,title,source,original,digest,errors,language_id) VALUES(?,?,?,?,?,?,?)', (tid, title, source, original, scoped_digest, json.dumps(errors, ensure_ascii=False),lid))
    for i, entry in long_tasks.steps(enumerate(entries)):
        eid=str(uuid.uuid4())
        sentence_rows.write(db,'corpus',eid,entry,columns=dict(text_id=tid,position=i+1),insert=True)
        lexicon.sync_entry(db,eid,analyzed_body=entry,stored_body=entry)
    return {'id': tid, 'count': len(entries), 'errors': errors}


READ_PAGES=read_views.Cache(8*1024**2)


def sentence_clips(db,ids):
    result=timeline.sentence_clips(db,ids);proxies={}
    for clips in result.values():
        for clip in clips:
            if clip['asset'] not in proxies:
                asset=timeline.media_view(db,clip['asset'])
                proxies[clip['asset']]=(media_engine.cache_root(DB)/(media_engine.cache_key(asset)+'.mp4')).is_file()
            clip['proxy']=proxies[clip['asset']]
    return result


class Handler(BaseHTTPRequestHandler):
    def ui_language(self):
        return ui_localization.language(getattr(self,'headers',{}))

    def send(self, value, code=200, mime='application/json; charset=utf-8', *, cache_key=None):
        if mime.startswith('application/json'):
            value=ui_localization.present(value,urlparse(getattr(self,'path','')).path,self.ui_language())
        elif mime.startswith('text/html'):
            source=value.decode('utf-8') if isinstance(value,bytes) else value
            if isinstance(source,str) and '<body' in source and 'data-ui-ready=' not in source:value=ui_localization.bootstrap_html(source)
        data = json.dumps(value, ensure_ascii=False).encode() if mime.startswith('application/json') else value.encode() if isinstance(value, str) else value
        if cache_key:
            READ_PAGES.put(cache_key,data,len(data)+1024)
        self.send_bytes(data,code,mime)

    def send_bytes(self,data,code,mime):
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def send_read_page(self,db,read):
        stamp=read_views.token(db,'dictionary')
        check=save_validation.state(db) if stamp and record_sources.native(db) else None
        key=(str(DB),stamp,check['epoch'],self.path,self.ui_language()) if check else None
        cached=READ_PAGES.get(key)
        if cached is not None:
            return self.send_bytes(cached,200,'application/json; charset=utf-8')
        return self.send(read(),cache_key=key)

    def do_GET(self):
        try:
            self.get()
        except (ValueError, KeyError, TypeError, OSError) as exc:
            self.send({'error': str(exc)}, 400)
        except Exception as exc:
            self.send({'error': str(exc)}, 500)

    def serve_static(self,path):
        if path=='/favicon.ico':return self.send((ROOT/'web/favicon.ico').read_bytes(),mime='image/x-icon')
        if path in web_assets.FILES:
            if path.endswith('.png'):
                return self.send((ROOT/'web'/web_assets.FILES[path]).read_bytes(),mime='image/png')
            mime = 'text/html' if path in ('/','/licenses') else 'text/css' if path.endswith('.css') else 'text/javascript'
            return self.send((ROOT/'web'/web_assets.FILES[path]).read_bytes(),mime=mime+'; charset=utf-8')

    def get(self):
        url = urlparse(self.path)
        if url.path in web_assets.FILES or url.path=='/favicon.ico':return self.serve_static(url.path)
        q = {k:v[0] for k,v in parse_qs(url.query).items()}
        if url.path=='/api/recorder-context':
            with connect(audit=False) as db:result=recorder.target_context(db,q.get('kind'),q.get('id',''),q.get('language','ordos'))
            return self.send(result)
        if url.path=='/api/recorder-devices':return self.send({'devices':recorder.audio_capture.devices()})
        if url.path=='/api/recorder-pending':return self.send({'items':recorder.SERVICE.pending(DB,q.get('language','ordos'))})
        if url.path=='/api/recorder-status':return self.send(recorder.SERVICE.status(DB,q.get('token')))
        if url.path=='/api/recorder-file':
            source,name=recorder.SERVICE.playback(DB,q.get('token'))
            if isinstance(source,bytes):return media_engine.stream_bytes(self,source,name)
            return media_engine.stream_file(self,source)
        if url.path in ui_localization.ASSET_PATHS:
            if url.path=='/i18n-catalog.js':
                return self.send('globalThis.CorporiumMessages='+json.dumps(ui_localization.catalog(),ensure_ascii=True)+';',mime='text/javascript; charset=utf-8')
            return self.send((ROOT/'web'/url.path[1:]).read_bytes(),mime=('text/css' if url.path.endswith('.css') else 'text/javascript')+'; charset=utf-8')
        if url.path=='/licenses/catalog':return self.send(legal_notices.catalog())
        if url.path=='/licenses/document':return self.send(legal_notices.document(q.get('id','')))
        if url.path=='/licenses/developer-font':
            return self.send((ROOT/'font'/'Junicode'/'Junicode.ttf').read_bytes(),mime='font/ttf')
        if url.path in {'/licenses','/license-notices.js','/license-notices.css','/style.css','/workbench.css','/studio-shell.css','/studio-shell.js','/corporium-brand-mask.png','/dictionary-evidence.js','/dictionary-evidence.css','/font-stack.js','/font-stack.css','/font-preferences.js','/ui-font-metrics.js','/ui-standards.css'}:
            if url.path.endswith('.png'):
                return self.serve_static(url.path)
            name='licenses.html' if url.path=='/licenses' else url.path[1:]
            mime='text/html' if url.path=='/licenses' else 'text/css' if url.path.endswith('.css') else 'text/javascript'
            return self.send((ROOT/'web'/name).read_bytes(),mime=mime+'; charset=utf-8')
        if url.path=='/api/task-status':return self.send(long_tasks.view(DB,q.get('id'),wait=q.get('wait')=='1'))
        if url.path=='/api/task-download':
            kind=q.get('kind')
            if kind not in ('project-backup','language-json','analysis-json','export'):raise ValueError('导出文件类型无效')
            path=language_exchange.staged(DB,q.get('token'),kind)
            name='project.corporium-backup' if kind=='project-backup' else 'analysis.json' if kind=='analysis-json' else 'language.json' if kind=='language-json' else 'language.corporium'
            requested=q.get('name','')
            if kind=='analysis-json' and requested.endswith('.json') and len(requested)<=128 and all(c in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._' for c in requested):name=requested
            self.send_response(200);self.send_header('Content-Type','application/json' if kind in ('language-json','analysis-json') else 'application/zip');self.send_header('Content-Disposition','attachment; filename="'+name+'"');self.send_header('Content-Length',str(path.stat().st_size));self.send_header('Cache-Control','no-store');self.end_headers()
            with path.open('rb') as f:shutil.copyfileobj(f,self.wfile,1024*1024)
            return
        if url.path=='/api/language-example':
            return self.send((ROOT/'packaging/examples/Telira.corporium').read_bytes(),mime='application/zip')
        if url.path=='/api/language-package-download':
            path=language_exchange.staged(DB,q.get('token'),'export')
            self.send_response(200);self.send_header('Content-Type','application/zip');self.send_header('Content-Disposition','attachment; filename="language.corporium"');self.send_header('Content-Length',str(path.stat().st_size));self.send_header('Cache-Control','no-store');self.end_headers()
            with path.open('rb') as f:shutil.copyfileobj(f,self.wfile,1024*1024)
            return
        if url.path=='/api/timeline-file':
            with connect(audit=False) as db:
                asset=timeline.media_view(db,q.get('asset'))
                path=media_engine.playable(DB,asset,q.get('proxy')=='true')
            return media_engine.stream_file(self,path)
        if url.path=='/api/object-media':
            with connect(audit=False) as db:
                db.execute('BEGIN')
                if q.get('kind')=='independent' and 'ids' in q:
                    return self.send({'items':object_media.independent_listings(db,q['ids'].split(','))})
                return self.send(object_media.listing(db,q['kind'],q['id']))
        if url.path=='/api/object-media-assets':
            with connect(audit=False) as db:
                lid=q.get('language','ordos')
                return self.send([timeline.media_view(db,r[0]) for r in db.execute('SELECT id FROM timeline_media WHERE language_id=? ORDER BY rowid DESC',(lid,))])
        if url.path=='/api/timeline-job':return self.send(media_engine.job_view(DB,q.get('id')))
        if url.path=='/api/timeline-wave-settings':
            from corporium import waveform_cache
            return self.send(waveform_cache.settings(DB))
        if url.path=='/api/font-features':
            return self.send(font_catalog.feature_options(q.get('font'),q.get('variant')))
        if url.path=='/api/fonts':
            return self.send(font_catalog.scan(q.get('refresh')=='true'))
        if url.path=='/api/font-file':
            data,mime=font_catalog.font_file(q.get('id',''),q.get('v'))
            return self.send(data,mime=mime)
        if url.path in {'/font/'+r[1] for r in font_catalog.BUILTIN_FILES}:
            return self.send(font_catalog.read_file(font_catalog.builtin_path(url.path[6:]),q.get('v')),mime='font/otf' if url.path.endswith('.otf') else 'font/ttf')
        grammar_registry=url.path=='/api/grammar-audit' and q.get('view')=='registry'
        observe=(url.path=='/api/grammar-audit' and not grammar_registry or
                 url.path in ('/api/lexemes','/api/morphemes') and (q.get('q') or q.get('search')))
        with connect(observe_snapshot=observe) as db:
            # Sentence bodies and stable units must come from the same snapshot.
            db.execute('BEGIN')
            lid=q.get('language','all')
            if url.path=='/api/home':
                return self.send(homepage.overview(db))
            # The catalogue must load even when a previous project's language is stale.
            if url.path == '/api/languages':
                return self.send([dict(r) for r in db.execute('SELECT l.*, (SELECT COUNT(*) FROM texts t WHERE t.language_id=l.id) text_count, (SELECT COUNT(*) FROM entries e JOIN texts t ON t.id=e.text_id WHERE t.language_id=l.id) entry_count FROM languages l ORDER BY l.rowid')])
            if lid!='all': languages.require(db,lid)
            if url.path=='/api/collaborators':return self.send({**timeline.hierarchy.catalog(db),'writing_types':[dict(r) for r in db.execute('SELECT w.*,l.name language_name FROM writing_types w JOIN languages l ON l.id=w.language_id ORDER BY l.name,w.position,w.name')]})
            if url.path=='/api/collaborator-links':return self.send(collaborators.batch(db,q.get('kind','corpus'),[v for v in q.get('ids','').split(',') if v]))
            if url.path=='/api/sentence-support':
                from corporium import sentence_support
                return self.send(sentence_support.read(db,[v for v in q.get('ids','').split(',') if v],sentence_clips))
            if url.path=='/api/fieldwork-notes':
                languages.require(db,lid)
                return self.send(fieldwork_notes.detail(db,lid,q['id']) if q.get('id') else fieldwork_notes.listing(db,lid))
            if url.path=='/api/fieldwork-search':return self.send(fieldwork_notes.search(db,lid,q))
            if url.path=='/api/timeline-catalog':return self.send(timeline.hierarchy.catalog(db))
            if url.path=='/api/timeline-list':return self.send(timeline.listing(db,lid))
            if url.path=='/api/timeline-text-order':
                timeline.session(db,lid,q.get('id'))
                return self.send(timeline.text_order.state(db,lid,q.get('text_id'),q.get('id')))
            if url.path=='/api/text-audio':return self.send({'has_audio':timeline.text_has_audio(db,lid,q.get('id',''))})
            if url.path=='/api/timeline-clips':
                return self.send(sentence_clips(db,[v for v in q.get('ids','').split(',') if v]))
            if url.path=='/api/timeline-detail':
                result=timeline.detail(db,lid,q)
                if result['media']:
                    try:media_engine.resolve(DB,result['media'])
                    except (ValueError,OSError) as error:result['media']['unavailable']=str(error)
                return self.send(result)
            if url.path=='/api/timeline-pending':return self.send(timeline.pending(db,lid,q))
            if url.path=='/api/timeline-wave':
                s=timeline.session(db,lid,q['id']);asset=timeline.media_view(db,s['media_id'])
                if not asset:return self.send({'ready':False,'channels':[]})
                return self.send(media_engine.wave_data(DB,asset,timeline.number(q.get('start',0)),timeline.number(q.get('end',60000)),q.get('pixels',1200),q.get('compact')=='1'))
            if url.path=='/api/analysis-fields':return self.send(analysis_workspace.analysis_fields.catalog(db,lid))
            if url.path=='/api/dialogue':return self.send(people_queries.dialogue(db,lid,q))
            if url.path=='/api/analysis-records':return self.send(analysis_workspace.listing(db,lid))
            if url.path=='/api/analysis-result':return self.send(analysis_workspace.result_page(db,lid,q))
            if url.path=='/api/analysis-group':return self.send(analysis_workspace.evidence_page(db,lid,q))
            if url.path=='/api/analysis-export':return self.send(analysis_workspace.export_result(db,lid,q))
            if url.path=='/api/grammar-tags':return self.send(grammar.definition_page(db,lid,q) if 'tag_page' in q else grammar.listing(db,lid))
            if url.path=='/api/grammar-reference':return self.send(grammar.reference())
            if url.path=='/api/grammaticality-types':return self.send(grammaticality.catalog(db,q.get('lexical_language',lid)))
            if url.path=='/api/backup-policy':return self.send(backup_policy.status(DB.parent/'backups'))
            if url.path=='/api/classes':return self.send(categories.listing(db,lid))
            if url.path=='/api/quick-edit-settings':return self.send(quick_edit.get(db,lid))
            if url.path=='/api/homophones':
                if q.get('interactive')=='1' and (q.get('page_size')=='all' or db.execute('SELECT 1 FROM hp_dirty LIMIT 1 OFFSET 8').fetchone()):
                    return self.send({'needs_task':True})
                return self.send(homophones.table(db,lid,q))
            if url.path=='/api/synonyms':return self.send(synonyms.list_links(db,lid,q.get('kind'),q.get('id')))
            if url.path=='/api/synonym-search':return self.send(synonyms.search(db,lid,q))
            if url.path=='/api/homophone-phonology':return self.send(phonology.get(db,lid))
            if url.path=='/api/homophone-words':return self.send(homophones.source_words(db,lid,q.get('identity',''),q.get('page',1)))
            if url.path=='/api/morphemes':return self.send(morpheme_registry.listing(db,lid,q.get('q',''),q.get('page',1),q.get('status',''),q.get('search'),q.get('page_size',30),q.get('sort_order',''),focus=q.get('focus','')))
            if url.path=='/api/morpheme':return self.send(morpheme_registry.detail(db,q['id'],lid))
            if url.path=='/api/dictionary-expressions':return self.send(dictionary_expressions.listing(db,lid,q))
            if url.path=='/api/dictionary-expression':return self.send(dictionary_expressions.details(db,[dictionary_expressions.require(db,lid,q['id'])])[0])
            if url.path=='/api/expression-statistics':return self.send(dictionary_expressions.stats(db,lid))
            if url.path=='/api/dictionary-counts':
                return self.send({table:db.execute('SELECT count(*) FROM '+table+(' WHERE language_id=?' if lid!='all' else ''),(lid,) if lid!='all' else ()).fetchone()[0] for table in ('lexemes','morphemes')})
            if url.path=='/api/morpheme-components':return self.send(morpheme_registry.components(db,q['id'],lid))
            if url.path=='/api/morphology-options':return self.send(lexicon.morphology.options(db,lid,q.get('entry_id',''),editor=q.get('editor')=='1'))
            if url.path=='/api/morphology-choices':return self.send(lexicon.morphology.choices(db,lid,q.get('q',''),q.get('page',1),q.get('exclude','')))
            if url.path=='/api/grammar-audit':
                if q.get('interactive')=='1' and grammar_registry and grammar_usage.pending(db)>8:
                    return self.send({'needs_task':True,'definitions':grammar.definition_page(db,lid,q)})
                if grammar_registry:return self.send_read_page(db,lambda:grammar.audit(db,q))
                return self.send(grammar.audit(db,q))
            if url.path=='/api/homonym-preview':return self.send(lexicon.homonyms.plan(db,q.get('lexical_language',lid),q.get('form',''),q.get('exclude','')))
            if url.path=='/api/lexemes':
                return self.send(lexicon.list_lexemes(db,q.get('lexical_language',lid),q.get('q',''),q.get('page',1),q.get('page_size',30),category=q.get('semantic_class',''),order=q.get('sort_order',''),search=q.get('search'),summary=q.get('summary')=='1',targets=q.get('targets')=='all',counts=q.get('counts')!='0',focus=q.get('focus','')))
            if url.path=='/api/vocabulary-options':
                from corporium import vocabulary_selection
                return self.send(vocabulary_selection.catalog(db,lid,q.get('target','morpheme')))
            if url.path=='/api/morpheme-search-options':
                from corporium import morpheme_search
                return self.send_read_page(db,lambda:morpheme_search.catalog(db,lid))
            if url.path=='/api/dictionary-search-options':
                return self.send_read_page(db,lambda:lexicon.dictionary_search.catalog(db,q.get('lexical_language',lid)))
            if url.path=='/api/dictionary-organization':return self.send(dictionary_organization.listing(db,q.get('lexical_language',lid)))
            if url.path=='/api/dictionary-layout':
                from corporium import dictionary_layout
                return self.send(dictionary_layout.tree(db,lid,json.loads(q.get('path','[]')),q.get('page',1)))
            if url.path=='/api/survey':return self.send(grammar_survey.listing(db,lid))
            if url.path=='/api/survey-detail':return self.send(grammar_survey.detail(db,lid,q.get('id'),q.get('page',1)))
            if url.path=='/api/example-groups-library':return self.send(example_groups.library(db,lid,q))
            if url.path=='/api/example-group':return self.send(example_groups.detail(db,lid,q.get('id')))
            if url.path=='/api/example-group-context':
                row=example_groups.require(db,lid,q.get('id'))
                return self.send(dict(id=row['id'],language_id=lid,revision=row['revision'],context=json.loads(row['body']).get('context',''),notes=row['notes']))
            if url.path=='/api/survey-search':return self.send(survey_search.search(db,lid,q))
            if url.path=='/api/survey-locate':return self.send(survey_search.locate(db,lid,q))
            if url.path=='/api/survey-templates':return self.send(survey_templates.listing(DB.parent/'templates'/'grammar'))
            if url.path=='/api/independent-example':
                d=annotations.get(db,'independent',q.get('id'))
                if lid not in ('all',d['language_id']):raise ValueError('例句不属于当前语言')
                if any(t.get('segmentation_ref') for t in d['body']['targets']):analyze(d['body'])
                code_switching.attach(db,d['body'],'independent',d['id'],d)
                return self.send(d)
            if url.path=='/api/sentence-search-fields':return self.send(annotations.search_catalog(db,lid))
            if url.path=='/api/sentence-index-status':return self.send({'pending':sentence_search_index.pending(db,q.get('field',''))})
            if url.path=='/api/example-library':return self.send_read_page(db,lambda:annotations.search(db,q))
            if url.path=='/api/punctuation-settings':return self.send(punctuation.settings(db,lid))
            if url.path=='/api/dictionary-layer-fields':
                from corporium import dictionary_layers
                return self.send({'fields':dictionary_layers.catalog(db,q.get('lexical_language',lid))})
            if url.path=='/api/dictionary-layer-values':
                owners=json.loads(q.get('owners','[]'))
                if not isinstance(owners,list) or len(owners)>200:raise ValueError('例句数量超出范围')
                result=[]
                for owner in owners:
                    if not isinstance(owner,dict) or owner.get('kind') not in ('corpus','independent') or not isinstance(owner.get('id'),str):raise ValueError('例句来源无效')
                    d=annotations.get(db,owner['kind'],owner['id'])
                    result.append(dict(kind=d['kind'],id=d['id'],values=d.get('dictionary_layers',{}),words=d['words'],layers=d['layers']))
                return self.send({'items':result})
            if url.path=='/api/layers':return self.send(annotations.layers(db,q.get('lexical_language',lid)))
            if url.path=='/api/annotations':
                d=annotations.get(db,q['kind'],q['id']);code_switching.attach(db,d['body'],q['kind'],q['id'],d)
                return self.send(d)
            if url.path=='/api/code-catalog':return self.send(code_switching.catalog(db))
            if url.path=='/api/code-detail':return self.send(code_switching.detail(db,q['kind'],q['id']))
            if url.path=='/api/segmentation':return self.send(segmentation.get(db,q['kind'],q['id']))
            if url.path=='/api/export-layer-status':
                count=db.execute("SELECT COUNT(*) FROM annotation_cells c JOIN entries e ON e.id=c.record_id WHERE c.owner_kind='corpus' AND e.text_id=?",(q['id'],)).fetchone()[0]
                count+=db.execute("SELECT COUNT(*) FROM corpus_units u JOIN entries e ON e.id=u.entry_id JOIN texts t ON t.id=e.text_id JOIN annotation_layers l ON l.language_id=t.language_id WHERE e.text_id=? AND u.kind='word' AND u.active=1 AND l.source='dictionary'",(q['id'],)).fetchone()[0]
                return self.send({'count':count})
            if url.path=='/api/writing-types':
                return self.send(dictionary_data.types(db,q.get('lexical_language',lid),catalog_only=q.get('catalog_only')=='1'))
            if url.path=='/api/dictionary-examples':
                if q.get('paged')=='1':return self.send(dictionary_data.example_page(db,q['id'],q.get('page',1),q.get('form_id','all'),q.get('focus')))
                return self.send(dictionary_data.examples(db,q['id']))
            if url.path=='/api/lexeme-auto-sentences':
                q.update({k:v[0] for k,v in parse_qs(url.query,keep_blank_values=True).items() if k=='ignore_symbols'})
                return self.send(auto_sentence_review.page(db,q,lid))
            if url.path=='/api/dictionary-link-candidates':return self.send(dictionary_link_candidates.lookup(db,q,q.get('lexical_language',lid)))
            if url.path=='/api/lexeme-auto-preview':
                q.update({k:v[0] for k,v in parse_qs(url.query,keep_blank_values=True).items() if k=='ignore_symbols'})
                return self.send(lexicon.auto_link_plan(db,lid,q.get('text_id',''),q.get('ignore_symbols','-=.'),q.get('ignore_position','edges'),
                    review=q.get('reuse_preview')=='1',prepare_index=True,_cache_stage=True))
            if url.path=='/api/lexeme-auto-page':
                from corporium import auto_preview_store
                return self.send(auto_preview_store.page(db,lid,q))
            if url.path=='/api/lexeme':
                return self.send(lexicon.get_lexeme(db,q['id'],relational=True))
            if url.path=='/api/dictionary-reference-state':
                from corporium import dictionary_targets
                return self.send(dictionary_targets.reference_state(db,q['id'],lid))
            if url.path=='/api/lexeme-examples':
                return self.send(lexicon.examples(db,q['id'],q.get('page',1),q.get('kind','all'),q.get('form_id','all'),q.get('sentences')=='1'))
            if url.path=='/api/lexeme-evidence-rows':
                return self.send(lexicon.evidence_rows(db,lid,q['id'],q.get('view_revision'),
                    json.loads(q.get('corpus','[]')),json.loads(q.get('independent','[]')),
                    q.get('sentences')=='1',q.get('kind','all'),q.get('form_id','all')))
            if url.path=='/api/unit-dictionary':
                return self.send(lexicon.unit_info(db,q['id']))
            if url.path == '/api/undo-state':
                # History and its view token must describe the same SQLite snapshot.
                if not db.in_transaction:db.execute('BEGIN')
                state=journal.state(db,q.get('language','ordos'))
                state['workspace_revision']=journal.workspace_revision(db)
                return self.send(state)
            if url.path == '/api/text-copy-preview':
                from corporium import text_copy
                return self.send(text_copy.preview(db,q.get('id'),lid))
            if url.path == '/api/texts':
                # Count through entries_text without joining every sentence to
                # the navigation metadata or reading its row from the table.
                sql = """SELECT t.id,t.title,t.source,t.errors,t.language_id,l.name language_name,i.folder_id,
                    COALESCE(i.metadata,'{}') metadata,COALESCE(i.revision,0) info_revision,
                    (SELECT count(*) FROM entries e WHERE e.text_id=t.id) count
                    FROM texts t JOIN languages l ON l.id=t.language_id LEFT JOIN text_info i ON i.text_id=t.id"""
                args = ()
                if lid != 'all':
                    sql += ' WHERE t.language_id=?'
                    args = (lid,)
                sql += " ORDER BY COALESCE(json_extract(i.metadata,'$._sidebar_order'),t.rowid),t.rowid"
                return self.send([dict(r) for r in db.execute(sql,args)])
            if url.path == '/api/folders':
                return self.send([dict(r) for r in db.execute("SELECT * FROM folders WHERE (?='all' OR language_id=?) ORDER BY position,id",(lid,lid))])
            if url.path=='/api/entry-page':
                size=int(q.get('page_size',20))
                if size not in (10,20,50,100):raise ValueError('每页条数无效')
                if not db.in_transaction:db.execute('BEGIN')
                row=db.execute("SELECT e.text_id,e.position FROM entries e JOIN texts t ON t.id=e.text_id WHERE e.id=? AND (?='all' OR t.language_id=?)",(q.get('id'),lid,lid)).fetchone()
                if not row:raise ValueError('句子不存在或不属于当前语言')
                rank=db.execute('SELECT count(*) FROM entries WHERE text_id=? AND position<=?',(row['text_id'],row['position'])).fetchone()[0]
                return self.send(dict(text_id=row['text_id'],page=max(1,(rank-1)//size+1)))
            if url.path == '/api/entries':
                return self.send_read_page(db,lambda:corpus_search.search(db,q,lid))
            if url.path == '/api/history':
                rows = db.execute('SELECT * FROM history WHERE entry_id=? ORDER BY id DESC', (q['id'],)).fetchall()
                result=[]
                for step in db.execute('SELECT * FROM undo_steps WHERE applied=1 ORDER BY id DESC'):
                    if step['label']!=journal.LABELS['/api/save']: continue
                    for c in journal.decode_changes(step['changes']):
                        before,after=c['before'],c['after']
                        if c['table']=='entries' and before and after and before['id']==q['id'] and before['body']!=after['body']:
                            result.append({'created':step['created'],'body':record_sources.body(before),'revision':before['revision']})
                result.extend({**dict(r),'body':json.loads(r['body'])} for r in rows)
                owner=db.execute('SELECT t.language_id FROM entries e JOIN texts t ON t.id=e.text_id WHERE e.id=?',(q['id'],)).fetchone()
                limit=journal.state(db,owner[0] if owner else 'ordos')['step_limit']
                return self.send(result[:limit])
            if url.path == '/api/positions':
                if record_sources.native(db):
                    rows=db.execute("SELECT e.id,e.position,substr(s.translation,1,100) translation FROM entries e "
                                    "JOIN sentence_text_rows s ON s.kind='corpus' AND s.owner_id=e.id WHERE e.text_id=? ORDER BY e.position",(q['id'],))
                    return self.send([dict(r) for r in rows])
                return self.send([{'id':r['id'],'position':r['position'],'translation':json.loads(r['body'])['translation'][:100]} for r in db.execute('SELECT id,position,body FROM entries WHERE text_id=? ORDER BY position',(q['id'],))])
            if url.path == '/api/backup':
                tables={table:record_sources.backup_rows(db,table) for table in metadata.TABLES}
                tables['undo_steps']=[journal.portable_step(row) for row in tables['undo_steps']]
                return self.send({'format':'ordos-corpus-v1','created':datetime.now(timezone.utc).isoformat(),
                                  'object_media_files':object_media.backup_files(db,DB),**tables})
            if url.path == '/api/word-transfer-snapshot':
                return self.send(word_transfer.snapshot(db,q['kind'],q['id']))
            if url.path == '/api/export-language':
                return self.send(language_exchange.export_bundle(db,lid))
            if url.path == '/api/export':
                text = db.execute('SELECT * FROM texts WHERE id=?',(q['id'],)).fetchone()
                if q.get('original') == 'true':
                    return self.send(text['original'],mime='text/plain; charset=utf-8')
                from corporium import gloss_inheritance
                entries = [gloss_inheritance.load(db,'corpus',r['id'],r['body']) for r in gloss_inheritance.iter_rows(db,db.execute('SELECT id FROM entries WHERE text_id=? ORDER BY position',(q['id'],)),'corpus',relational=True)]
                return self.send('\n\n'.join(export_entry(e) for e in entries),mime='text/plain; charset=utf-8')
        self.send({'error':'未找到'},404)

    def do_POST(self):
        token = journal.action.set(journal.LABELS.get(self.path))
        scope_token = journal.scope.set('ordos')
        try:
            self.post()
        finally:
            journal.action.reset(token)
            journal.scope.reset(scope_token)

    def post(self):
        if not self.path.startswith(('/api/task-','/api/recorder-')) and long_tasks.active(DB):return self.send({'error':'当前项目正在处理后台任务，请等待完成或取消任务后再修改。'},409)
        if self.path.startswith('/api/object-media-upload?'):
            if self.headers.get('Origin') not in (None,'http://'+self.headers.get('Host','')) or self.headers.get('Content-Type')!='application/octet-stream':return self.send({'error':'拒绝跨站上传'},403)
            path=None
            try:
                q={k:v[0] for k,v in parse_qs(urlparse(self.path).query).items()}
                size=int(self.headers.get('Content-Length',0))
                if not 0<size<=256*1024**2:raise ValueError('单个媒体文件须在 256 MB 以内')
                with tempfile.NamedTemporaryFile(suffix=Path(q.get('name','')).suffix,dir=language_exchange.STAGING.name,delete=False) as f:
                    path=Path(f.name);left=size
                    while left:
                        chunk=self.rfile.read(min(left,1024*1024))
                        if not chunk:raise ValueError('媒体上传未完成')
                        f.write(chunk);left-=len(chunk)
                return self.send({'token':language_exchange.stage(DB,path,'object-media-upload')})
            except Exception as e:
                if path:path.unlink(missing_ok=True)
                return self.send({'error':str(e)},400)
        if self.path=='/api/language-package-upload':
            if self.headers.get('Origin') not in (None,'http://'+self.headers.get('Host','')) or self.headers.get('Content-Type')!='application/octet-stream':return self.send({'error':'拒绝跨站上传'},403)
            path=None
            try:
                size=int(self.headers.get('Content-Length',0))
                if not 0<size<=language_exchange.MAX_PACKAGE:raise ValueError('数据包须在 20 GB 以内')
                with tempfile.NamedTemporaryFile(suffix='.corporium',dir=language_exchange.STAGING.name,delete=False) as f:
                    path=Path(f.name);left=size
                    while left:
                        chunk=self.rfile.read(min(left,1024*1024))
                        if not chunk:raise ValueError('数据包上传未完成')
                        f.write(chunk);left-=len(chunk)
                if self.headers.get('X-Corporium-Preview')=='deferred':
                    result={'token':language_exchange.stage(DB,path,'import')};path=None
                    return self.send(result)
                bundle=language_exchange.read(path)
                try:result=language_exchange.info(bundle)
                finally:bundle.close()
                result['token']=language_exchange.stage(DB,path,'import');path=None
                return self.send(result)
            except Exception as e:return self.send({'error':str(e)},400)
            finally:
                if path:path.unlink(missing_ok=True)
        # Local writes only; prevent browser cross-origin form requests.
        if self.headers.get('Origin') not in (None, 'http://'+self.headers.get('Host','')) or not self.headers.get('Content-Type','').startswith('application/json'):
            return self.send({'error':'拒绝跨站写入'},403)
        try:
            size = int(self.headers.get('Content-Length',0))
            if size > 20_000_000:
                raise ValueError('文件超过 20 MB')
            body = json.loads(self.rfile.read(size))
            if self.path.startswith('/api/recorder-'):
                lid=body.get('_language','ordos');journal.scope.set(lid)
                if self.path=='/api/recorder-start':
                    if long_tasks.active(DB):raise ValueError('请等待当前后台任务完成，再开始录音')
                    with connect(audit=False) as db:context=recorder.describe(db,lid,body)
                    return self.send(recorder.SERVICE.start(DB,context,body))
                if self.path=='/api/recorder-stop':return self.send(recorder.SERVICE.stop(DB,body.get('token')))
                if self.path=='/api/recorder-release':return self.send(recorder.SERVICE.release(DB,body.get('token')))
                with recorder.SERVICE.lock:
                    take=recorder.SERVICE._find(DB,body.get('token'))
                    if take['context']['language_id']!=lid:raise ValueError('请选择材料所属语言')
                    if self.path=='/api/recorder-keep':
                        if long_tasks.active(DB):raise ValueError('请等待当前后台任务完成，再关联录音')
                        with connect() as db:result=recorder.SERVICE.attach(db,DB,lid,body)
                        take.update(state='linked',session_id=result.get('session_id',result.get('id','')))
                        recorder.SERVICE._persist(take)
                        return self.send(result)
                    if self.path=='/api/recorder-discard':
                        if take['state']!='ready' or body.get('confirmed') is not True:raise ValueError('请先停止录音并确认放弃关联')
                        take['state']='discarded';recorder.SERVICE._persist(take)
                        return self.send({'ok':True})
                raise ValueError('未知录音操作')
            if self.path=='/api/task-start':
                request=body.get('request',{})
                if not isinstance(request,dict):raise ValueError('任务参数无效')
                return self.send({'id':long_tasks.submit(DB,body.get('kind'),{**request,'language':request.get('language',body.get('_language','ordos'))})})
            if self.path=='/api/analysis-maintenance':
                if long_tasks.active(DB):return self.send({'pending':True,'removed':0,'runs':0})
                with connect(audit=False) as db:
                    db.execute('PRAGMA busy_timeout=0')
                    try:
                        db.execute('BEGIN IMMEDIATE')
                        result=analysis_workspace.maintain(db)
                    except sqlite3.OperationalError as error:
                        if getattr(error,'sqlite_errorcode',None) not in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):raise
                        result={'pending':True,'removed':0,'runs':0}
                return self.send(result)
            if self.path=='/api/task-cancel':return self.send(long_tasks.cancel(DB,body.get('id')))
            if self.path=='/api/task-forget':
                long_tasks.view(DB,body.get('id'))
                with long_tasks.LOCK:
                    if long_tasks.JOBS[body['id']]['state'] not in long_tasks.ACTIVE:del long_tasks.JOBS[body['id']]
                return self.send({'ok':True})
            if self.path.startswith('/api/fieldwork-note-'):
                action=self.path.removeprefix('/api/fieldwork-note-')
                with connect() as db:
                    lid=languages.request_scope(db,'fieldwork-note-'+action,body);journal.scope.set(lid)
                    result=fieldwork_notes.mutate(db,lid,action,body)
                return self.send(result)
            if self.path=='/api/object-media-save':
                lid=body.get('_language','ordos');journal.scope.set(lid);asset=None
                try:
                    with connect(audit=False) as db:
                        row=object_media.owner(db,body.get('kind'),body.get('record_id'))
                        if row['language_id']!=lid:raise ValueError('请选择材料所属语言')
                    if body.get('token'):
                        source=language_exchange.staged(DB,body['token'],'object-media-upload')
                        asset=object_media.ingest(DB,source,body.get('filename',source.name))
                    with connect() as db:result=object_media.mutate(db,lid,body,asset)
                    return self.send(result)
                except Exception:
                    if asset:(DB.parent/asset['path']).unlink(missing_ok=True)
                    raise
            if self.path=='/api/language-package-import':
                created=[]
                try:
                    path=language_exchange.staged(DB,body.get('token'),'import')
                    with connect() as db:result=language_exchange.import_new(db,DB,path,body.get('name',''),created)
                    return self.send(result)
                except Exception:
                    for p in created:p.unlink(missing_ok=True)
                    raise
            if self.path=='/api/language-package-export':
                with connect(audit=False) as db:result=language_exchange.prepare(db,DB,body.get('_language','ordos'),body.get('include_media') is True)
                return self.send(result)
            if self.path.startswith('/api/timeline-'):
                lid=body.get('_language','ordos');action=self.path.removeprefix('/api/timeline-')
                if action=='wave-settings':
                    from corporium import waveform_cache
                    return self.send(waveform_cache.settings(DB,body))
                with connect(audit=False) as db:languages.require(db,lid)
                journal.scope.set(lid)
                if action=='import':return self.send(media_engine.import_media(DB,body))
                if action=='cancel':return self.send(media_engine.cancel(DB,body.get('job')))
                if action=='prepare':
                    with connect(audit=False) as db:
                        s=timeline.session(db,lid,body['id']);asset=timeline.media_view(db,s['media_id'])
                        if not asset:raise ValueError('请先导入媒体')
                    return self.send(media_engine.prepare(DB,asset,body.get('kind','wave')))
                asset=media_engine.imported(DB,body.get('job')) if action in ('replace-preview','replace') or (action=='create' and body.get('job')) else None
                with connect() as db:result=timeline.mutate(db,lid,action,body,asset)
                return self.send(result)
            if self.path.startswith('/api/analysis-'):
                lid=body.get('_language','ordos')
                with connect(audit=False) as db:
                    if lid!='all':languages.require(db,lid)
                    action=self.path.removeprefix('/api/analysis-')
                    result=analysis_workspace.run(db,lid,body) if action=='run' else analysis_workspace.mutate(db,lid,action,body)
                return self.send(result)
            if self.path=='/api/backup-policy':return self.send(backup_policy.save_policy(DB.parent/'backups',body.get('limit')))
            if self.path in ('/api/language-delete-preview','/api/delete-language'):
                from corporium import language_deletion
                try:
                    with connect(audit=False) as db:
                        db.execute('BEGIN IMMEDIATE' if self.path=='/api/delete-language' else 'BEGIN')
                        result=language_deletion.remove(db,DB,body) if self.path=='/api/delete-language' else language_deletion.preview(db,body)
                except sqlite3.Error as error:raise ValueError('删除未完成，资料已保留：'+str(error)) from error
                return self.send(result)
            if self.path in ('/api/example-links-save','/api/dictionary-examples-unlink') or (
                self.path=='/api/segmentation-link' and body.get('kind')=='independent'
            ):
                from corporium import independent_links
                path=self.path.removeprefix('/api/')
                with connect() as db:
                    lid=languages.request_scope(db,path,body)
                    journal.scope.set(lid)
                    if path=='example-links-save':result=independent_links.save_selection(db,body,lid)
                    elif path=='segmentation-link':result=segmentation.link(db,body,lid)
                    else:result=lexicon.mutate(db,path,body,lid)
                return self.send(result)
            if self.path=='/api/inline-save':
                update=save_validation.view_update('inline-save',body)
                tables=annotations.INDEPENDENT_INLINE_TABLES if body.get('kind')=='independent' else None
                with connect(view_update=update,audit_tables=tables,sentence_edit=body) as db:
                    lid=languages.request_scope(db,'inline-save',body)
                    journal.scope.set(lid)
                    result=annotations.inline_save(db,body,lid)
                if update is not None:update.attach(result)
                return self.send(result)
            if self.path in ('/api/undo','/api/redo','/api/undo-limit'):
                observed={}
                with connect(restore=True,restore_changes=observed) as db:
                    lid=languages.request_scope(db,self.path.removeprefix('/api/'),body)
                    journal.scope.set(lid)
                    result=journal.apply(db,self.path,body,observed)
                return self.send(result)
            with connect(audit=False) as db:
                lid=languages.request_scope(db,self.path.removeprefix('/api/'),body)
            journal.scope.set(lid)
            if self.path=='/api/publishing-data':
                from corporium import publishing_export
                with connect(audit=False) as db:result=publishing_export.snapshot(db,body,lid)
                return self.send(result)
            if self.path=='/api/publishing-stage':
                from corporium import publishing_export
                return self.send(publishing_export.stage(DB,body))
            if self.path=='/api/text-export':
                with connect(audit=False) as db:
                    t=db.execute('SELECT * FROM texts WHERE id=? AND language_id=?',(body.get('id'),lid)).fetchone()
                    if not t:raise ValueError('请选择当前语言的文本')
                    from corporium import gloss_inheritance
                    content='\n\n'.join(export_entry(gloss_inheritance.load(db,'corpus',r['id'],r['body'])) for r in gloss_inheritance.iter_rows(db,db.execute('SELECT id FROM entries WHERE text_id=? ORDER BY position,id',(t['id'],)),'corpus',relational=True))
                raw=content.encode('utf-8')
                with tempfile.NamedTemporaryFile(suffix='.typ',dir=language_exchange.STAGING.name,delete=False) as f:
                    f.write(raw);path=Path(f.name)
                return self.send(dict(name=t['title']+'.typ',data=base64.b64encode(raw).decode(),token=language_exchange.stage(DB,path,'text-export')))
            if self.path.startswith('/api/excel-'):
                with connect() as db:result=excel_exchange.dispatch(db,DB,self.path.removeprefix('/api/excel-'),body,lid)
                return self.send(result)
            if self.path.startswith('/api/docx-'):
                with connect(audit=self.path=='/api/docx-import') as db:result=docx_exchange.dispatch(db,DB,self.path.removeprefix('/api/docx-'),body,lid)
                return self.send(result)
            if self.path.startswith('/api/dict-org-'):
                with connect() as db:result=dictionary_organization.mutate(db,lid,self.path.removeprefix('/api/dict-org-'),body)
                return self.send(result)
            if self.path in ('/api/expression-save','/api/expression-delete'):
                with connect() as db:result=dictionary_expressions.mutate(db,lid,self.path.removeprefix('/api/expression-'),body)
                return self.send(result)
            if self.path in ('/api/example-group-save','/api/example-group-delete','/api/example-group-context'):
                with connect() as db:result=example_groups.mutate(db,lid,self.path.removeprefix('/api/example-group-'),body)
                return self.send(result)
            if self.path in ('/api/dictionary-batch-preview','/api/dictionary-batch-apply'):
                with connect(audit=self.path.endswith('-apply')) as db:result=(dictionary_batch.apply if self.path.endswith('-apply') else dictionary_batch.preview)(db,lid,body)
                return self.send(result)
            if self.path in ('/api/sentence-completion-preview','/api/sentence-completion-scan','/api/sentence-completion-apply'):
                operation={'/api/sentence-completion-preview':sentence_completion.preview,
                    '/api/sentence-completion-scan':sentence_completion.scan,'/api/sentence-completion-apply':sentence_completion.apply}[self.path]
                with connect(audit=self.path.endswith('-apply')) as db:result=operation(db,body,lid)
                return self.send(result)
            if self.path in ('/api/sentence-dictionary-preview','/api/sentence-dictionary-apply','/api/sentence-gloss-preview','/api/sentence-gloss-apply'):
                action = self.path.removeprefix('/api/')
                operation = {
                    'sentence-dictionary-preview': sentence_dictionary.intake_preview,
                    'sentence-dictionary-apply': sentence_dictionary.intake_apply,
                    'sentence-gloss-preview': sentence_dictionary.completion_preview,
                    'sentence-gloss-apply': sentence_dictionary.completion_apply,
                }[action]
                with connect(audit=action.endswith('-apply')) as db:
                    result = operation(db, body, lid)
                return self.send(result)
            if self.path=='/api/survey-template-file':
                with connect() as db:result=survey_templates.mutate(db,lid,DB.parent/'templates'/'grammar',body)
                return self.send(result)
            if self.path.startswith('/api/survey-'):
                if self.path=='/api/survey-template':body={**body,'_interface_language':self.ui_language()}
                with connect() as db:result=grammar_survey.mutate(db,lid,self.path.removeprefix('/api/survey-'),body)
                return self.send(result)
            if self.path=='/api/collaborator-save':
                with connect() as db:result=collaborators.save(db,body,lid)
                return self.send(result)
            if self.path in ('/api/dictionary-replace-preview','/api/dictionary-replace-apply',
                             '/api/text-replace-preview','/api/text-replace-apply'):
                operation=self.path.removeprefix('/api/')
                module=dictionary_replace if operation.startswith('dictionary-') else text_replace
                update=save_validation.view_update(operation,body)
                with connect(view_update=update) as db:
                    result=(module.preview if operation.endswith('-preview') else module.apply)(db,body,lid)
                if update is not None:update.attach(result)
                return self.send(result)
            if self.path in ('/api/punctuation-preview','/api/punctuation-apply'):
                with connect() as db:result=(punctuation.preview if self.path.endswith('-preview') else punctuation.apply)(db,body,lid)
                return self.send(result)
            if self.path=='/api/reduplication-preview':
                from corporium import reduplication
                return self.send(reduplication.preview(body))
            if self.path in ('/api/segmentation-save','/api/segmentation-link'):
                with connect() as db:result=(segmentation.save if self.path.endswith('-save') else segmentation.link)(db,body,lid)
                return self.send(result)
            if self.path in ('/api/class-save','/api/class-delete','/api/class-order'):
                with connect() as db:result=categories.mutate(db,self.path.removeprefix('/api/'),body,lid)
                return self.send(result)
            if self.path in ('/api/grammar-save','/api/grammar-delete'):
                with connect() as db:result=grammar.mutate(db,self.path.removeprefix('/api/'),body,lid)
                return self.send(result)
            if self.path in ('/api/grammaticality-type-save','/api/grammaticality-type-delete'):
                with connect() as db:result=grammaticality.mutate_type(db,self.path.rsplit('-',1)[1],body,lid)
                return self.send(result)
            if self.path=='/api/grammaticality-save':
                with connect() as db:result=grammaticality.save(db,body,lid)
                return self.send(result)
            if self.path in ('/api/grammar-register-batch','/api/grammar-ignore','/api/grammar-unignore'):
                with connect() as db:result=grammar.batch(db,self.path.removeprefix('/api/'),body,lid)
                return self.send(result)
            if self.path=='/api/word-transfer':
                with connect() as db:result=word_transfer.apply(db,body,lid)
                return self.send(result)
            if self.path=='/api/gloss-source-save':
                from corporium import gloss_inheritance
                with connect() as db:result=gloss_inheritance.set_mode(db,body,lid)
                return self.send(result)
            if self.path in ('/api/code-save','/api/code-delete','/api/code-link','/api/code-unlink'):
                with connect() as db:result=code_switching.mutate(db,self.path.removeprefix('/api/code-'),body,lid)
                return self.send(result)
            if self.path=='/api/sentence-create':
                update=save_validation.view_update('sentence-create',body)
                hist_lid=body.get('_history_language') if isinstance(body.get('_history_language'),str) else None
                hist_out={} if hist_lid else None
                tables=(annotations.CORPUS_CREATE_TABLES if body.get('kind')=='corpus' else
                        annotations.INDEPENDENT_CREATE_TABLES if body.get('kind')=='independent' else None)
                with connect(view_update=update,audit_tables=tables,history_language=hist_lid,history_out=hist_out) as db:
                    result=annotations.create_sentence(db,body,lid)
                if update is not None:update.attach(result)
                if hist_out and 'history' in hist_out and isinstance(result,dict) and '_view_update' not in result:
                    result['_history']=hist_out['history']
                return self.send(result)
            if self.path in ('/api/layer-save','/api/layer-delete','/api/layer-order','/api/annotation-save'):
                with connect() as db:result=annotations.mutate(db,self.path.removeprefix('/api/'),body,lid)
                return self.send(result)
            if self.path in ('/api/writing-save','/api/writing-delete','/api/example-save','/api/example-delete'):
                with connect() as db:
                    result=dictionary_data.mutate(db,self.path.removeprefix('/api/'),body,lid,
                                                  sentence_edit=self.path=='/api/example-save')
                return self.send(result)
            if self.path=='/api/dictionary-copy':
                with connect() as db:result=lexicon.duplicate(db,lid,body)
                return self.send(result)
            if self.path in ('/api/lexeme-to-morpheme-preview','/api/lexeme-to-morpheme'):
                from corporium import morpheme_conversion
                with connect() as db:result=(morpheme_conversion.preview if self.path.endswith('-preview') else morpheme_conversion.convert)(db,lid,body)
                return self.send(result)
            if self.path in ('/api/morpheme-sync-writings','/api/morpheme-save','/api/morpheme-assign','/api/morpheme-merge','/api/morpheme-delete','/api/morpheme-unassign'):
                operation=self.path.removeprefix('/api/')
                embedded=operation=='morpheme-save' and '_expressions' in body
                update=None if embedded else save_validation.view_update(operation,body)
                creating=operation=='morpheme-save' and not body.get('id')
                tables=morpheme_registry.MORPHEME_CREATE_TABLES if creating and not embedded else None
                hist_lid=body.get('_history_language') if creating and isinstance(body.get('_history_language'),str) else None
                hist_out={} if hist_lid else None
                with connect(view_update=update,audit_tables=tables,history_language=hist_lid,history_out=hist_out,include_counts=bool(body.get('_include_counts'))) as db:
                    result=morpheme_registry.mutate(db,operation,body,lid)
                    if embedded:dictionary_expressions.save_embedded(db,lid,body,result)
                if update is not None:update.attach(result)
                if hist_out and 'history' in hist_out and isinstance(result,dict) and '_view_update' not in result:
                    result['_history']=hist_out['history']
                    if 'counts' in hist_out:result['_counts']=hist_out['counts']
                return self.send(result)
            if self.path=='/api/quick-edit-settings':
                with connect() as db:result=quick_edit.save(db,lid,body)
                return self.send(result)
            if self.path=='/api/homophone-phonology-save':
                with connect() as db:result=phonology.mutate(db,lid,body)
                return self.send(result)
            if self.path=='/api/synonym-save':
                with connect() as db:result=synonyms.mutate(db,lid,body)
                return self.send(result)
            if self.path=='/api/dictionary-save-impact':
                from corporium import dictionary_link_changes
                with connect(audit=False) as db:result=dictionary_link_changes.preview(db,lid,body)
                return self.send(result)
            if self.path=='/api/morpheme-save-preview':
                with connect() as db:result=morpheme_registry.save_plan(db,lid,body.get('id'),lexicon.normalize(body.get('body',{})),body.get('assignments'))
                return self.send(result)
            if self.path in ('/api/lexeme-save','/api/lexeme-delete','/api/lexeme-link','/api/lexeme-unlink','/api/lexeme-auto-link'):
                operation=self.path.removeprefix('/api/')
                embedded=operation=='lexeme-save' and '_expressions' in body
                update=None if embedded else save_validation.view_update(operation,body)
                creating=operation=='lexeme-save' and not body.get('id')
                tables=lexicon.LEXEME_CREATE_TABLES if creating and not embedded else None
                hist_lid=body.get('_history_language') if creating and isinstance(body.get('_history_language'),str) else None
                hist_out={} if hist_lid else None
                with connect(view_update=update,audit_tables=tables,history_language=hist_lid,history_out=hist_out,include_counts=bool(body.get('_include_counts'))) as db:
                    result=lexicon.mutate(db,operation,body,lid)
                    if embedded:dictionary_expressions.save_embedded(db,lid,body,result)
                if update is not None:update.attach(result)
                if hist_out and 'history' in hist_out and isinstance(result,dict) and '_view_update' not in result:
                    result['_history']=hist_out['history']
                    if 'counts' in hist_out:result['_counts']=hist_out['counts']
                return self.send(result)
            if self.path=='/api/import-language':
                with connect() as db:
                    result=languages.import_bundle(db,body['bundle'],lid)
                return self.send(result)
            if self.path=='/api/save-language':
                with connect() as db:
                    result=languages.save(db,body)
                return self.send(result)
            if self.path in ('/api/organize-text','/api/save-text-info','/api/save-folder','/api/delete-folder','/api/order-folder'):
                with connect() as db:
                    result=metadata.update(db,self.path.removeprefix('/api/'),body)
                return self.send(result)
            if self.path=='/api/paradigm-template-preview':
                from corporium import paradigm_templates
                with connect(audit=False) as db:result=paradigm_templates.preview(db,body)
                return self.send(result)
            if self.path in ('/api/copy-text','/api/duplicate-entry','/api/delete-entry','/api/delete-text','/api/move','/api/copy-entries','/api/merge','/api/split','/api/reorder-entry'):
                with connect() as db:
                    result=organize(db,self.path.removeprefix('/api/'),body,DB.parent/'backups')
                return self.send(result)
            if self.path == '/api/import':
                return self.send(import_text(body['title'],body.get('source',''),body['content']))
            if self.path == '/api/new-text':
                if body.get('empty'):
                    title=body.get('title','').strip()
                    if not title:raise ValueError('请填写文本标题')
                    tid=str(uuid.uuid4())
                    with connect() as db:db.execute('INSERT INTO texts(id,title,source,original,digest,errors,language_id) VALUES(?,?,?,?,NULL,?,?)',(tid,title,'','','[]',lid))
                    return self.send({'id':tid,'count':0,'errors':[]})
                return self.send(import_text(body['title'],body.get('source',''), '#pass([], (([], []),), [])\n// '+str(uuid.uuid4())))
            if self.path == '/api/save':
                with connect(sentence_edit=body) as db:
                    if not db.in_transaction: db.execute('BEGIN IMMEDIATE')
                    row = db.execute('SELECT revision FROM entries WHERE id=?',(body['id'],)).fetchone()
                    if row is None:
                        raise ValueError('条目不存在')
                    if row['revision'] != body['revision']:
                        return self.send({'error':'此条目已被修改，请刷新后再编辑'},409)
                    from corporium import gloss_inheritance
                    gloss_inheritance.check_revision(db,'corpus',body['id'],body)
                    entry = sentence_rows.one(db,'corpus',body['id'])
                    previous_entry=gloss_inheritance.load(db,'corpus',body['id'],record_sources.object_value(entry))
                    entry.update({k:body[k] for k in ('ipa','translation','words','notes')})
                    entry['words']=[{k:w.get(k,'content') for k in ('form','gloss','form_kind','gloss_kind')} for w in body['words']]
                    entry['words'],_=compact_edited_pairs(entry['words'],previous_entry['words'])
                    segmentation.preserve(previous_entry,entry)
                    if body.get('language_id'): languages.require(db,body['language_id'])
                    entry['language_id']=body.get('language_id',entry.get('language_id',''))
                    entry['language_notes']=body.get('language_notes',entry.get('language_notes',''))
                    grammaticality.copy_value(previous_entry,entry,body,'corpus')
                    entry['edited'] = True
                    analyze(entry)
                    from corporium import auto_reduplication
                    owner=db.execute('SELECT t.language_id FROM entries e JOIN texts t ON t.id=e.text_id WHERE e.id=?',(body['id'],)).fetchone()
                    auto_reduplication.on_save(db,'corpus',body['id'],entry,owner[0],previous=previous_entry)
                    segmentation.cleanup_links(entry)
                    # Ensure edited content still exports as one structurally identical call.
                    check, errors = parse(export_entry(entry))
                    if errors or len(check) != 1 or any(check[0][k] != entry[k] for k in ('ipa','translation')) or [(w['form'],w['gloss']) for w in check[0]['words']] != [(w['form'],w['gloss']) for w in entry['words']]:
                        raise ValueError('文本包含未配对的括号或未转义引号；请修正后保存')
                    sentence_rows.write(db,'corpus',body['id'],entry)
                with connect() as db:
                    review=db.execute('SELECT COUNT(*) FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id WHERE u.entry_id=? AND u.active=0',(body['id'],)).fetchone()[0]
                return self.send({'ok':True,'dictionary_review_count':review})
            if self.path == '/api/add':
                with connect() as db:
                    if not db.in_transaction: db.execute('BEGIN IMMEDIATE')
                    if not db.execute('SELECT id FROM texts WHERE id=?',(body['text_id'],)).fetchone():
                        raise ValueError('文本不存在')
                    pos = db.execute('SELECT COALESCE(MAX(position),0)+1 FROM entries WHERE text_id=?',(body['text_id'],)).fetchone()[0]
                    entry = analyze({'function':'pass','ipa':'','translation':'','words':[],'raw':'','line':None,'edited':True})
                    eid=str(uuid.uuid4())
                    sentence_rows.write(db,'corpus',eid,entry,columns=dict(text_id=body['text_id'],position=pos),insert=True)
                return self.send({'ok':True,'position':pos,'id':eid})
            self.send({'error':'未知操作'},404)
        except segmentation.BoundaryLoss as exc:
            self.send({'error':str(exc),'boundary_review':exc.losses},409)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            self.send({'error':str(exc)},400)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port',type=int,default=8765)
    ap.add_argument('--import-samples',action='store_true')
    args = ap.parse_args()
    first_run = not DB.exists()
    init()
    if args.import_samples and first_run:
        for file in (ROOT/'import typ').glob('*.typ'):
            result = import_text(file.stem,file.name,file.read_text(encoding='utf-8-sig'))
            print(file.name, json.dumps(result,ensure_ascii=False),flush=True)
    print(f'Local: http://localhost:{args.port}',flush=True)
    ThreadingHTTPServer(('127.0.0.1',args.port),Handler).serve_forever()
