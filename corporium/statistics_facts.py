"""Source-local vocabulary facts and active-reference totals for corpus counts."""
import json
from corporium import record_sources
from collections import defaultdict,OrderedDict
from contextlib import nullcontext

from corporium import long_tasks
from corporium import material_search_index


VERSION = 4
WHOLE_LINK_MIN = 10000
BULK_MIN = 400
LINEAR_REFERENCE_LIMIT = 400000
TABLES = ('statistics_words','statistics_fact_wordsets','statistics_fact_dependencies','statistics_reference_links','statistics_reference_totals','statistics_reference_batch',
          'statistics_fact_morpheme_words','statistics_fact_morphemes','statistics_fact_words',
          'statistics_record_facts','statistics_form_facts','statistics_fact_dirty','statistics_fact_state')


def drop(db):
    if (db.execute("SELECT 1 FROM sqlite_master WHERE name='statistics_fact_wordsets'").fetchone() and
        db.execute("SELECT 1 FROM sqlite_master WHERE name='count_sql_garbage_wordsets'").fetchone()):
        db.execute('INSERT OR IGNORE INTO count_sql_garbage_wordsets SELECT wordset FROM statistics_fact_wordsets')
    for name, in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name GLOB 'statistics_fact_*'").fetchall():
        db.execute('DROP TRIGGER "'+name.replace('"','""')+'"')
    for table in TABLES:
        row=db.execute('SELECT type FROM sqlite_master WHERE name=?',(table,)).fetchone()
        if row:db.execute('DROP '+('VIEW' if row[0]=='view' else 'TABLE')+' '+table)


def initialize(db):
    from corporium import save_validation
    validation_prior=save_validation.snapshot(db);schema=db.execute('PRAGMA main.schema_version').fetchone()[0]
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='statistics_fact_state'").fetchone()
    version=db.execute('SELECT version FROM statistics_fact_state').fetchone() if exists else None
    if exists and version is not None and version[0]==3:
        # V3 local facts already have the identical typed counting semantics.
        # The new read relation accepts them beside shared sequences, so keep
        # their contents and outstanding dirty owners through the upgrade.
        db.execute('UPDATE statistics_fact_state SET version=?',(VERSION,))
    elif exists and (version is None or version[0] != VERSION):
        drop(db)
        exists = False
    record_sources.schema_sql(db, '''
        CREATE TABLE IF NOT EXISTS statistics_fact_state(version INTEGER);
        CREATE TABLE IF NOT EXISTS statistics_fact_dirty(kind TEXT,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS statistics_record_facts(
          kind TEXT,id TEXT,text_id TEXT,owner_language TEXT,position INTEGER,source_rowid INTEGER,
          language_id TEXT,grammaticality TEXT,excluded INTEGER,targets INTEGER,
          mpw_morphemes INTEGER,mpw_slots INTEGER,mpw_clitics INTEGER,
          PRIMARY KEY(kind,id)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS statistics_fact_words(
          kind TEXT,id TEXT,position INTEGER,form TEXT,PRIMARY KEY(kind,id,position)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS statistics_fact_morphemes(
          kind TEXT,id TEXT,ordinal INTEGER,morpheme_id TEXT,form TEXT,gloss TEXT,role TEXT,n INTEGER,
          PRIMARY KEY(kind,id,ordinal)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS statistics_fact_morpheme_words(
          kind TEXT,id TEXT,ordinal INTEGER,word INTEGER,PRIMARY KEY(kind,id,ordinal,word)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS statistics_form_facts(
          form TEXT PRIMARY KEY,normal TEXT,lexical INTEGER,m INTEGER,c INTEGER) WITHOUT ROWID;
        CREATE INDEX IF NOT EXISTS statistics_fact_text ON statistics_record_facts(kind,text_id,position,id);
        CREATE INDEX IF NOT EXISTS statistics_fact_language ON statistics_record_facts(kind,owner_language,source_rowid,id);
        CREATE TABLE IF NOT EXISTS statistics_fact_dependencies(
          kind TEXT,id TEXT,target TEXT,PRIMARY KEY(kind,id,target)) WITHOUT ROWID;
        CREATE INDEX IF NOT EXISTS statistics_fact_targets ON statistics_fact_dependencies(target,kind,id);
        CREATE TABLE IF NOT EXISTS statistics_reference_links(id TEXT PRIMARY KEY,entry_id TEXT,language_id TEXT);
        CREATE INDEX IF NOT EXISTS statistics_fact_reference_owner ON statistics_reference_links(entry_id,id);
        CREATE TABLE IF NOT EXISTS statistics_reference_totals(
          entry_id TEXT,language_id TEXT,n INTEGER,PRIMARY KEY(entry_id,language_id)) WITHOUT ROWID;
        CREATE INDEX IF NOT EXISTS statistics_fact_reference_language ON statistics_reference_totals(language_id,entry_id);
        CREATE TABLE IF NOT EXISTS statistics_reference_batch(id INTEGER PRIMARY KEY CHECK(id=1));
    ''')
    from corporium import statistics_wordsets
    statistics_wordsets.initialize(db)
    record_sources.trigger(db,'statistics_fact_reference_add','''AFTER INSERT ON statistics_reference_links
          WHEN NOT EXISTS(SELECT 1 FROM statistics_reference_batch) BEGIN
          INSERT INTO statistics_reference_totals VALUES(NEW.entry_id,NEW.language_id,1)
            ON CONFLICT(entry_id,language_id) DO UPDATE SET n=n+1;
        END''')
    record_sources.trigger(db,'statistics_fact_reference_remove','''AFTER DELETE ON statistics_reference_links
          WHEN NOT EXISTS(SELECT 1 FROM statistics_reference_batch) BEGIN
          UPDATE statistics_reference_totals SET n=n-1 WHERE entry_id=OLD.entry_id AND language_id=OLD.language_id;
          DELETE FROM statistics_reference_totals WHERE entry_id=OLD.entry_id AND language_id=OLD.language_id AND n=0;
        END''')
    def dirty(select):
        return '''INSERT INTO statistics_fact_dirty SELECT s.kind,s.id FROM ('''+select+''') s
          WHERE NOT EXISTS(SELECT 1 FROM statistics_fact_dirty d WHERE d.kind=s.kind AND d.id=s.id);'''
    for table in ('entries','dictionary_examples','corpus_units','lexical_links','component_links',
                  'morphology_analyses','lexical_reviews','lexemes','morphemes','morpheme_components','texts',
                  'independent_links','independent_word_overrides'):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():continue
        for event in ('INSERT','UPDATE','DELETE'):
            body = ''
            refs = ('OLD','NEW') if event=='UPDATE' else ('OLD',) if event=='DELETE' else ('NEW',)
            for ref in refs:
                if table in ('entries','dictionary_examples'):
                    kind = 'corpus' if table=='entries' else 'independent'
                    select = f"SELECT '{kind}' kind,{ref}.id id"
                elif table in ('independent_links','independent_word_overrides'):
                    select = f"SELECT 'independent' kind,{ref}.example_id id"
                elif table=='corpus_units':
                    select = f"SELECT 'corpus' kind,{ref}.entry_id id"
                elif table=='lexical_links':
                    select = f"SELECT 'corpus' kind,entry_id id FROM corpus_units WHERE id={ref}.unit_id"
                elif table in ('component_links','morphology_analyses','lexical_reviews'):
                    select = f"SELECT 'corpus' kind,u.entry_id id FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id WHERE l.id={ref}.id"
                elif table=='texts':
                    select = f"SELECT 'corpus' kind,id FROM entries WHERE text_id={ref}.id"
                else:
                    target = ref+'.lexeme_id' if table=='morpheme_components' else ref+'.id'
                    select = ('SELECT kind,id FROM statistics_fact_dependencies WHERE target='+target+
                              " UNION SELECT 'corpus',u.entry_id FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id WHERE l.lexeme_id="+target+
                              " UNION SELECT 'independent',example_id FROM independent_links WHERE lexeme_id="+target)
                body += dirty(select)
            when = ''
            if event=='UPDATE' and table in ('entries','dictionary_examples','lexemes','morphemes'):
                fields = {'entries':('id','text_id','position'), 'dictionary_examples':('id','language_id'),
                          'lexemes':('id','language_id','headword'), 'morphemes':('id','language_id','form','number')}[table]
                changed = [f'OLD.{field} IS NOT NEW.{field}' for field in ('rowid',*fields)]
                omitted = "'$.notes','$.translation','$.ipa','$.language_notes'" if table in ('entries','dictionary_examples') else "'$.notes'"
                changed.append(record_sources.change_sql(db,table,record_sources.STATISTICS,
                    f'CASE WHEN OLD.body IS NOT NEW.body THEN json_remove(OLD.body,{omitted}) IS NOT json_remove(NEW.body,{omitted}) ELSE 0 END'))
                when = ' WHEN '+' OR '.join(changed)
                if table=='lexemes':
                    structure = record_sources.change_sql(db,table,record_sources.STRUCTURE,
                        "json_extract(OLD.body,'$.word_structure') IS NOT json_extract(NEW.body,'$.word_structure')")
                    when=f' WHEN OLD.id IS NOT NEW.id OR OLD.language_id IS NOT NEW.language_id OR {structure}'
            if event=='UPDATE' and table=='texts':
                when = ' WHEN OLD.id IS NOT NEW.id OR OLD.language_id IS NOT NEW.language_id'
            name = f'statistics_fact_{table}_{event}'
            sql = f'CREATE TRIGGER {name} AFTER {event} ON {table}{when} BEGIN {body} END'
            previous = db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?",(name,)).fetchone()
            if previous and previous[0]!=sql:
                db.execute('DROP TRIGGER '+name)
            if not previous or previous[0]!=sql:
                db.execute(sql)
    if not exists:
        db.execute('INSERT INTO statistics_fact_state VALUES(?)',(VERSION,))
        db.execute("INSERT INTO statistics_fact_dirty SELECT 'corpus',id FROM entries UNION ALL SELECT 'independent',id FROM dictionary_examples")
    if validation_prior is not None and schema!=db.execute('PRAGMA main.schema_version').fetchone()[0]:
        save_validation.initialize(db,validation_prior)


def ready(db,lid=None,scope=None):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='statistics_fact_state'").fetchone():
        return False
    try:
        with material_search_index.preparing(db):
            prepare(db,lid,scope)
        return True
    except material_search_index.Unavailable:
        return False
    except (ValueError,KeyError,TypeError):
        # The original scope reader owns diagnostics for malformed legacy
        # records; a damaged page elsewhere must not block a smaller scope.
        return False


def preparation_scope(db,lid,scope):
    """Select authoritative owners plus prior references that may need retiring."""
    db.execute('DROP TABLE IF EXISTS temp.statistics_prepare_owners')
    db.execute('CREATE TEMP TABLE statistics_prepare_owners(kind TEXT,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID')
    mode=scope['mode']
    # Small daily updates must be driven by the dirty identities, not by the
    # complete language/reference union. Previous facts/reference totals keep
    # removals and owners moved out of a requested scope visible for retirement.
    if db.execute('SELECT count(*) FROM (SELECT 1 FROM statistics_fact_dirty LIMIT 401)').fetchone()[0]<=400:
        for kind,table in (('corpus','entries'),('independent','dictionary_examples')):
            ids=[r[0] for r in db.execute('SELECT id FROM statistics_fact_dirty WHERE kind=?',(kind,))]
            for owner in ids:
                row=db.execute('SELECT * FROM '+table+' WHERE id=?',(owner,)).fetchone()
                old=db.execute('SELECT text_id,owner_language FROM statistics_record_facts WHERE kind=? AND id=?',(kind,owner)).fetchone()
                include=row is None
                if kind=='corpus':
                    tids={r for r in (row['text_id'] if row else None,old['text_id'] if old else None) if r}
                    if mode=='texts':include|=bool(tids.intersection(scope['text_ids']))
                    elif mode=='language':
                        include|=any(db.execute("SELECT 1 FROM texts WHERE id=? AND (?='all' OR language_id=?)",(tid,lid,lid)).fetchone() is not None for tid in tids)
                        include|=bool(old is not None and (lid=='all' or old['owner_language']==lid))
                    if scope['include_dictionary'] and not include:
                        include=db.execute("SELECT 1 FROM statistics_reference_totals WHERE entry_id=? AND (?='all' OR language_id=?) LIMIT 1",(owner,lid,lid)).fetchone() is not None
                        if not include:
                            include=db.execute("""SELECT 1 FROM corpus_units u CROSS JOIN lexical_links l ON l.unit_id=u.id
                              JOIN lexemes x ON x.id=l.lexeme_id WHERE u.entry_id=? AND u.active=1
                              AND (?='all' OR x.language_id=?) LIMIT 1""",(owner,lid,lid)).fetchone() is not None
                elif scope['include_dictionary'] or scope.get('include_independent',mode in ('language','independent')):
                    include|=bool((row is not None and (lid=='all' or row['language_id']==lid)) or
                                  (old is not None and (lid=='all' or old['owner_language']==lid)))
                if include:db.execute('INSERT INTO statistics_prepare_owners VALUES(?,?)',(kind,owner))
        return
    if mode in ('language','texts'):
        where="(?='all' OR t.language_id=?)";args=[lid,lid]
        if mode=='texts':
            where+=' AND t.id IN ('+','.join('?' for _ in scope['text_ids'])+')';args+=scope['text_ids']
        db.execute("INSERT OR IGNORE INTO statistics_prepare_owners SELECT 'corpus',e.id FROM texts t JOIN entries e ON e.text_id=t.id WHERE "+where,args)
    # If every corpus owner is already selected, dictionary citations cannot
    # add another current owner. The retirement pass below still finds orphans.
    all_corpus=not db.execute("""SELECT 1 FROM entries e LEFT JOIN temp.statistics_prepare_owners s
      ON s.kind='corpus' AND s.id=e.id WHERE s.id IS NULL LIMIT 1""").fetchone()
    if scope['include_dictionary'] and not all_corpus:
        # Include former references too: removing the last link must invalidate
        # the old totals before they are used to choose dictionary examples.
        db.execute("""INSERT OR IGNORE INTO statistics_prepare_owners
          SELECT 'corpus',u.entry_id FROM lexemes x CROSS JOIN lexical_links l ON l.lexeme_id=x.id
          JOIN corpus_units u ON u.id=l.unit_id WHERE u.active=1 AND (?='all' OR x.language_id=?)
          UNION SELECT 'corpus',entry_id FROM statistics_reference_totals WHERE ?='all' OR language_id=?""",(lid,lid,lid,lid))
    if scope['include_dictionary'] or scope.get('include_independent',mode in ('language','independent')):
        db.execute("INSERT OR IGNORE INTO statistics_prepare_owners SELECT 'independent',id FROM dictionary_examples WHERE ?='all' OR language_id=?",(lid,lid))
    # Orphan facts are cheap to retire and must never become phantom references.
    for kind,table in (('corpus','entries'),('independent','dictionary_examples')):
        db.execute(f'''INSERT OR IGNORE INTO statistics_prepare_owners SELECT kind,id FROM statistics_fact_dirty d
          WHERE kind=? AND NOT EXISTS(SELECT 1 FROM {table} s WHERE s.id=d.id)''',(kind,))


def prepare(db,lid=None,scope=None):
    scoped=lid is not None and scope is not None
    pending=db.execute('SELECT count(*) FROM (SELECT 1 FROM statistics_fact_dirty LIMIT 401)').fetchone()[0]
    if not pending:
        return
    if scoped:preparation_scope(db,lid,scope)
    with material_search_index.writing_cache(db) if pending>400 else nullcontext():
        _prepare(db,scoped)


def _linear_reference_totals(db):
    """Stage cited native rowids, then read/group wide headers in source order."""
    limit=LINEAR_REFERENCE_LIMIT
    if db.execute("SELECT count(*) FROM (SELECT 1 FROM temp.statistics_bulk_owners WHERE kind='corpus' LIMIT ?)",(limit+1,)).fetchone()[0]>limit:return False
    if db.execute('SELECT count(*) FROM (SELECT 1 FROM lexical_links LIMIT ?)',(limit+1,)).fetchone()[0]>limit:return False
    db.execute('CREATE TEMP TABLE IF NOT EXISTS statistics_reference_rows(unit INTEGER PRIMARY KEY,language TEXT)')
    db.execute('DELETE FROM temp.statistics_reference_rows')
    # This UUID lookup is covered by the existing primary-key index. Fetching
    # owner/active only later avoids random visits to the wide unit table.
    db.execute('''INSERT INTO temp.statistics_reference_rows SELECT u.rowid,x.language_id FROM lexical_links l
      CROSS JOIN corpus_units u ON u.id=l.unit_id CROSS JOIN lexemes x ON x.id=l.lexeme_id
      WHERE x.language_id IS NOT NULL''')
    # Group first, then verify selected/real owners once per owner+language.
    # No Python map, per-link INSERT, or cross-language pruning is needed.
    db.execute('''INSERT INTO statistics_reference_totals SELECT g.owner,g.language,g.n FROM (
      SELECT u.entry_id owner,r.language,count(*) n FROM temp.statistics_reference_rows r
      CROSS JOIN corpus_units u ON u.rowid=r.unit WHERE u.active=1 GROUP BY u.entry_id,r.language) g
      CROSS JOIN temp.statistics_bulk_owners o ON o.kind='corpus' AND o.id=g.owner
      CROSS JOIN entries e ON e.id=g.owner''')
    return True


def _bulk_prepare(db,scoped):
    """Prepare ordinary dirty records as one relation, before object fallback.

    This uses the exact fast-reader eligibility rules. Structural/legacy inputs
    remain dirty for the existing complete reader, within the same transaction.
    """
    from corporium import statistics_fast
    db.execute('CREATE TEMP TABLE IF NOT EXISTS statistics_bulk_owners(kind TEXT,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID')
    db.execute('DELETE FROM temp.statistics_bulk_owners')
    scope=' JOIN temp.statistics_prepare_owners s ON s.kind=d.kind AND s.id=d.id' if scoped else ''
    db.execute('INSERT INTO temp.statistics_bulk_owners SELECT d.kind,d.id FROM statistics_fact_dirty d'+scope)
    from corporium import statistics_wordsets
    statistics_wordsets.clear(db,'(kind,id) IN (SELECT kind,id FROM temp.statistics_bulk_owners)')
    for name in ('statistics_record_facts','statistics_fact_words','statistics_fact_morphemes',
                 'statistics_fact_morpheme_words','statistics_fact_dependencies'):
        db.execute('DELETE FROM '+name+' WHERE (kind,id) IN (SELECT kind,id FROM temp.statistics_bulk_owners)')
    db.execute('DROP TABLE IF EXISTS temp.statistics_bulk_links')
    pending=db.execute("SELECT count(*) FROM temp.statistics_bulk_owners WHERE kind='corpus'").fetchone()[0]
    total=db.execute('SELECT count(*) FROM entries').fetchone()[0]
    db.execute('INSERT INTO statistics_reference_batch VALUES(1)')
    db.execute("DELETE FROM statistics_reference_links WHERE entry_id IN (SELECT id FROM temp.statistics_bulk_owners WHERE kind='corpus')")
    db.execute("DELETE FROM statistics_reference_totals WHERE entry_id IN (SELECT id FROM temp.statistics_bulk_owners WHERE kind='corpus')")
    whole=pending>WHOLE_LINK_MIN and pending*3>=total
    linear=whole and _linear_reference_totals(db)
    if whole and not linear:
        # Cover both sides of the unit-ordered join. The original UUID index
        # otherwise fetches a wide research row for every citation. These source
        # indexes also keep subsequent full rebuilds and target updates bounded.
        from corporium import analysis_source_indexes
        analysis_source_indexes.ensure(db)
        all_owners=not db.execute("""SELECT 1 FROM entries e LEFT JOIN temp.statistics_bulk_owners o
          ON o.kind='corpus' AND o.id=e.id WHERE o.id IS NULL LIMIT 1""").fetchone()
        restriction='' if all_owners else " WHERE EXISTS(SELECT 1 FROM temp.statistics_bulk_owners o WHERE o.kind='corpus' AND o.id=u.entry_id)"
        db.execute('''CREATE TEMP TABLE statistics_bulk_links AS SELECT l.id,u.entry_id owner,l.lexeme_id target,x.language_id language,u.active
          FROM lexical_links l INDEXED BY statistics_link_units
          CROSS JOIN corpus_units u INDEXED BY statistics_unit_owners ON u.id=l.unit_id
          LEFT JOIN lexemes x ON x.id=l.lexeme_id'''+restriction)
    elif not linear:
        db.execute('''CREATE TEMP TABLE statistics_bulk_links AS SELECT l.id,u.entry_id owner,l.lexeme_id target,x.language_id language,u.active
          FROM temp.statistics_bulk_owners o CROSS JOIN corpus_units u ON u.entry_id=o.id
          CROSS JOIN lexical_links l ON l.unit_id=u.id LEFT JOIN lexemes x ON x.id=l.lexeme_id WHERE o.kind='corpus' ''')
    if not linear:db.execute('CREATE INDEX temp.statistics_bulk_link_owner ON statistics_bulk_links(owner,target)')
    # Reference triggers maintain one-link edits. A full bootstrap computes the
    # same totals in one GROUP BY instead of updating them for every link.
    if not linear:
        db.execute("""INSERT INTO statistics_reference_totals SELECT owner,language,count(*) FROM temp.statistics_bulk_links
          WHERE active=1 AND language IS NOT NULL AND EXISTS(SELECT 1 FROM entries e WHERE e.id=owner)
          GROUP BY owner,language""")
    db.execute('DELETE FROM statistics_reference_batch')
    morph_links=bool(db.execute('SELECT 1 FROM morphemes m JOIN lexical_links l ON l.lexeme_id=m.id LIMIT 1').fetchone() or
                     db.execute('SELECT 1 FROM component_links LIMIT 1').fetchone())
    with statistics_wordsets.bootstrap_store(db):
        for kind,table in (('corpus','entries'),('independent','dictionary_examples')):
            statistics_fast.prepare(db,kind,None,morph_links=morph_links,owners_table='statistics_bulk_owners',bulk_links=True)
            db.execute('DELETE FROM statistics_fact_dirty WHERE kind=? AND id IN (SELECT id FROM temp.statistics_fast_owners)',(kind,))
            # Deleted owners have no facts to produce; their former rows have just
            # been retired, but orphan identities must not remain in the queue.
            db.execute(f'''DELETE FROM statistics_fact_dirty WHERE kind=?
              AND id IN (SELECT id FROM temp.statistics_bulk_owners WHERE kind=?)
              AND NOT EXISTS(SELECT 1 FROM {table} e WHERE e.id=statistics_fact_dirty.id)''',(kind,kind))


def _prepare(db,scoped=False):
    from corporium.vocabulary_statistics import Collector
    from corporium.corpus_statistics import WordCounter
    from corporium import mpw_statistics
    from corporium import word_values
    references_ready=False
    if word_values.enabled(db) and db.execute('SELECT count(*) FROM (SELECT 1 FROM statistics_fact_dirty LIMIT ?)',(BULK_MIN+1,)).fetchone()[0]>BULK_MIN:
        _bulk_prepare(db,scoped)
        references_ready=True
        scope=' JOIN temp.statistics_prepare_owners s ON s.kind=d.kind AND s.id=d.id' if scoped else ''
        if not db.execute('SELECT 1 FROM statistics_fact_dirty d'+scope+' LIMIT 1').fetchone():return
    native_ids=None
    # Bulk SQL has already consumed ordinary owners. A bounded structural tail
    # needs only its direct/adopted native morphemes, not the whole catalog.
    if db.execute('SELECT count(*) FROM (SELECT 1 FROM statistics_fact_dirty LIMIT 10001)').fetchone()[0]<=10000:
        db.execute('CREATE TEMP TABLE IF NOT EXISTS statistics_needed_targets(id TEXT PRIMARY KEY) WITHOUT ROWID')
        db.execute('DELETE FROM temp.statistics_needed_targets')
        scoped_join=' JOIN temp.statistics_prepare_owners s ON s.kind=d.kind AND s.id=d.id' if scoped else ''
        db.execute('''INSERT OR IGNORE INTO temp.statistics_needed_targets
          SELECT l.lexeme_id FROM statistics_fact_dirty d'''+scoped_join+'''
          CROSS JOIN corpus_units u ON u.entry_id=d.id CROSS JOIN lexical_links l ON l.unit_id=u.id WHERE d.kind='corpus'
          UNION SELECT l.lexeme_id FROM statistics_fact_dirty d'''+scoped_join+'''
          CROSS JOIN independent_links l ON l.example_id=d.id WHERE d.kind='independent' ''')
        native_ids=[r[0] for r in db.execute('''SELECT id FROM morphemes WHERE id IN (SELECT id FROM temp.statistics_needed_targets)
          UNION SELECT c.morpheme_id FROM temp.statistics_needed_targets n CROSS JOIN morpheme_components c ON c.lexeme_id=n.id''')]
    collector = Collector(db,native_ids=native_ids)
    source_roots=OrderedDict()
    counter = WordCounter()
    mpw = mpw_statistics.Counter(counter)
    db.execute('CREATE TEMP TABLE IF NOT EXISTS statistics_batch_links(id TEXT PRIMARY KEY,owner TEXT,target TEXT,language TEXT,active INTEGER) WITHOUT ROWID')
    db.execute('CREATE INDEX IF NOT EXISTS temp.statistics_batch_link_owner ON statistics_batch_links(owner,target)')
    pending_corpus=db.execute("SELECT count(*) FROM temp.statistics_prepare_owners s CROSS JOIN statistics_fact_dirty d ON d.kind=s.kind AND d.id=s.id WHERE s.kind='corpus'" if scoped else
                             "SELECT count(*) FROM statistics_fact_dirty WHERE kind='corpus'").fetchone()[0]
    corpus_total=db.execute('SELECT count(*) FROM entries').fetchone()[0]
    whole_links=pending_corpus>WHOLE_LINK_MIN and pending_corpus*3>=corpus_total
    if whole_links:
        db.execute('DROP TABLE IF EXISTS temp.statistics_all_links')
        scope_clause=" AND EXISTS(SELECT 1 FROM temp.statistics_prepare_owners s WHERE s.kind='corpus' AND s.id=u.entry_id)" if scoped else ''
        db.execute('''CREATE TEMP TABLE statistics_all_links AS SELECT l.id,u.entry_id owner,l.lexeme_id target,x.language_id language,u.active
          FROM lexical_links l CROSS JOIN corpus_units u ON u.id=l.unit_id LEFT JOIN lexemes x ON x.id=l.lexeme_id
          WHERE EXISTS(SELECT 1 FROM statistics_fact_dirty d WHERE d.kind='corpus' AND d.id=u.entry_id)'''+scope_clause)
        db.execute('CREATE INDEX temp.statistics_all_link_owner ON statistics_all_links(owner,target)')
    for kind, table in (('corpus','entries'), ('independent','dictionary_examples')):
        sequential = not scoped and not db.execute('SELECT 1 FROM statistics_record_facts WHERE kind=? LIMIT 1',(kind,)).fetchone()
        last_row = None
        while True:
            if sequential:
                where = '' if last_row is None else ' WHERE rowid>?'
                params = () if last_row is None else (last_row,)
                batch = db.execute(f'SELECT id,rowid FROM {table}'+where+' ORDER BY rowid LIMIT 400',params).fetchall()
                if not batch:
                    sequential = False
                    continue
                last_row = batch[-1]['rowid']
            else:
                query='SELECT d.id FROM statistics_fact_dirty d'
                if scoped:query+=' JOIN temp.statistics_prepare_owners s ON s.kind=d.kind AND s.id=d.id'
                batch = db.execute(query+' WHERE d.kind=? LIMIT 400',(kind,)).fetchall()
            if not batch:
                break
            ids = [row[0] for row in batch]
            marks = ','.join('?' for _ in ids)
            from corporium import statistics_wordsets
            statistics_wordsets.clear(db,'kind=? AND id IN ('+marks+')',[kind,*ids])
            for name in ('statistics_record_facts','statistics_fact_words','statistics_fact_morphemes','statistics_fact_morpheme_words'):
                db.execute('DELETE FROM '+name+' WHERE kind=? AND id IN ('+marks+')',[kind,*ids])
            db.execute('DELETE FROM statistics_fact_dependencies WHERE kind=? AND id IN ('+marks+')',[kind,*ids])
            if kind=='corpus':
                dependencies=defaultdict(set)
                db.execute('DELETE FROM temp.statistics_batch_links')
                if whole_links:
                    db.execute('INSERT INTO temp.statistics_batch_links SELECT * FROM temp.statistics_all_links WHERE owner IN ('+marks+')',ids)
                else:
                    db.execute('''INSERT INTO temp.statistics_batch_links SELECT l.id,u.entry_id,l.lexeme_id,x.language_id,u.active
                      FROM corpus_units u CROSS JOIN lexical_links l ON l.unit_id=u.id LEFT JOIN lexemes x ON x.id=l.lexeme_id
                      WHERE u.entry_id IN ('''+marks+')',ids)
                for link in db.execute('SELECT DISTINCT owner,target FROM temp.statistics_batch_links'):
                    dependencies[link['owner']].add(link['target'])
                if not references_ready:
                    db.execute('INSERT INTO statistics_reference_batch VALUES(1)')
                    db.execute('DELETE FROM statistics_reference_links WHERE entry_id IN ('+marks+')',ids)
                    db.execute('DELETE FROM statistics_reference_totals WHERE entry_id IN ('+marks+')',ids)
                    db.execute('''INSERT INTO statistics_reference_totals SELECT owner,language,count(*) FROM temp.statistics_batch_links
                      WHERE active=1 AND language IS NOT NULL AND EXISTS(SELECT 1 FROM entries e WHERE e.id=owner)
                      GROUP BY owner,language''')
                    db.execute('DELETE FROM statistics_reference_batch')
                collector.load_batch(ids)
                sql = '''SELECT e.id,e.text_id,e.position,e.rowid source_rowid,t.language_id
                  FROM entries e JOIN texts t ON t.id=e.text_id WHERE e.id IN ('''+marks+')'
            else:
                sql = 'SELECT id,NULL text_id,rowid position,rowid source_rowid,language_id FROM dictionary_examples WHERE id IN ('+marks+')'
            from corporium import statistics_fast
            complete=statistics_fast.prepare(db,kind,ids,morph_links=collector.corpus_links_required,links_prepared=True)
            remaining=[key for key in ids if key not in complete]
            if not remaining:
                db.execute('DELETE FROM statistics_fact_dirty WHERE kind=? AND id IN ('+marks+')',[kind,*ids])
                continue
            sql=sql.replace('IN ('+marks+')','IN ('+','.join('?' for _ in remaining)+')')
            from corporium import sentence_rows
            records=sentence_rows.for_counts(db,kind,db.execute(sql,remaining),_roots=source_roots)
            pending_facts=[];pending_targets=[];pending_words=[];pending_morphemes=[];pending_indices=[];pending_bytes=0
            def flush():
                nonlocal pending_bytes
                db.executemany('INSERT INTO statistics_record_facts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',pending_facts)
                db.executemany('INSERT INTO statistics_fact_words VALUES(?,?,?,?)',pending_words)
                db.executemany('INSERT INTO statistics_fact_morphemes VALUES(?,?,?,?,?,?,?,?)',pending_morphemes)
                db.executemany('INSERT INTO statistics_fact_morpheme_words VALUES(?,?,?,?)',pending_indices)
                db.executemany('INSERT INTO statistics_fact_dependencies VALUES(?,?,?)',pending_targets)
                for items in (pending_facts,pending_words,pending_morphemes,pending_indices,pending_targets):items.clear()
                pending_bytes=0
            for row in long_tasks.steps(records):
                body = row['body']
                if kind=='independent':
                    from corporium.independent_links import source_body
                    source_body(db,row['id'],body)
                language = body.get('language_id') or row['language_id']
                rid = 'independent:'+row['id'] if kind=='independent' else row['id']
                collector.hits.clear();collector.forms.clear();collector.morphemes.clear()
                collector.row_types.clear();collector.morpheme_words.clear();collector.root_words.clear()
                count = collector.record(rid,body,language,row['text_id'],counter,facts_only=True)
                morphemes = [{**{k:r[k] for k in ('key','id','form','gloss','kind','count')},'indices':sorted(r['indices'])}
                             for r in collector.morphemes.values()]
                values = mpw.record(body.get('words',[]))
                facts = dict(words=[[h['word'],h['form']] for h in collector.hits],morphemes=morphemes,
                             excluded=len(body.get('words',[]))-count,language_id=language,
                             grammaticality=body.get('grammaticality',''),targets=bool(body.get('targets')),
                             mpw=[values[k] for k in ('morphemes','word_slots','clitic_words')])
                owner=row['id']
                pending_facts.append((kind,owner,row['text_id'],row['language_id'],row['position'],row['source_rowid'],
                    language,facts['grammaticality'],facts['excluded'],facts['targets'],*facts['mpw']))
                pending_words.extend((kind,owner,pos,form) for pos,form in facts['words'])
                for ordinal,m in enumerate(morphemes):
                    pending_morphemes.append((kind,owner,ordinal,m['id'],m['form'],m['gloss'],m['kind'],m['count']))
                    pending_indices.extend((kind,owner,ordinal,index) for index in m['indices'])
                pending_bytes+=1024+sum(96+4*len(form) for _,form in facts['words'])+512*len(morphemes)
                targets = {r['id'] for r in morphemes}
                if kind=='corpus':targets.update(dependencies[row['id']])
                else:targets.update(link.get('lexeme_id') for link in body.get('targets',[]))
                pending_targets.extend((kind,row['id'],target) for target in targets if target)
                if pending_bytes>=4*1024**2:flush()
            flush()
            db.execute('DELETE FROM statistics_fact_dirty WHERE kind=? AND id IN ('+marks+')',[kind,*ids])


def records(db,kind,rows):
    """Hydrate the public statistics fact shape from one bounded native batch."""
    from itertools import islice
    from corporium import statistics_wordsets
    words_relation=statistics_wordsets.fact_relation(db)
    iterator=iter(rows)
    while batch:=list(islice(iterator,400)):
        ids=[r['id'] for r in batch];marks=','.join('?' for _ in ids)
        facts={r['id']:dict(words=[],morphemes=[],excluded=r['excluded'],language_id=r['fact_language'] if 'fact_language' in r.keys() else r['language_id'],
            grammaticality=r['grammaticality'],targets=bool(r['targets']),
            mpw=[r['mpw_morphemes'],r['mpw_slots'],r['mpw_clitics']]) for r in batch}
        for row in db.execute(f'SELECT id,position,form FROM {words_relation} WHERE kind=? AND id IN ({marks}) ORDER BY id,position',(kind,*ids)):
            facts[row['id']]['words'].append([row['position'],row['form']])
        morphemes={}
        for r in db.execute(f'SELECT * FROM statistics_fact_morphemes WHERE kind=? AND id IN ({marks}) ORDER BY id,ordinal',(kind,*ids)):
            item=dict(key=json.dumps((r['morpheme_id'],r['role'])),id=r['morpheme_id'],form=r['form'],gloss=r['gloss'],kind=r['role'],count=r['n'],indices=[])
            facts[r['id']]['morphemes'].append(item);morphemes[r['id'],r['ordinal']]=item
        for r in db.execute(f'SELECT id,ordinal,word FROM statistics_fact_morpheme_words WHERE kind=? AND id IN ({marks}) ORDER BY id,ordinal,word',(kind,*ids)):
            morphemes[r['id'],r['ordinal']]['indices'].append(r['word'])
        yield from (dict(r,body=facts[r['id']]) for r in batch)


def read(db,kind,owner):
    return next(records(db,kind,db.execute('SELECT * FROM statistics_record_facts WHERE kind=? AND id=?',(kind,owner))))['body']
