"""Compile distinct native semantic inputs in ordered chunks and publish occurrences.

Only operation-local integers and bounded caches are held in memory. The canonical
recipe compiler supplies persistent identities, full inputs, bindings, dependencies
and ready keys. Overrides, frozen independent slots and irregular identities retain
the complete incremental reader.
"""
from collections import defaultdict
from contextlib import closing
from itertools import groupby
from operator import itemgetter

from corporium import long_tasks
from corporium import record_sources
from corporium import search_bulk
from corporium import search_recipe_bulk
from corporium import search_word_store
from corporium import word_values

MIN_OWNERS = 1000
CHUNK_OWNERS = 4000
CELL_CACHE_LIMIT = 98304
CELL_CACHE_BYTES = 64 * 1024**2
BINDING_FIELDS = (*search_word_store.FIELDS, 'meaning_gloss', 'meaning_revision')
NAMES = ('owners', 'retired')


def prepare(db, scope, values, *, keys=True):
    if not record_sources.native(db) or not word_values.enabled(db):
        return False
    if not db.execute('SELECT 1 FROM gloss_search_dirty d WHERE 1=1' + scope + ' LIMIT 1 OFFSET ?',
                      (MIN_OWNERS - 1,)).fetchone():
        return False
    saved = []
    try:
        for schema, kib in (('main', 262144), ('temp', 131072)):
            previous = db.execute('PRAGMA ' + schema + '.cache_size').fetchone()[0]
            size = -previous if previous < 0 else previous * db.execute('PRAGMA ' + schema + '.page_size').fetchone()[0] / 1024
            if size < kib:
                db.execute('PRAGMA ' + schema + '.cache_size=-' + str(kib))
                saved.append((schema, previous))
        with search_bulk.bootstrap(db, 'gloss'):
            _prepare(db, scope, values, keys=keys)
    finally:
        for schema, previous in reversed(saved):
            db.execute('PRAGMA ' + schema + '.cache_size=' + str(previous))
    return True


def _prepare(db, scope, values, *, keys=True):
    from corporium import gloss_search_index as index
    from corporium import independent_annotations

    for name in NAMES:
        db.execute('DROP TABLE IF EXISTS temp.gloss_bulk_' + name)
    try:
        db.execute('CREATE TEMP TABLE gloss_bulk_owners(n INTEGER PRIMARY KEY,kind TEXT,id TEXT,UNIQUE(kind,id))')
        # Ordering owners by (kind, id) here makes every streamed cell chunk
        # strictly monotonic in gloss_search_words's PRIMARY KEY(kind,owner_id,word),
        # eliminating the million-row temporary ORDER BY sort on publication.
        db.execute('''INSERT INTO temp.gloss_bulk_owners(kind,id)
          SELECT d.kind,d.owner_id FROM gloss_search_dirty d
          WHERE 1=1''' + scope + ''' AND (
            (d.kind='corpus' AND EXISTS(SELECT 1 FROM entries e WHERE e.id=d.owner_id))
            OR (d.kind='independent' AND EXISTS(SELECT 1 FROM dictionary_examples e WHERE e.id=d.owner_id)))
          ORDER BY d.kind,d.owner_id''')
        if independent_annotations.enabled(db):
            db.execute('''DELETE FROM temp.gloss_bulk_owners AS o WHERE kind='independent' AND (
              EXISTS(SELECT 1 FROM independent_word_overrides v WHERE v.example_id=o.id)
              OR EXISTS(SELECT 1 FROM independent_frozen_values v WHERE v.owner_id=o.id))''')
        else:
            db.execute("DELETE FROM temp.gloss_bulk_owners WHERE kind='independent'")

        bounds = db.execute('SELECT min(n),max(n) FROM temp.gloss_bulk_owners').fetchone()
        if not bounds or bounds[0] is None:
            return

        cold_words = db.execute('SELECT 1 FROM gloss_search_words LIMIT 1').fetchone() is None
        previous = (not cold_words and db.execute(
            '''SELECT 1 FROM temp.gloss_bulk_owners o CROSS JOIN gloss_search_words w
               ON w.kind=o.kind AND w.owner_id=o.id LIMIT 1''').fetchone() is not None)
        if previous:
            db.execute('CREATE TEMP TABLE gloss_bulk_retired(id INTEGER PRIMARY KEY)')
            db.execute('''INSERT OR IGNORE INTO temp.gloss_bulk_retired SELECT w.recipe_id
              FROM temp.gloss_bulk_owners o CROSS JOIN gloss_search_words w ON w.kind=o.kind AND w.owner_id=o.id''')

        compiler = search_recipe_bulk.Compiler(db)
        cell_cache = {}
        cell_cache_bytes = 0
        cell_cache_get = cell_cache.get
        invalid_owners = []

        binding_cols = ','.join('b.' + field for field in search_word_store.FIELDS) + ',m.gloss,m.revision'
        binding_sql = (
            f'SELECT o.n,b.word_id,{binding_cols} FROM temp.gloss_bulk_owners o '
            'CROSS JOIN gloss_bindings b ON b.owner_kind=o.kind AND b.owner_id=o.id '
            'JOIN gloss_meanings m ON m.id=b.meaning_id '
            'WHERE o.n>=? AND o.n<=? ORDER BY o.n,b.word_id,b.unit_key,b.id')
        cell_sql = (
            "SELECT o.n,o.kind,o.id,w.position,w.form,w.gloss,"
            "COALESCE(u.id,p.annotation_id),"
            "CASE o.kind WHEN 'corpus' THEN u.id ELSE p.annotation_id END,"
            "p.present&~3,p.form_kind,p.gloss_kind,p.punctuation,p.punctuation_form,"
            "p.source_id,p.analysis_id,"
            "p.id IS NULL OR typeof(p.present)<>'integer' OR typeof(w.form)<>'text' "
            "OR typeof(w.gloss)<>'text' OR typeof(w.position)<>'integer' "
            "FROM temp.gloss_bulk_owners o CROSS JOIN sentence_word_rows w ON w.kind=o.kind AND w.owner_id=o.id "
            "LEFT JOIN word_value_profiles p ON p.id=w.extra "
            "LEFT JOIN corpus_units u ON o.kind='corpus' AND u.entry_id=o.id AND u.position=w.position "
            "AND u.kind='word' AND u.active=1 "
            "WHERE o.n>=? AND o.n<=? ORDER BY o.n,w.position")

        lo, max_n = bounds[0], bounds[1]
        with closing(db.cursor()) as cur:
          cur.row_factory = None
          while lo <= max_n:
            hi = min(max_n, lo + CHUNK_OWNERS - 1)
            chunk_bindings = defaultdict(list)
            for row in cur.execute(binding_sql, (lo, hi)):
                chunk_bindings[(row[0], row[1])].append(row[2:])
            if chunk_bindings:
                chunk_bindings = {k: tuple(v) for k, v in chunk_bindings.items()}

            existing_slots = None
            owner_meta = None
            if previous:
                owner_meta = {r[0]: (r[1], r[2]) for r in cur.execute(
                    'SELECT n,kind,id FROM temp.gloss_bulk_owners WHERE n>=? AND n<=?', (lo, hi))}
                existing_slots = defaultdict(set)
                for on, word_pos in cur.execute(
                        'SELECT o.n,w.word FROM temp.gloss_bulk_owners o CROSS JOIN gloss_search_words w '
                        'ON w.kind=o.kind AND w.owner_id=o.id WHERE o.n>=? AND o.n<=?', (lo, hi)):
                    existing_slots[on].add(word_pos)

            out_words = []
            out_append = out_words.append
            miss_positions = []
            chunk_requests = []
            chunk_req_keys = []
            chunk_req_index = {}
            chunk_invalid = set()
            seen_positions = defaultdict(set) if previous else None
            cb_get = chunk_bindings.get if chunk_bindings else None

            for owner_n, group in groupby(cur.execute(cell_sql, (lo, hi)), itemgetter(0)):
                start_words = len(out_words)
                start_misses = len(miss_positions)
                start_reqs = len(chunk_requests)
                prev_pos = None
                seen_units = None
                pos_set = seen_positions[owner_n] if seen_positions is not None else None
                bad = False
                for r in group:
                    if r[15]:
                        bad = True
                        break
                    pos = r[3]
                    if pos == prev_pos:
                        bad = True
                        break
                    prev_pos = pos
                    kind = r[1]
                    unit = r[6]
                    if kind == 'independent':
                        if seen_units is None:
                            seen_units = {unit}
                        elif unit in seen_units:
                            bad = True
                            break
                        else:
                            seen_units.add(unit)
                    if pos_set is not None:
                        pos_set.add(pos)
                    form = r[4]
                    gloss_text = r[5]
                    brows = cb_get((owner_n, r[7]), ()) if cb_get is not None else ()
                    ckey = (form, gloss_text, r[8], r[9], r[10], r[11], r[12], r[13], r[14], brows)
                    saved = cell_cache_get(ckey)
                    if saved is not None:
                        out_append((kind, r[2], pos, saved[0], unit))
                    else:
                        idx = chunk_req_index.get(ckey)
                        if idx is None:
                            idx = len(chunk_requests)
                            chunk_req_index[ckey] = idx
                            chunk_req_keys.append(ckey)
                            row_dict = {
                                'form': form, 'gloss': gloss_text,
                                'present': r[8], 'form_kind': r[9], 'gloss_kind': r[10],
                                'punctuation': r[11], 'punctuation_form': r[12],
                                'source_root': r[13], 'analysis_root': r[14],
                            }
                            bdicts = [dict(zip(BINDING_FIELDS, b)) for b in brows] if brows else ()
                            chunk_requests.append((row_dict, bdicts))
                        miss_positions.append((len(out_words), idx))
                        out_append((kind, r[2], pos, 0, unit))
                if bad:
                    del out_words[start_words:]
                    del miss_positions[start_misses:]
                    for dropped_key in chunk_req_keys[start_reqs:]:
                        chunk_req_index.pop(dropped_key, None)
                    del chunk_req_keys[start_reqs:]
                    del chunk_requests[start_reqs:]
                    if pos_set is not None:
                        pos_set.clear()
                    invalid_owners.append(owner_n)
                    chunk_invalid.add(owner_n)

            if chunk_requests:
                rids = compiler.register(chunk_requests, keys=keys)
                for ckey, rid in zip(chunk_req_keys, rids):
                    cost = 320 + 2 * (len(ckey[0]) + len(ckey[1])) + (512 * len(ckey[9]) if ckey[9] else 0)
                    if cost <= 1024 * 1024 and ckey not in cell_cache:
                        cell_cache[ckey] = (rid, cost)
                        cell_cache_bytes += cost
                if len(cell_cache) > CELL_CACHE_LIMIT or cell_cache_bytes > CELL_CACHE_BYTES:
                    target_len = CELL_CACHE_LIMIT // 2
                    target_bytes = CELL_CACHE_BYTES // 2
                    for old_key in list(cell_cache):
                        if len(cell_cache) <= target_len and cell_cache_bytes <= target_bytes:
                            break
                        cell_cache_bytes -= cell_cache.pop(old_key)[1]
                for out_idx, req_idx in miss_positions:
                    k, oid, p, _, u = out_words[out_idx]
                    out_words[out_idx] = (k, oid, p, rids[req_idx], u)

            if out_words:
                if previous:
                    db.executemany(
                        '''INSERT INTO gloss_search_words VALUES(?,?,?,?,?)
                           ON CONFLICT(kind,owner_id,word) DO UPDATE SET recipe_id=excluded.recipe_id,unit_id=excluded.unit_id
                           WHERE recipe_id IS NOT excluded.recipe_id OR unit_id IS NOT excluded.unit_id''',
                        out_words)
                else:
                    db.executemany('INSERT INTO gloss_search_words VALUES(?,?,?,?,?)', out_words)

            if previous and existing_slots:
                deletes = []
                for on, old_set in existing_slots.items():
                    if on in chunk_invalid:
                        continue
                    removed = old_set - seen_positions.get(on, set())
                    if removed:
                        okind, oid = owner_meta[on]
                        for word_pos in removed:
                            deletes.append((okind, oid, word_pos))
                if deletes:
                    db.executemany('DELETE FROM gloss_search_words WHERE kind=? AND owner_id=? AND word=?', deletes)

            long_tasks.checkpoint()
            lo = hi + 1

        compiler.finish()
        if invalid_owners:
            db.executemany('DELETE FROM temp.gloss_bulk_owners WHERE n=?', ((n,) for n in invalid_owners))
        db.execute('INSERT OR IGNORE INTO gloss_search_owners SELECT kind,id FROM temp.gloss_bulk_owners')
        db.execute('DELETE FROM gloss_search_dirty WHERE (kind,owner_id) IN (SELECT kind,id FROM temp.gloss_bulk_owners)')
        if previous:
            index.retire(db, values, (r[0] for r in db.execute(
                '''SELECT id FROM temp.gloss_bulk_retired t
                   WHERE NOT EXISTS(SELECT 1 FROM gloss_search_words w WHERE w.recipe_id=t.id)''')))
    finally:
        for name in NAMES:
            db.execute('DROP TABLE IF EXISTS temp.gloss_bulk_' + name)
