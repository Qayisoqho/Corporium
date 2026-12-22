"""Analyze each distinct effective recipe, then publish all morpheme positions."""
from contextlib import closing
from corporium import corpus
from corporium import gloss_search_index
from corporium import independent_annotations
from corporium import long_tasks
from corporium import native_projection
from corporium import record_sources
from corporium import search_bulk
from corporium import word_values

MIN_OWNERS = 2000


def prepare(db):
    if not record_sources.native(db) or not word_values.enabled(db) or not independent_annotations.enabled(db):
        return False
    if db.execute("SELECT 1 FROM sentence_search_postings WHERE field='morpheme' LIMIT 1").fetchone():
        return False
    if not db.execute('SELECT 1 FROM sentence_search_dirty WHERE morph=1 LIMIT 1 OFFSET ?', (MIN_OWNERS - 1,)).fetchone():
        return False
    for name in ('owners', 'terms'):
        db.execute('DROP TABLE IF EXISTS temp.morph_bulk_' + name)
    try:
        db.execute('CREATE TEMP TABLE morph_bulk_owners(kind TEXT,id TEXT,PRIMARY KEY(kind,id)) WITHOUT ROWID')
        db.execute('''INSERT INTO temp.morph_bulk_owners SELECT d.kind,d.owner_id FROM sentence_search_dirty d
          JOIN sentence_text_rows s ON s.kind=d.kind AND s.owner_id=d.owner_id
          WHERE d.morph=1 AND d.kind IN ('corpus','independent')''')
        # Frozen/overridden slots and irregular identities keep the original path.
        db.execute('''DELETE FROM temp.morph_bulk_owners AS o WHERE
          (kind='independent' AND (EXISTS(SELECT 1 FROM independent_word_overrides v WHERE v.example_id=o.id)
          OR EXISTS(SELECT 1 FROM independent_frozen_values v WHERE v.owner_id=o.id)))
          OR (kind='corpus' AND EXISTS(SELECT 1 FROM corpus_units u WHERE u.entry_id=o.id AND u.active=1
            AND u.kind='word' GROUP BY u.position HAVING count(*)>1))''')
        gloss_search_index.refresh(db, owner_table='morph_bulk_owners', keys=False)
        db.execute('CREATE TEMP TABLE morph_bulk_terms(recipe INTEGER,value_id INTEGER,PRIMARY KEY(recipe,value_id)) WITHOUT ROWID')
        reader = word_values.Values(db)
        analysis = corpus.WordAnalysisCache(limit=16 * 1024**2, items=8192)
        vocab = search_bulk.Vocab(db, 'sentence_search')
        # Deduplicate morphology outputs by native analysis inputs (source_root +
        # form + gloss + punctuation) so identical inputs sharing different
        # derived analysis_root trees are analyzed once.
        morph_cache = {}
        boundary = corpus.boundary_count
        normalize = corpus.normalize
        analyze = corpus.analyze
        punct_bit = 1 << word_values.FIELDS.index('punctuation')
        punct_form_bit = 1 << word_values.FIELDS.index('punctuation_form')

        with closing(db.cursor()) as cur:
          cur.row_factory = None
          cursor = cur.execute('''SELECT r.id,r.source_form,r.source_gloss,r.output_mode,
              i.present,i.punctuation,i.punctuation_form,i.source_root
            FROM gloss_search_recipes r LEFT JOIN gloss_search_inputs i ON i.recipe=r.id WHERE r.id IN
            (SELECT w.recipe_id FROM temp.morph_bulk_owners o CROSS JOIN gloss_search_words w ON w.kind=o.kind AND w.owner_id=o.id)
            ORDER BY r.id''')
          for batch in search_bulk.batches(cursor, limit=1024, budget=4 * 1024**2):
            changed = native_projection.read_many(db, 'gloss_search_output_values', [r[0] for r in batch if r[3]])
            legacy = native_projection.read_many(db, 'gloss_search_input_values', [r[0] for r in batch if r[4] is None and not r[3]])
            terms = []
            for rid, src_form, src_gloss, out_mode, present, punct, punct_form, src_root in batch:
                if out_mode:
                    word = changed[rid]
                    if boundary(word['form']):
                        continue
                    one = analyze({'ipa': '', 'translation': '', 'words': [word]}, cache=analysis)
                    forms = tuple(dict.fromkeys(
                        u['form'] if u['form'].isascii() else normalize(u['form'], True)
                        for u in one['words'][0]['morphemes'] if u['form']))
                elif present is None:
                    word = legacy[rid]
                    if boundary(word['form']):
                        continue
                    one = analyze({'ipa': '', 'translation': '', 'words': [word]}, cache=analysis)
                    forms = tuple(dict.fromkeys(
                        u['form'] if u['form'].isascii() else normalize(u['form'], True)
                        for u in one['words'][0]['morphemes'] if u['form']))
                else:
                    if boundary(src_form):
                        continue
                    has_p = bool(present & punct_bit)
                    has_pf = bool(present & punct_form_bit)
                    mkey = (src_form, src_gloss, has_p, punct if has_p else None, has_pf, punct_form if has_pf else None, src_root)
                    forms = morph_cache.get(mkey)
                    if forms is None:
                        # WordAnalysisCache.inputs reads only source_root fields and
                        # punctuation scalars; analysis_root holds derived values only.
                        tmpl = reader._template(src_root)[0]
                        word = reader.value(src_root) if tmpl else {}
                        if has_p:
                            word['punctuation'] = bool(punct) if punct is not None else None
                        if has_pf:
                            word['punctuation_form'] = punct_form
                        word['form'] = src_form
                        word['gloss'] = src_gloss
                        one = analyze({'ipa': '', 'translation': '', 'words': [word]}, cache=analysis)
                        forms = tuple(dict.fromkeys(
                            u['form'] if u['form'].isascii() else normalize(u['form'], True)
                            for u in one['words'][0]['morphemes'] if u['form']))
                        if len(morph_cache) >= 65536:
                            morph_cache.clear()
                        morph_cache[mkey] = forms
                for text in forms:
                    terms.append((rid, text))
            if terms:
                ids = vocab.resolve_many(r[1] for r in terms)
                vocab.flush()
                db.executemany('INSERT OR IGNORE INTO temp.morph_bulk_terms VALUES(?,?)',
                               ((rid, ids[text]) for rid, text in terms))
            long_tasks.checkpoint()
        vocab.flush()
        # Scanning morph_bulk_owners (PK kind,id) -> gloss_search_words (PK kind,owner_id,word)
        # -> morph_bulk_terms (PK recipe,value_id) naturally emits exact PK order.
        db.execute('''INSERT INTO sentence_search_postings SELECT o.kind,o.id,'morpheme',w.word,t.value_id,w.unit_id
          FROM temp.morph_bulk_owners o CROSS JOIN gloss_search_words w ON w.kind=o.kind AND w.owner_id=o.id
          CROSS JOIN temp.morph_bulk_terms t ON t.recipe=w.recipe_id''')
        db.execute('INSERT OR IGNORE INTO sentence_search_owners SELECT kind,id FROM temp.morph_bulk_owners')
        db.execute('UPDATE sentence_search_dirty SET morph=0 WHERE (kind,owner_id) IN (SELECT kind,id FROM temp.morph_bulk_owners)')
        db.execute('DELETE FROM sentence_search_dirty WHERE basic=0 AND morph=0')
        return True
    finally:
        for name in ('terms', 'owners'):
            db.execute('DROP TABLE IF EXISTS temp.morph_bulk_' + name)
