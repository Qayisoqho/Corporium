"""Literal dictionary citations for explicitly linked sentence morphemes.

Citation punctuation belongs to the registered spelling, never to a guessed
affix class or a neighbouring surface separator. Ordinary unmarked queries keep
the existing segmented-form search. Only temporary hit relations are published.
"""
from collections import defaultdict
from contextlib import contextmanager
import json
import uuid

from corporium import corpus
from corporium import long_tasks
from corporium import record_sources
from corporium import segmentation


MARKERS = frozenset(segmentation.FORM_MARKERS + '.…＝')


def requested(field, query):
    return field == 'morpheme' and isinstance(query,str) and bool(MARKERS.intersection(corpus.plain(query)))


def matches(value, query, case, mode):
    value = corpus.normalize(corpus.plain(value), case)
    query = corpus.normalize(corpus.plain(query), case)
    return (value == query if mode == 'exact' else value.startswith(query) if mode == 'prefix'
            else value.endswith(query) if mode == 'suffix' else query in value)


class Citations:
    def __init__(self, db):
        self.db = db
        self.table = 'morpheme_citation_' + uuid.uuid4().hex
        self.targets = self.table + '_targets'
        self.owner = None
        self.words = {}

    def build(self, query, case, mode):
        db = self.db
        db.execute(f'CREATE TEMP TABLE {self.targets}(id TEXT PRIMARY KEY,language TEXT,form TEXT) WITHOUT ROWID')
        db.execute(f'''CREATE TEMP TABLE {self.table}(kind TEXT,owner_id TEXT,word INTEGER,
          unit_id TEXT,form TEXT,target_id TEXT,PRIMARY KEY(kind,owner_id,word,unit_id,target_id)) WITHOUT ROWID''')
        cursor = db.execute('SELECT id,language_id,form FROM morphemes')
        while batch := cursor.fetchmany(400):
            db.executemany(f'INSERT INTO {self.targets} VALUES(?,?,?)',
                          ((r['id'], r['language_id'], r['form']) for r in batch
                           if matches(r['form'], query, case, mode)))
            long_tasks.checkpoint()
        if not db.execute(f'SELECT 1 FROM {self.targets} LIMIT 1').fetchone():
            return
        # Ordinary corpus links need no sentence or dictionary document decoding.
        header = "LEFT JOIN sentence_text_rows s ON s.kind='corpus' AND s.owner_id=e.id" if record_sources.native(db) else ''
        language = "COALESCE(NULLIF(s.language_id,''),t.language_id)" if header else "COALESCE(NULLIF(json_extract(e.body,'$.language_id'),''),t.language_id)"
        source = f'''FROM {self.targets} d CROSS JOIN lexical_links l ON l.lexeme_id=d.id
          JOIN corpus_units u ON u.id=l.unit_id LEFT JOIN corpus_units p ON p.id=u.parent_id
          JOIN entries e ON e.id=u.entry_id JOIN texts t ON t.id=e.text_id {header}
          LEFT JOIN lexical_reviews r ON r.id=l.id LEFT JOIN component_links c ON c.id=l.id
          WHERE u.active=1 AND (p.id IS NULL OR p.active=1) AND r.id IS NULL AND d.language={language}'''
        db.execute(f'''INSERT OR IGNORE INTO {self.table}
          SELECT 'corpus',u.entry_id,COALESCE(p.position,u.position),u.id,d.form,d.id
          {source} AND c.id IS NULL''')
        # Component references additionally carry their own stale-snapshot proof.
        from corporium import component_links, dictionary_rows
        components = db.execute(f'''SELECT u.entry_id,COALESCE(p.position,u.position) word,
          u.id unit_id,d.form,d.id target_id,c.body {source} AND c.id IS NOT NULL''')
        while batch := components.fetchmany(100):
            targets = dictionary_rows.targets(db, [r['target_id'] for r in batch], prepare=False)
            db.executemany(f'INSERT OR IGNORE INTO {self.table} VALUES(?,?,?,?,?,?)',
                (('corpus', r['entry_id'], r['word'], r['unit_id'], r['form'], r['target_id'])
                 for r in batch if r['target_id'] in targets
                 and not component_links.review(targets[r['target_id']]['body'], json.loads(r['body']))))
            long_tasks.checkpoint()
        # Independent occurrences must retain a current, explicit word/unit ref;
        # a citation attached to the whole sentence cannot identify every word.
        owners = db.execute(f'''SELECT DISTINCT l.example_id FROM {self.targets} d
          CROSS JOIN independent_links l ON l.lexeme_id=d.id WHERE l.word_position IS NOT NULL''')
        from corporium import dictionary_layers, gloss_inheritance
        while batch := owners.fetchmany(100):
            ids = [r[0] for r in batch]
            rows = db.execute('SELECT id,language_id FROM dictionary_examples WHERE id IN (' + ','.join('?' for _ in ids) + ')', ids).fetchall()
            gloss_inheritance.prefetch(db, 'independent', ids)
            for row in record_sources.with_bodies(db, 'dictionary_examples', rows):
                rid = row['id']
                body = corpus.analyze(gloss_inheritance.load(db, 'independent', rid, row['body'], metadata=False))
                language = body.get('language_id') or row['language_id']
                resolver = dictionary_layers.Projection(db, body, 'independent', rid, language)
                values = []
                for pos, groups in resolver.links.items():
                    if not 0 <= pos < len(body['words']):
                        continue
                    word = body['words'][pos]
                    uid = word.get('annotation_id', '')
                    units = {m['key']: uid + ':m:' + str(i) for i, m in enumerate(word.get('morphemes', []))}
                    units['@word'] = uid
                    for key, links in groups.items():
                        if key not in units:
                            continue
                        for link in links:
                            target = resolver.targets.get(link['lexeme_id'])
                            if not target or target['target_kind'] != 'morpheme':
                                continue
                            if not matches(target['headword'], query, case, mode):
                                continue
                            _, stale = resolver.extract(target, link, 'entry_type')
                            if not stale:
                                values.append(('independent', rid, pos, units[key], target['headword'], target['id']))
                db.executemany(f'INSERT OR IGNORE INTO {self.table} VALUES(?,?,?,?,?,?)', values)
                long_tasks.checkpoint()

    def values(self, kind, owner, word):
        if self.owner != (kind, owner):
            self.owner = kind, owner
            self.words = defaultdict(list)
            for r in self.db.execute(f'SELECT word,form,unit_id FROM {self.table} WHERE kind=? AND owner_id=?', self.owner):
                value = (r['form'], r['unit_id'])
                if value not in self.words[r['word']]:
                    self.words[r['word']].append(value)
        return self.words.get(word, [])

    def positions(self, kind, owner):
        self.values(kind, owner, -1)
        return list(self.words)


@contextmanager
def prepare(db, query, case=False, mode='contains'):
    context = Citations(db)
    try:
        context.build(query, case, mode)
        yield context
    except BaseException:
        db.set_progress_handler(None, 0)
        raise
    finally:
        db.execute('DROP TABLE IF EXISTS temp.' + context.table)
        db.execute('DROP TABLE IF EXISTS temp.' + context.targets)
