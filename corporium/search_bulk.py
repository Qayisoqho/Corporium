"""Bounded set registration and transactional cold search index construction.

Only disposable tables participate. Unique constraints stay online; Python
normalizes distinct strings while SQLite publishes their occurrence relations.
"""
from contextlib import contextmanager
from contextvars import ContextVar

from corporium import corpus
from corporium import long_tasks

ACTIVE = ContextVar('search_bulk_indexes', default=())
TABLES = ('sentence_search_values', 'sentence_search_postings',
          'projection_search_values', 'gloss_search_recipes', 'gloss_search_words',
          'gloss_search_keys', 'gloss_search_dependencies', 'material_search_custom',
          'material_search_custom_deps', 'material_search_targets', 'sentence_scope_records')


def _tables_for(field):
    if field is None or field == 'all':
        return TABLES
    if field == 'gloss':
        return ('projection_search_values', 'gloss_search_recipes', 'gloss_search_words',
                'gloss_search_keys', 'gloss_search_dependencies', 'sentence_scope_records')
    if field == 'morpheme':
        return ('sentence_search_values', 'sentence_search_postings',
                'projection_search_values', 'gloss_search_recipes', 'gloss_search_words',
                'gloss_search_keys', 'gloss_search_dependencies', 'sentence_scope_records')
    if field in ('layers', 'writings') or (isinstance(field, str) and field.startswith(('layer:', 'writing:'))):
        return ('projection_search_values', 'gloss_search_recipes', 'gloss_search_words',
                'gloss_search_keys', 'gloss_search_dependencies', 'material_search_custom',
                'material_search_custom_deps', 'material_search_targets', 'sentence_scope_records')
    return ('sentence_search_values', 'sentence_search_postings', 'sentence_scope_records')


def active(db):
    return (id(db), '') in ACTIVE.get()


def deferred(db, prefix):
    return (id(db), prefix) in ACTIVE.get()


@contextmanager
def bootstrap(db, field=None):
    """Defer nonunique indexes, FTS writes, and bulk-replaceable insert triggers on empty tables."""
    if active(db):
        yield
        return
    from corporium import save_validation
    indexes = []
    prefixes = []
    triggers = []
    for table in _tables_for(field):
        if not db.execute('SELECT 1 FROM sqlite_master WHERE name=?', (table,)).fetchone():
            continue
        if db.execute('SELECT 1 FROM '+table+' LIMIT 1').fetchone():
            continue
        names = [r[1] for r in db.execute('PRAGMA index_list('+table+')') if not r[2]]
        for name in names:
            sql = db.execute('SELECT sql FROM sqlite_master WHERE name=?', (name,)).fetchone()[0]
            if sql:indexes.append((name, sql))
        if table in ('sentence_search_values', 'projection_search_values'):
            prefix = table.removesuffix('_values')
            if db.execute('SELECT 1 FROM sqlite_master WHERE name=?', (prefix+'_fts',)).fetchone():
                prefixes.append(prefix)
        if table == 'gloss_search_recipes':
            row = db.execute(
                "SELECT name,sql FROM sqlite_master WHERE type='trigger' AND tbl_name='gloss_search_recipes' AND name='grammar_usage_recipe_INSERT'"
            ).fetchone()
            if row and row[1]:
                triggers.append((row[0], row[1]))
        elif table == 'gloss_search_words':
            row = db.execute(
                "SELECT name,sql FROM sqlite_master WHERE type='trigger' AND tbl_name='gloss_search_words' AND name='grammar_usage_gloss_search_words_INSERT'"
            ).fetchone()
            if row and row[1]:
                triggers.append((row[0], row[1]))
    if not indexes and not prefixes and not triggers:
        yield
        return
    dropped_triggers = {name for name, _ in triggers}
    prior = save_validation.snapshot(db)
    db.execute('SAVEPOINT search_bulk_bootstrap')
    token = ACTIVE.set((*ACTIVE.get(), (id(db), ''), *((id(db), p) for p in prefixes)))
    try:
        for name, _ in indexes:
            db.execute('DROP INDEX "' + name.replace('"', '""') + '"')
        for name, _ in triggers:
            db.execute('DROP TRIGGER "' + name.replace('"', '""') + '"')
        yield
        for prefix in prefixes:
            long_tasks.checkpoint()
            db.execute(f"INSERT INTO {prefix}_fts({prefix}_fts) VALUES('rebuild')")
        if 'grammar_usage_recipe_INSERT' in dropped_triggers:
            long_tasks.checkpoint()
            if db.execute('SELECT 1 FROM gloss_search_recipes LIMIT 1').fetchone():
                db.execute('INSERT OR IGNORE INTO grammar_usage_recipe_dirty SELECT id FROM gloss_search_recipes')
                db.execute('UPDATE grammar_usage_state SET epoch=randomblob(16) WHERE id=1')
        if 'grammar_usage_gloss_search_words_INSERT' in dropped_triggers:
            long_tasks.checkpoint()
            if db.execute('SELECT 1 FROM gloss_search_words LIMIT 1').fetchone():
                db.execute('INSERT OR IGNORE INTO grammar_usage_dirty SELECT DISTINCT kind,owner_id FROM gloss_search_words')
        for _, sql in triggers:
            long_tasks.checkpoint()
            db.execute(sql)
        for _, sql in indexes:
            long_tasks.checkpoint()
            db.execute(sql)
        save_validation.initialize(db, prior)
        db.execute('RELEASE search_bulk_bootstrap')
    except BaseException:
        if db.in_transaction:
            db.set_progress_handler(None, 0)
            db.execute('ROLLBACK TO search_bulk_bootstrap')
            db.execute('RELEASE search_bulk_bootstrap')
        raise
    finally:
        ACTIVE.reset(token)


def batches(rows, limit=2048, budget=2*1024**2):
    """Bound buffers by count and text size; an oversized row travels alone."""
    batch = []; size = 0
    for row in rows:
        cost = 128 + sum(64+4*len(v) for v in row if isinstance(v, str))
        if batch and (len(batch)>=limit or size+cost>budget):
            yield batch
            long_tasks.checkpoint()
            batch = []; size = 0
        batch.append(row); size += cost
    if batch:yield batch


def intern(db, prefix, texts):
    """Register one bounded vocabulary batch, returning normalized value IDs."""
    assert prefix in ('sentence_search', 'projection_search')
    unique = dict.fromkeys(corpus.normalize(text, True) for text in texts)
    if not unique:return {}
    table = prefix+'_values'; temp = prefix+'_bulk_values'
    db.execute(f'''CREATE TEMP TABLE IF NOT EXISTS {temp}(value TEXT PRIMARY KEY,
      folded TEXT, reversed_value TEXT, reversed_folded TEXT, nonblank INTEGER) WITHOUT ROWID''')
    db.execute('DELETE FROM temp.'+temp)
    def rows():
        for text in unique:
            folded = text.casefold()
            yield text, folded, text[::-1], folded[::-1], int(bool(text.strip()))
    db.executemany('INSERT INTO temp.'+temp+' VALUES(?,?,?,?,?)', rows())
    old = db.execute('SELECT COALESCE(max(id),0) FROM '+table).fetchone()[0]
    columns = 'value,folded,reversed_value,reversed_folded'
    if prefix=='projection_search':columns += ',nonblank'
    db.execute(f'INSERT OR IGNORE INTO {table}({columns}) SELECT {columns} FROM temp.{temp}')
    if not deferred(db, prefix) and db.execute('SELECT 1 FROM sqlite_master WHERE name=?',(prefix+'_fts',)).fetchone():
        db.execute(f'''INSERT INTO {prefix}_fts(rowid,value,folded)
          SELECT id,value,folded FROM {table} WHERE id>?''', (old,))
    return dict(db.execute(f'SELECT v.value,v.id FROM temp.{temp} t CROSS JOIN {table} v ON v.value=t.value'))


class Vocab:
    """Operation-local, byte-bounded vocabulary registrar.

    When the target dictionary starts empty and the bounded cache has not
    evicted, new values get sequential IDs directly without round-tripping
    through a temporary table. Once non-empty or evicted, unseen values are
    registered in bounded sets via intern().
    """
    def __init__(self, db, prefix, *, limit=327680, budget=80*1024**2):
        assert prefix in ('sentence_search', 'projection_search')
        self.db = db
        self.prefix = prefix
        self.table = prefix + '_values'
        self.limit = limit
        self.budget = budget
        self.known = {}
        self.bytes = 0
        self.cold = db.execute('SELECT 1 FROM ' + self.table + ' LIMIT 1').fetchone() is None
        self.next_id = 1 if self.cold else 0
        self.evicted = False
        self.pending = []
        self.pending_bytes = 0
        self.has_fts = bool(db.execute('SELECT 1 FROM sqlite_master WHERE name=?', (prefix + '_fts',)).fetchone())

    def _remember(self, text, vid):
        cost = 192 + 2 * len(text)
        if cost > 1024 * 1024:
            self.evicted = True
            return
        if text in self.known:
            return
        if self.known and (len(self.known) >= self.limit or self.bytes + cost > self.budget):
            self.flush()
            self.evicted = True
            target_len = self.limit // 2
            target_bytes = self.budget // 2
            for old in list(self.known):
                if len(self.known) <= target_len and self.bytes + cost <= target_bytes:
                    break
                del self.known[old]
                self.bytes -= 192 + 2 * len(old)
        self.known[text] = vid
        self.bytes += cost

    def flush(self):
        if not self.pending:
            return
        if self.prefix == 'projection_search':
            self.db.executemany(
                'INSERT INTO projection_search_values(id,value,folded,reversed_value,reversed_folded,nonblank) VALUES(?,?,?,?,?,?)',
                self.pending)
        else:
            self.db.executemany(
                'INSERT INTO sentence_search_values(id,value,folded,reversed_value,reversed_folded) VALUES(?,?,?,?,?)',
                self.pending)
        if self.has_fts and not deferred(self.db, self.prefix):
            self.db.executemany(
                f'INSERT INTO {self.prefix}_fts(rowid,value,folded) VALUES(?,?,?)',
                ((row[0], row[1], row[2]) for row in self.pending))
        self.pending.clear()
        self.pending_bytes = 0

    def get(self, norm):
        """Fast single-string lookup/allocation when in un-evicted cold mode; else None on miss."""
        vid = self.known.get(norm)
        if vid is not None:
            return vid
        if not self.cold or self.evicted:
            return None
        cost = 192 + 2 * len(norm)
        if cost > 1024 * 1024 or len(self.known) >= self.limit or self.bytes + cost > self.budget:
            self.flush()
            self.evicted = True
            return None
        vid = self.next_id
        self.next_id += 1
        folded = norm.casefold()
        if self.prefix == 'projection_search':
            self.pending.append((vid, norm, folded, norm[::-1], folded[::-1], int(bool(norm.strip()))))
        else:
            self.pending.append((vid, norm, folded, norm[::-1], folded[::-1]))
        self.pending_bytes += 128 + 8 * len(norm)
        self.known[norm] = vid
        self.bytes += cost
        if len(self.pending) >= 8192 or self.pending_bytes >= 8 * 1024**2:
            self.flush()
        return vid

    def resolve_many(self, norms):
        """Resolve an iterable of already-NFC-normalized strings to {norm: id}."""
        out = {}
        missing = []
        known = self.known
        direct = self.cold and not self.evicted
        for norm in norms:
            if norm in out:
                continue
            vid = known.get(norm)
            if vid is not None:
                out[norm] = vid
                continue
            if direct:
                vid = self.get(norm)
                if vid is not None:
                    out[norm] = vid
                    continue
                direct = False
            missing.append(norm)
        if missing:
            self.flush()
            for part in batches(((t,) for t in dict.fromkeys(missing)), limit=16384, budget=8*1024**2):
                found = intern(self.db, self.prefix, (r[0] for r in part))
                out.update(found)
                for text, vid in found.items():
                    self._remember(text, vid)
        return out
