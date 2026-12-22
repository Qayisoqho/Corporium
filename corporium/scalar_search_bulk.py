"""Cold scalar/form search: stream ordered native rows directly into postings."""
from collections import OrderedDict
from contextlib import closing

from corporium import corpus
from corporium import long_tasks
from corporium import record_sources
from corporium import search_bulk
from corporium import sentence_rows
from corporium import word_values

MIN_OWNERS = 2000
SCALAR_FIELDS = tuple(sorted(('ipa', 'translation', 'notes', 'language_notes', 'text_notes', 'original')))


def prepare(db, intern, *, forms=False):
    if not record_sources.native(db) or not word_values.enabled(db):
        return False
    relevant = "field='form'" if forms else "field NOT IN ('form','morpheme')"
    condition = "basic IN (1,2) AND kind<>'text'" if forms else 'basic IN (1,3)'
    d_condition = "d.basic IN (1,2) AND d.kind<>'text'" if forms else 'd.basic IN (1,3)'
    if db.execute('SELECT 1 FROM sentence_search_postings WHERE ' + relevant + ' LIMIT 1').fetchone():
        return False
    if not db.execute("SELECT 1 FROM sentence_search_dirty WHERE " + condition + " AND kind IN ('corpus','independent') LIMIT 1 OFFSET ?",
                      (MIN_OWNERS - 1,)).fetchone():
        return False
    malformed = ' OR '.join(
        f"((s.present&{1 << sentence_rows.FIELDS.index(name)})!=0 AND typeof(s.{name})!='text')"
        for name in SCALAR_FIELDS if name != 'original')
    if not forms and db.execute(
            'SELECT 1 FROM sentence_search_dirty d CROSS JOIN sentence_text_rows s '
            'ON s.kind=d.kind AND s.owner_id=d.owner_id WHERE ' + d_condition + ' AND (' + malformed + ') LIMIT 1').fetchone():
        return False
    if forms and db.execute(
            "SELECT 1 FROM corpus_units WHERE kind='word' AND active=1 GROUP BY entry_id,position HAVING count(*)>1 LIMIT 1").fetchone():
        return False

    vocab = search_bulk.Vocab(db, 'sentence_search')
    chunk = []
    misses = []
    plain = corpus.plain
    clean = corpus.clean
    normalize = corpus.normalize
    boundary = corpus.boundary_count
    vocab_get = vocab.get

    def flush():
        if not chunk:
            return
        vocab.flush()
        if misses:
            resolved = vocab.resolve_many(misses)
            rows = [(k, o, f, w, v if type(v) is int else resolved[v], u) for k, o, f, w, v, u in chunk]
            misses.clear()
        else:
            rows = chunk
        db.executemany('INSERT INTO sentence_search_postings VALUES(?,?,?,?,?,?)', rows)
        chunk.clear()
        long_tasks.checkpoint()

    if not forms:
        cols = ','.join('s.' + name for name in SCALAR_FIELDS)
        specs = tuple((name, 1 << sentence_rows.FIELDS.index(name), i + 3, name == 'original')
                      for i, name in enumerate(SCALAR_FIELDS))
        with closing(db.cursor()) as cur:
            cur.row_factory = None
            cursor = cur.execute(
                f"SELECT s.kind,s.owner_id,s.present,{cols} "
                f"FROM sentence_search_dirty d CROSS JOIN sentence_text_rows s ON s.kind=d.kind AND s.owner_id=d.owner_id "
                f"WHERE {d_condition} AND d.kind IN ('corpus','independent') ORDER BY d.kind,d.owner_id")
            for row in cursor:
                kind = row[0]
                owner = row[1]
                present = row[2]
                for name, bit, idx, is_orig in specs:
                    if not (present & bit):
                        continue
                    raw = row[idx]
                    if not raw:
                        continue
                    val = raw if is_orig else plain(raw)
                    if not val:
                        continue
                    norm = val if val.isascii() else normalize(val, True)
                    vid = vocab_get(norm)
                    if vid is None:
                        misses.append(norm)
                        chunk.append((kind, owner, name, -1, norm, None))
                    else:
                        chunk.append((kind, owner, name, -1, vid, None))
                if len(chunk) >= 16384 or len(misses) >= 8192:
                    flush()
        flush()
        vocab.flush()
    else:
        raw_cache = OrderedDict()
        raw_bytes = 0
        with closing(db.cursor()) as cur:
            cur.row_factory = None
            cursor = cur.execute(
                "SELECT w.kind,w.owner_id,w.position,w.form,"
                "CASE WHEN w.kind='corpus' THEN COALESCE(u.id,p.annotation_id) ELSE p.annotation_id END "
                "FROM sentence_search_dirty d CROSS JOIN sentence_word_rows w ON w.kind=d.kind AND w.owner_id=d.owner_id "
                "LEFT JOIN word_value_profiles p ON p.id=w.extra "
                "LEFT JOIN corpus_units u ON w.kind='corpus' AND u.entry_id=w.owner_id AND u.position=w.position AND u.active=1 AND u.kind='word' "
                f"WHERE {d_condition} ORDER BY d.kind,d.owner_id,w.position")
            for kind, owner, pos, raw, unit in cursor:
                if not raw:
                    continue
                norm = raw_cache.get(raw)
                if norm is None:
                    if boundary(raw):
                        norm = ''
                    else:
                        val = clean(raw)
                        norm = (val if val.isascii() else normalize(val, True)) if val else ''
                    cost = 192 + 2 * (len(raw) + len(norm))
                    if cost <= 1024 * 1024:
                        raw_cache[raw] = norm
                        raw_bytes += cost
                        while len(raw_cache) > 65536 or raw_bytes > 16 * 1024**2:
                            k_old, v_old = raw_cache.popitem(last=False)
                            raw_bytes -= 192 + 2 * (len(k_old) + len(v_old))
                if not norm:
                    continue
                vid = vocab_get(norm)
                if vid is None:
                    misses.append(norm)
                    chunk.append((kind, owner, 'form', pos, norm, unit))
                else:
                    chunk.append((kind, owner, 'form', pos, vid, unit))
                if len(chunk) >= 16384 or len(misses) >= 8192:
                    flush()
        flush()
        vocab.flush()

    db.execute(
        'INSERT OR IGNORE INTO sentence_search_owners SELECT s.kind,s.owner_id '
        'FROM sentence_search_dirty d CROSS JOIN sentence_text_rows s ON s.kind=d.kind AND s.owner_id=d.owner_id '
        'WHERE ' + d_condition)
    clear = 'CASE basic WHEN 1 THEN 3 ELSE 0 END' if forms else 'CASE basic WHEN 1 THEN 2 ELSE 0 END'
    db.execute("UPDATE sentence_search_dirty SET basic=" + clear + " WHERE " + condition + " AND kind IN ('corpus','independent')")
    db.execute('DELETE FROM sentence_search_dirty WHERE basic=0 AND morph=0')
    return True
