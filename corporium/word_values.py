"""Typed, shared word properties and analysis outputs.

Occurrence identities live in profile columns. Nested input values and derived
analysis values have separate immutable roots. Equal arrays share value rows.
The public sentence dictionaries are assembled only for their existing callers.
"""
from collections import OrderedDict
from copy import deepcopy
from hashlib import sha256
import json

from corporium import dictionary_rows
from corporium import record_sources


FIELDS = ('annotation_id', 'unit_id', 'form_kind', 'gloss_kind', 'punctuation', 'punctuation_form')
DERIVED = frozenset(('segments', 'morphemes', 'unit_type', 'boundary_count', 'gloss_relations',
                     'group_reviews', 'infix_ambiguous', 'analysis_form', 'morph_colors',
                     'dictionary_linked', 'linked_lexeme', 'extra_layers'))
TABLES = ('word_value_nodes', 'word_value_edges', 'word_value_profiles', 'word_value_state')


def _copy(value):
    """Clone only containers in typed, acyclic values; scalars are immutable."""
    kind=type(value)
    if kind is dict:
        result=value.copy()
        for key,item in value.items():
            item_kind=type(item)
            if item_kind is dict or item_kind is list:result[key]=_copy(item)
        return result
    if kind is list:
        result=value.copy()
        for index,item in enumerate(value):
            item_kind=type(item)
            if item_kind is dict or item_kind is list:result[index]=_copy(item)
        return result
    return value


class Reference(int):
    """Carry one operation's typed reader through existing cached slot readers."""
    def __new__(cls, profile, reader, *, semantic=False, _current=False):
        value = super().__new__(cls, profile)
        value.reader = reader
        value.fingerprint, value.length = reader.identity(profile,_current=_current)
        if semantic:value.semantic = reader.semantic_identity(profile,_current=True)
        return value

    def __len__(self):
        return self.length

    def __hash__(self):
        return hash(self.fingerprint)

    def __eq__(self, other):
        return isinstance(other, Reference) and self.fingerprint == other.fingerprint

    def __ne__(self, other):
        return not self==other

    def __deepcopy__(self, memo):
        return self


def enabled(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='word_value_profiles'").fetchone() is not None


def create(db):
    record_sources.schema_sql(db, '''
      CREATE TABLE word_value_nodes(id INTEGER PRIMARY KEY,digest BLOB NOT NULL UNIQUE,
        value_type TEXT NOT NULL,value BLOB);
      CREATE TABLE word_value_edges(parent_id INTEGER NOT NULL,ordinal INTEGER NOT NULL,slot BLOB,
        value_id INTEGER NOT NULL,PRIMARY KEY(parent_id,ordinal),
        FOREIGN KEY(parent_id) REFERENCES word_value_nodes(id) ON DELETE CASCADE,
        FOREIGN KEY(value_id) REFERENCES word_value_nodes(id)) WITHOUT ROWID;
      CREATE INDEX word_value_parent_slot ON word_value_edges(parent_id,slot);
      CREATE INDEX word_value_child ON word_value_edges(value_id,parent_id);
      CREATE TABLE word_value_profiles(id INTEGER PRIMARY KEY,digest BLOB NOT NULL UNIQUE,present INTEGER NOT NULL,size INTEGER NOT NULL,
        annotation_id TEXT,unit_id TEXT,form_kind TEXT,gloss_kind TEXT,punctuation INTEGER,punctuation_form TEXT,
        source_id INTEGER NOT NULL REFERENCES word_value_nodes(id),
        analysis_id INTEGER NOT NULL REFERENCES word_value_nodes(id),
        order_id INTEGER NOT NULL REFERENCES word_value_nodes(id),
        search_id INTEGER NOT NULL REFERENCES word_value_nodes(id));
      CREATE INDEX word_value_annotation ON word_value_profiles(annotation_id) WHERE annotation_id IS NOT NULL;
      CREATE INDEX word_value_unit ON word_value_profiles(unit_id) WHERE unit_id IS NOT NULL;
      CREATE INDEX word_value_source ON word_value_profiles(source_id);
      CREATE INDEX word_value_analysis ON word_value_profiles(analysis_id);
      CREATE INDEX word_value_order ON word_value_profiles(order_id);
      CREATE INDEX word_value_search ON word_value_profiles(search_id);
      CREATE INDEX word_value_scalar ON word_value_nodes(value,value_type) WHERE value IS NOT NULL;
      CREATE TABLE word_value_state(id INTEGER PRIMARY KEY CHECK(id=1),epoch BLOB NOT NULL);
      INSERT INTO word_value_state VALUES(1,randomblob(16));
    ''')
    install(db)


def install(db):
    if not enabled(db):return
    for table, events in (('word_value_profiles',('INSERT','UPDATE','DELETE')),
                          ('word_value_nodes',('UPDATE','DELETE')),('word_value_edges',('UPDATE','DELETE'))):
        for event in events:
            db.execute(f'CREATE TRIGGER IF NOT EXISTS word_values_{table}_{event} AFTER {event} ON {table} '
                       'BEGIN UPDATE word_value_state SET epoch=randomblob(16) WHERE id=1; END')
    for table in ('word_value_nodes','word_value_edges','word_value_profiles'):
        db.execute(f"CREATE TRIGGER IF NOT EXISTS word_values_immutable_{table} BEFORE UPDATE ON {table} "
                   "BEGIN SELECT RAISE(ABORT,'shared word values are immutable'); END")
    for event,ref in (('INSERT','NEW'),('DELETE','OLD')):
        db.execute(f'''CREATE TRIGGER IF NOT EXISTS word_values_sealed_{event} BEFORE {event} ON word_value_edges
          WHEN EXISTS(SELECT 1 FROM word_value_edges WHERE value_id={ref}.parent_id)
            OR EXISTS(SELECT 1 FROM word_value_profiles WHERE source_id={ref}.parent_id
                      OR analysis_id={ref}.parent_id OR order_id={ref}.parent_id OR search_id={ref}.parent_id)
          BEGIN SELECT RAISE(ABORT,'shared word containers are immutable'); END''')
    columns={row[1]:row[2] for row in db.execute('PRAGMA table_info(sentence_word_rows)')}
    if columns.get('extra')=='INTEGER':
        for event in ('INSERT','UPDATE OF extra'):
            db.execute(f'''CREATE TRIGGER IF NOT EXISTS word_values_source_{event.split()[0]} BEFORE {event} ON sentence_word_rows
              WHEN typeof(NEW.extra)<>'integer' OR NOT EXISTS(SELECT 1 FROM word_value_profiles WHERE id=NEW.extra)
              BEGIN SELECT RAISE(ABORT,'word properties require a typed profile'); END''')


def drop_triggers(db):
    for name, in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name GLOB 'word_values_*'").fetchall():
        db.execute('DROP TRIGGER "'+name.replace('"','""')+'"')


class Values:
    """Operation-local caches cannot outlive a rollback or retain a whole project."""
    def __init__(self, db):
        self.db = db
        self.nodes = OrderedDict()
        self.profiles = OrderedDict()
        self.metadata = OrderedDict()
        self.written = OrderedDict()
        self.identities = OrderedDict()
        self.semantics = OrderedDict()
        self.batch_nodes = {}
        self.bytes = 0
        self.changes = db.total_changes
        row=db.execute('SELECT epoch FROM word_value_state WHERE id=1').fetchone()
        self.epoch=row[0]
        self.write_epoch=self.epoch

    def changed(self):
        epoch=self.db.execute('SELECT epoch FROM word_value_state WHERE id=1').fetchone()[0]
        if self.epoch!=epoch:
            self.nodes.clear()
            self.profiles.clear()
            self.metadata.clear()
            self.identities.clear()
            self.semantics.clear()
            self.written.clear()
            self.batch_nodes.clear()
            self.bytes = 0
            self.epoch=epoch

    def remember(self, cache, key, value, *, size=None):
        cost = 96 + (len(repr(value))*4 if size is None else size)
        if cost > 1024**2:
            return value
        previous=cache.pop(key,None)
        if previous is not None:self.bytes-=previous[1]
        while cache and (len(cache) >= 1024 or self.bytes + cost > 8 * 1024**2):
            _, old = cache.popitem(last=False)
            self.bytes -= old[1]
        if self.bytes + cost <= 8 * 1024**2:
            cache[key] = (value, cost)
            self.bytes += cost
        return value

    def _node(self, value):
        if isinstance(value, dict):
            kind, scalar = 'object', None
        elif isinstance(value, list):
            kind, scalar = 'array', None
        else:
            _, _, kind, scalar = dictionary_rows._encode(value)[0]
        # Check the complete subtree before visiting its children. Repeated
        # analyses are common, including in words with different occurrence IDs.
        digest = sha256(repr((kind, value if kind in ('object', 'array') else scalar)).encode('utf8')).digest()
        cached = self.written.get(digest)
        if cached is not None:
            return cached[0], digest
        row = self.db.execute('SELECT id FROM word_value_nodes WHERE digest=?', (digest,)).fetchone()
        if row:
            node = row[0]
        else:
            children = ([(key, *self._node(item)) for key, item in value.items()] if kind == 'object' else
                        [(i, *self._node(item)) for i, item in enumerate(value)] if kind == 'array' else [])
            node = self.db.execute('INSERT INTO word_value_nodes(digest,value_type,value) VALUES(?,?,?)',
                                   (digest, kind, scalar)).lastrowid
            self.db.executemany('INSERT INTO word_value_edges VALUES(?,?,?,?)',
                                ((node, i, key, child) for i, (key, child, _) in enumerate(children)))
        self.remember(self.written, digest, node)
        return node, digest

    def store(self, extra):
        epoch=self.db.execute('SELECT epoch FROM word_value_state WHERE id=1').fetchone()[0]
        if epoch!=self.write_epoch:
            self.bytes -= sum(cost for _, cost in self.written.values())
            self.written.clear()
        self.write_epoch=epoch
        digest = sha256(repr(extra).encode('utf8')).digest()
        cached = self.written.get(('profile', digest))
        if cached is not None:
            return cached[0]
        row = self.db.execute('SELECT id FROM word_value_profiles WHERE digest=?', (digest,)).fetchone()
        if row:
            return self.remember(self.written, ('profile', digest), row[0])
        columns = []
        present = 0
        source = dict(extra)
        for i, name in enumerate(FIELDS):
            value = source.get(name)
            supported = value is None or (type(value) is bool if name == 'punctuation' else isinstance(value, str))
            if name in source and supported:
                present |= 1 << i
                source.pop(name)
            columns.append(value if supported else None)
        analysis = {key: source.pop(key) for key in tuple(source) if key in DERIVED}
        source_id, _ = self._node(source)
        analysis_id, _ = self._node(analysis)
        order_id, _ = self._node(list(extra))
        from corporium import dictionary_search
        search_id,_=self._node({key:value for key,value in extra.items() if key not in dictionary_search.HIDDEN_KEYS})
        values = (present, *columns, source_id, analysis_id, order_id, search_id)
        profile=self.db.execute('INSERT INTO word_value_profiles(digest,present,size,' + ','.join(FIELDS) +
                               ',source_id,analysis_id,order_id,search_id) VALUES(' + ','.join('?' for _ in range(len(values) + 2)) + ')',
                               (digest, present, len(repr(extra)), *columns, source_id, analysis_id, order_id, search_id)).lastrowid
        self.write_epoch=self.db.execute('SELECT epoch FROM word_value_state WHERE id=1').fetchone()[0]
        return self.remember(self.written, ('profile', digest), profile)

    def identity(self, profile,*,_current=False):
        if not _current:self.changed()
        profile=int(profile)
        cached=self.identities.get(profile)
        if cached is None:
            cached=self.db.execute('SELECT digest,size FROM word_value_profiles WHERE id=?',(profile,)).fetchone()
            if cached is None:raise ValueError('词格的属性记录已不存在')
            self.remember(self.identities,profile,tuple(cached))
            return tuple(cached)
        return cached[0]

    @staticmethod
    def _semantic(row):
        # Only the two occurrence identities are omitted, exactly as in the
        # effective-word recipe. All content fields, presence bits and nested
        # values remain part of the identity; root digests also survive ABA.
        return (row[0]&~3,*row[3:len(FIELDS)+1],row[-2],row[-1])

    def semantic_identity(self, profile,*,_current=False):
        if not _current:self.changed()
        cached=self.semantics.get(int(profile))
        if cached is not None:return cached[0]
        row=self.db.execute('SELECT p.present,'+','.join('p.'+name for name in FIELDS)+
            ',s.digest,a.digest FROM word_value_profiles p JOIN word_value_nodes s ON s.id=p.source_id '
            'JOIN word_value_nodes a ON a.id=p.analysis_id WHERE p.id=?',(int(profile),)).fetchone()
        if row is None:raise ValueError('词格的属性记录已不存在')
        return self.remember(self.semantics,int(profile),self._semantic(row))

    def value(self, node):
        # Templates stay private to this transaction/reader. Clone the finished
        # root, rather than cloning the same descendants at every recursion.
        return _copy(self._template(node)[0])

    def _template(self, node):
        cached = self.nodes.get(node)
        if cached is not None:
            self.nodes.move_to_end(node)
            return cached
        prepared = self.batch_nodes.get(node)
        row = prepared[:2] if prepared is not None else self.db.execute('SELECT value_type,value FROM word_value_nodes WHERE id=?', (node,)).fetchone()
        if row is None:
            raise ValueError('词格的类型化字段已不存在')
        kind, value = row
        if kind in ('object', 'array'):
            edges = prepared[2] if prepared is not None else self.db.execute(
                'SELECT slot,value_id FROM word_value_edges WHERE parent_id=? ORDER BY ordinal', (node,))
            items = [(key, self._template(child)) for key, child in edges]
            value = {key:item[0] for key,item in items} if kind == 'object' else [item[0] for _,item in items]
            # Count reachable storage conservatively even when children share
            # a template. This avoids repr() walks and never relaxes the bound.
            cost = 96 + sum(item[1] + 16 + (len(key)*4 if isinstance(key,str) else 8) for key,item in items)
        elif kind in ('true', 'false'):
            value = kind == 'true'
        elif kind == 'integer' and isinstance(value, str):
            value = int(value)
        if kind not in ('object','array'):
            cost = 96 + (len(value)*4 if isinstance(value,str) else len(value) if isinstance(value,bytes) else 32+value.bit_length()//8 if type(value) is int else 32)
        self.remember(self.nodes,node,value,size=cost-96)
        return value,cost

    def read(self, profile):
        if isinstance(profile, dict):
            return deepcopy(profile)
        self.changed()
        return self._read_current(profile)

    def prime(self, profiles, *, references=False, values=False):
        """Fetch the small profile columns for one bounded source batch."""
        self.changed()
        profiles=list({int(profile) for profile in profiles})
        ids=[profile for profile in profiles if profile not in self.metadata and profile not in self.profiles]
        for start in range(0,len(ids),200):
            batch=ids[start:start+200]
            prefix='p.id,p.digest,p.size,' if references else 'p.id,'
            suffix=',s.digest,a.digest' if references else ''
            joins=('JOIN word_value_nodes s ON s.id=p.source_id JOIN word_value_nodes a ON a.id=p.analysis_id ' if references else '')
            for row in self.db.execute('SELECT '+prefix+'p.present,'+','.join('p.'+name for name in FIELDS)+
                    ',p.source_id,p.analysis_id,p.order_id'+suffix+' FROM word_value_profiles p '+joins+
                    'WHERE p.id IN ('+','.join('?' for _ in batch)+')',batch):
                if references:
                    self.remember(self.metadata,row[0],tuple(row[3:-2]))
                    self.remember(self.identities,row[0],tuple(row[1:3]))
                    self.remember(self.semantics,row[0],self._semantic(row[3:]))
                else:self.remember(self.metadata,row[0],tuple(row[1:]))
        if values:return self._prime_values(profiles)

    def _prime_values(self, profiles):
        """Bounded typed read-ahead; large graphs retain the ordinary reader.

        Raw rows are local to the current source batch. value() still clones
        containers, preserves scalar types/order, and checks missing children.
        """
        self.batch_nodes={}
        if not profiles:return True
        if len(profiles)>200:return False
        roots=set()
        missing=[]
        for profile in profiles:
            row=self.metadata.get(profile)
            if row:roots.update(row[0][-3:])
            else:missing.append(profile)
        if missing:
            for row in self.db.execute('SELECT source_id,analysis_id,order_id FROM word_value_profiles WHERE id IN ('+
                                       ','.join('?' for _ in missing)+')',missing):roots.update(row)
        roots.difference_update(self.nodes)
        if not roots:return True
        rows=list(self.db.execute('WITH RECURSIVE seeds(id) AS (VALUES '+','.join('(?)' for _ in roots)+
            '), reachable(id) AS (SELECT id FROM seeds '
            ' UNION SELECT e.value_id FROM word_value_edges e JOIN reachable r ON e.parent_id=r.id LIMIT 4097) '
            'SELECT n.id,n.value_type,n.value FROM reachable r JOIN word_value_nodes n ON n.id=r.id LIMIT 4097',list(roots)))
        if len(rows)>4096:return False
        cost=sum(96+(len(row[2])*4 if isinstance(row[2],str) else len(row[2]) if isinstance(row[2],bytes) else 8) for row in rows)
        if cost>2*1024**2:return False
        nodes={row[0]:[row[1],row[2],[]] for row in rows}
        containers=[row[0] for row in rows if row[1] in ('object','array')];count=0
        for start in range(0,len(containers),400):
            batch=containers[start:start+400]
            for parent,slot,child in self.db.execute('SELECT parent_id,slot,value_id FROM word_value_edges WHERE parent_id IN ('+
                    ','.join('?' for _ in batch)+') ORDER BY parent_id,ordinal LIMIT ?',[*batch,8193-count]):
                count+=1;cost+=64+(len(slot)*4 if isinstance(slot,str) else 8)
                if count>8192 or cost>2*1024**2:return False
                nodes[parent][2].append((slot,child))
        self.batch_nodes=nodes
        return True

    def _read_current(self, profile):
        """Private source-batch read without an intervening write or callback.

        Reusable readers must call read(), which also checks transaction rollback.
        """
        profile=int(profile)
        cached = self.profiles.get(profile)
        if cached is not None:
            self.profiles.move_to_end(profile)
            return _copy(cached[0])
        metadata=self.metadata.get(profile)
        row=metadata[0] if metadata else self.db.execute('SELECT present,' + ','.join(FIELDS) +
                              ',source_id,analysis_id,order_id FROM word_value_profiles WHERE id=?', (profile,)).fetchone()
        if row is None:
            raise ValueError('词格的属性记录已不存在')
        value = self.value(row[-3])
        value.update(self.value(row[-2]))
        for i, field in enumerate(FIELDS):
            if row[0] & (1 << i):
                item = row[i + 1]
                value[field] = bool(item) if field == 'punctuation' and item is not None else item
        value = {key: value[key] for key in self.value(row[-1])}
        if row[1] is not None or row[2] is not None:
            # Occurrence identities normally make this profile unique. Its
            # container roots were already cloned; copying a second full word
            # just to cache that unique identity wastes time and memory.
            return value
        self.remember(self.profiles,profile,value)
        return _copy(value)

    def audit_current(self,profile):
        """Analysis inputs only, within one already-primed read batch."""
        cached=self.metadata.get(int(profile))
        row=(cached[0] if cached is not None else self.db.execute('SELECT present,'+','.join(FIELDS)+
             ',source_id,analysis_id,order_id FROM word_value_profiles WHERE id=?',(int(profile),)).fetchone())
        if row is None:raise ValueError('词格的属性记录已不存在')
        return self.audit_columns(row[0],row[1:7],row[-3])

    def audit_columns(self,present,columns,root):
        scalar_key=('audit-scalars',root,present&~3,*columns[2:])
        scalar=self.nodes.get(scalar_key)
        if scalar is not None:
            value=_copy(scalar[0])
            for i,name in enumerate(FIELDS[:2]):
                if present&(1<<i):value[name]=columns[i]
            return value
        key=('audit',root);saved=self.nodes.get(key)
        if saved is None:
            # Relation endpoints need the original occurrence identity even
            # when the audit omits unrelated word and presentation fields.
            names=(*FIELDS,'redup_id','morph_groups','infix_confirmation','_legacy_tilde','gloss_frozen')
            value={slot:self.value(node) for slot,node in self.db.execute(
                'SELECT slot,value_id FROM word_value_edges WHERE parent_id=? AND slot IN ('+
                ','.join('?' for _ in names)+') ORDER BY ordinal',(root,*names))}
            self.remember(self.nodes,key,value)
        else:value=saved[0]
        value=_copy(value)
        for i,name in enumerate(FIELDS[2:],2):
            if present & (1<<i):
                value[name]=bool(columns[i]) if name=='punctuation' and columns[i] is not None else columns[i]
        self.remember(self.nodes,scalar_key,value)
        value=_copy(value)
        for i,name in enumerate(FIELDS[:2]):
            if present&(1<<i):value[name]=columns[i]
        return value


def read(db, value, *, reader=None):
    if isinstance(value, dict):
        return deepcopy(value)
    if isinstance(value, int):
        return (reader or getattr(value, 'reader', None) or Values(db)).read(value)
    return json.loads(value)


def field(column, name):
    if name not in FIELDS:
        raise ValueError('未知的词格列')
    return f'(SELECT {name} FROM word_value_profiles WHERE id={column})'


def scalar_sql(db, column, name):
    if enabled(db):
        return field(column, name)
    return f"json_extract({column},'$.{name}')"


def node_sql(db, column, name):
    if not enabled(db):
        return f"{column}->'$.{name}'"
    return (f'(SELECT e.value_id FROM word_value_profiles p JOIN word_value_edges e '
            f'ON e.parent_id IN (p.source_id,p.analysis_id) WHERE p.id={column} AND e.slot=\'{name}\')')


def tree_sql(column):
    return (f'WITH RECURSIVE properties(node,slot) AS ('
            f'SELECT e.value_id,e.slot FROM word_value_profiles p JOIN word_value_edges e '
            f'ON e.parent_id IN (p.source_id,p.analysis_id) WHERE p.id={column} '
            'UNION ALL SELECT e.value_id,e.slot FROM properties p JOIN word_value_edges e ON e.parent_id=p.node) '
            'SELECT p.slot,n.value_type,n.value FROM properties p JOIN word_value_nodes n ON n.id=p.node')


def json_sql(db, column):
    """Compatibility document for the existing rare frozen-overlay SQL reader."""
    if not enabled(db):
        return column
    if not db.execute("SELECT 1 FROM pragma_function_list WHERE name='word_properties_json'").fetchone():
        reader = Values(db)
        db.create_function('word_properties_json', 1,
                           lambda profile: json.dumps(reader.read(profile), ensure_ascii=False), deterministic=True)
    return f'word_properties_json({column})'


def migrate(db):
    if not record_sources.native(db) or enabled(db):
        return False
    from corporium import save_validation
    from corporium.source_schema import same_value
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    prior = save_validation.snapshot(db)
    db.execute('SAVEPOINT word_value_migration')
    try:
        triggers = db.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger'").fetchall()
        for name, _ in triggers:
            db.execute('DROP TRIGGER ' + save_validation.quote(name))
        db.execute('DROP INDEX IF EXISTS sentence_source_extra')
        create(db)
        db.execute('ALTER TABLE sentence_word_rows RENAME COLUMN extra TO legacy_extra')
        db.execute('ALTER TABLE sentence_word_rows ADD COLUMN extra INTEGER REFERENCES word_value_profiles(id)')
        values = Values(db)
        last = None
        while True:
            where, args = ('', ()) if last is None else ('WHERE (kind,owner_id,position)>(?,?,?)', last)
            rows = db.execute('SELECT kind,owner_id,position,legacy_extra FROM sentence_word_rows ' +
                              where + ' ORDER BY kind,owner_id,position LIMIT 200', args).fetchall()
            if not rows:
                break
            updates = []
            originals = []
            for kind, owner, position, encoded in rows:
                original = json.loads(encoded)
                profile = values.store(original)
                updates.append((profile, kind, owner, position))
                originals.append((profile, original))
            for profile, original in originals:
                if not same_value(original, values.read(profile)):
                    raise ValueError('词格关系迁移核对失败，保留原项目')
            db.executemany('UPDATE sentence_word_rows SET extra=? WHERE kind=? AND owner_id=? AND position=?', updates)
            last = tuple(rows[-1][:3])
            from corporium import long_tasks
            long_tasks.checkpoint(None, '正在迁移词格字段…')
        db.execute('ALTER TABLE sentence_word_rows DROP COLUMN legacy_extra')
        install(db)
        for _, sql in triggers:
            if 'independent_snapshot_guard_gloss_frozen' not in sql:
                db.execute(sql)
        from corporium import dictionary_cold
        db.execute('UPDATE dictionary_cold_value_state SET identity=randomblob(16),version=randomblob(16),base=randomblob(16),active=0')
        db.execute('DELETE FROM dictionary_cold_value_dirty')
        dictionary_cold.initialize(db)
        save_validation.initialize(db, prior)
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('词格迁移后的关联检查未通过')
        db.execute('RELEASE word_value_migration')
    except BaseException:
        db.execute('ROLLBACK TO word_value_migration')
        db.execute('RELEASE word_value_migration')
        raise
    return True
