"""Compile bounded batches of unique native recipes directly into ready rows."""
from collections import OrderedDict

from corporium import corpus
from corporium import gloss_inheritance as gloss
from corporium import native_projection as projection
from corporium import search_bulk
from corporium import search_word_store as store
from corporium import word_values


class Compiler:
    def __init__(self, db):
        self.db = db
        self.reader = word_values.Values(db)
        self.vocab = search_bulk.Vocab(db, 'projection_search')
        self.cache = OrderedDict()
        self.cache_bytes = 0
        self.evicted = False
        self.node_digests = {}
        self.content_cache = {}
        self.cold = db.execute('SELECT 1 FROM gloss_search_recipes LIMIT 1').fetchone() is None
        self.next_id = 1 if self.cold else 0

    def _prime_digests(self, node_ids):
        missing = [nid for nid in node_ids if nid not in self.node_digests]
        if not missing:
            return
        if len(self.node_digests) > 65536:
            self.node_digests.clear()
            missing = list(node_ids)
        for start in range(0, len(missing), 400):
            batch = missing[start:start + 400]
            self.node_digests.update(
                self.db.execute('SELECT id,digest FROM word_value_nodes WHERE id IN (' +
                                ','.join('?' for _ in batch) + ')', batch))

    def _remember(self, identity, rid):
        if identity in self.cache:
            self.cache.move_to_end(identity)
            return
        cost = 256
        if self.cache and (len(self.cache) >= 98304 or self.cache_bytes + cost > 32 * 1024**2):
            self.evicted = True
            target = 49152
            while len(self.cache) > target:
                self.cache.popitem(last=False)
                self.cache_bytes -= cost
        self.cache[identity] = rid
        self.cache_bytes += cost

    def finish(self):
        self.vocab.flush()

    def register(self, items, *, keys=True):
        """Return canonical IDs; existing dirty recipes keep their refresh path."""
        if not items:
            return []
        from corporium import gloss_search_index as index
        db = self.db
        reader = self.reader
        normalize = corpus.normalize
        key_texts = index.key_texts
        store_digest = store.digest
        store_fields = store.FIELDS

        # Support both pre-expanded semantic rows (fast streaming path) and
        # profile-only rows (legacy/test callers).
        profile_only = [row['profile'] for row, _ in items if 'source_root' not in row]
        metadata = {}
        if profile_only:
            uniq_profiles = list(dict.fromkeys(profile_only))
            for start in range(0, len(uniq_profiles), 400):
                batch = uniq_profiles[start:start + 400]
                for r in db.execute(
                        'SELECT p.id,p.present,' + ','.join('p.' + name for name in word_values.FIELDS) +
                        ',p.source_id,p.analysis_id,p.order_id,s.digest,a.digest FROM word_value_profiles p '
                        'JOIN word_value_nodes s ON s.id=p.source_id JOIN word_value_nodes a ON a.id=p.analysis_id '
                        'WHERE p.id IN (' + ','.join('?' for _ in batch) + ')', batch):
                    metadata[r[0]] = tuple(r[1:])

        node_ids = set()
        for row, _ in items:
            if 'source_root' in row:
                node_ids.add(row['source_root'])
                node_ids.add(row['analysis_root'])
        if node_ids:
            self._prime_digests(node_ids)

        digests = self.node_digests
        content_cache = self.content_cache
        if len(content_cache) > 98304:
            content_cache.clear()
        unique = {}
        identities = []
        cache = self.cache
        for row, bindings in items:
            form = row['form']
            gloss_text = row['gloss']
            if 'source_root' in row:
                source = (row['present'], row['form_kind'], row['gloss_kind'],
                          row['punctuation'], row['punctuation_form'],
                          row['source_root'], row['analysis_root'])
                ckey = (form, gloss_text, source)
                content = content_cache.get(ckey)
                if content is None:
                    semantic = (*source[:5], digests[source[5]], digests[source[6]])
                    content = store_digest((form, gloss_text, semantic))
                    content_cache[ckey] = content
            else:
                meta = metadata[row['profile']]
                source = (meta[0] & ~3, *meta[3:7], meta[7], meta[8])
                semantic = word_values.Values._semantic(meta)
                content = store_digest((form, gloss_text, semantic))
            if bindings:
                btuple = tuple(tuple(b[f] for f in store_fields) for b in bindings)
            else:
                btuple = ()
            identity = store_digest((content, btuple))
            identities.append(identity)
            if identity not in cache and identity not in unique:
                unique[identity] = (form, gloss_text, source, bindings, content)

        known = {}
        if unique:
            if not (self.cold and not self.evicted):
                ulist = list(unique)
                for start in range(0, len(ulist), 400):
                    batch = ulist[start:start + 400]
                    known.update(db.execute(
                        'SELECT identity,id FROM gloss_search_recipes WHERE identity IN (' +
                        ','.join('?' for _ in batch) + ')', batch))
                if len(known) < len(unique):
                    self.next_id = db.execute('SELECT COALESCE(max(id),0)+1 FROM gloss_search_recipes').fetchone()[0]

            write_keys = keys or not index.key_queue(db)
            recipes = []
            inputs = []
            bound = []
            deps = []
            key_rows = []
            pending_keys = []
            outputs = []
            for identity, (form, gloss_text, source, bindings, content) in unique.items():
                if identity in known:
                    continue
                rid = self.next_id
                self.next_id += 1
                known[identity] = rid
                output = {'form': form, 'gloss': gloss_text}
                mode = 0
                revision = 'native:' + content
                if bindings and not gloss.current_bindings(bindings):
                    # Only genuinely stale effective words need their nested trees.
                    word = reader.value(source[-2])
                    word.update(reader.value(source[-1]))
                    for i, name in enumerate(word_values.FIELDS[2:], 2):
                        if source[0] & (1 << i):
                            value = source[i - 1]
                            word[name] = bool(value) if name == 'punctuation' and value is not None else value
                    word.pop('annotation_id', None)
                    word.pop('unit_id', None)
                    word.update(form=form, gloss=gloss_text)
                    fingerprint = gloss.source_hash(word)
                    active = [b for b in bindings if b['source_hash'] is None or b['source_hash'] == fingerprint]
                    meanings = {b['meaning_id']: dict(gloss=b['meaning_gloss'], revision=b['meaning_revision']) for b in bindings}
                    output = index.render(index.recipe(word, active), meanings)
                    if output != word:
                        mode = 1
                        revision = 'rendered:' + store_digest(output)
                        outputs.append((rid, output))
                recipes.append((rid, identity, content, form, gloss_text, output['form'], output['gloss'], mode, 1, revision, 0))
                inputs.append((rid, *source))
                if bindings:
                    bound.extend((rid, i, *(b[f] for f in store_fields)) for i, b in enumerate(bindings))
                    deps.extend((mid, rid) for mid in {b['meaning_id'] for b in bindings})
                if write_keys:
                    for field, text in key_texts(output):
                        norm = text if text.isascii() else normalize(text, True)
                        key_rows.append((rid, field, norm))
                else:
                    pending_keys.append((rid,))

            if recipes:
                db.executemany('INSERT INTO gloss_search_recipes VALUES(?,?,?,?,?,?,?,?,?,?,?)', recipes)
                db.executemany('INSERT INTO gloss_search_inputs VALUES(?,?,?,?,?,?,?,?)', inputs)
            if bound:
                db.executemany('INSERT INTO gloss_search_bindings VALUES(?,?,?,?,?,?,?,?,?,?,?)', bound)
            if deps:
                db.executemany('INSERT INTO gloss_search_dependencies VALUES(?,?)', deps)
            for rid, output in outputs:
                projection.write(db, 'gloss_search_output_values', rid, output)
            if pending_keys:
                db.executemany('INSERT OR IGNORE INTO gloss_search_key_pending VALUES(?)', pending_keys)
            if key_rows:
                vocab = self.vocab
                vmap = vocab.resolve_many(r[2] for r in key_rows)
                vocab.flush()
                db.executemany('INSERT OR IGNORE INTO gloss_search_keys VALUES(?,?,?)',
                               ((rid, field, vmap[text]) for rid, field, text in key_rows))

        result = [cache[identity] if identity in cache else known[identity] for identity in identities]
        for identity, rid in zip(identities, result):
            self._remember(identity, rid)
        return result
