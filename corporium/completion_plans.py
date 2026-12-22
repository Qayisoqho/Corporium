"""Disposable typed previews shared by paging, matching and atomic apply.

Only a verified committed project snapshot may publish a reusable plan. The
application checks its original scope again before the first write. This store
never commits a research edit and cannot turn stale choices into new choices.
"""
from corporium import completion_native
from corporium import derived_state
from corporium import native_projection
from corporium import replacement_preview


class Plans:
    def __init__(self,db):
        self.db=db;self.cache=None;self.identity=None;self.opened=False

    def open(self):
        if self.opened:return
        self.opened=True
        session=completion_native.CURRENT.get()
        snapshot=replacement_preview.snapshot(self.db)
        if snapshot is None:return
        cache,stamp=session.stack.enter_context(derived_state.store(self.db,'annotation-plans-v1'))
        if cache is None:return
        cache.execute('''CREATE TABLE IF NOT EXISTS plans(id INTEGER PRIMARY KEY,
          generation TEXT,kind TEXT,owner TEXT,request TEXT,token TEXT,
          UNIQUE(generation,kind,owner,request))''')
        cache.execute('CREATE INDEX IF NOT EXISTS plans_generation ON plans(generation,id)')
        native_projection.initialize(cache,'plan_values')
        generation=completion_native.digest(snapshot)
        # Keep only this exact immutable source generation. A live operation's
        # transaction pins its own copy until all of its requests have finished.
        old=[row[0] for row in cache.execute('SELECT DISTINCT generation FROM plans WHERE generation<>?',(generation,))]
        for value in old:
            cache.execute('DELETE FROM plan_values WHERE owner IN (SELECT id FROM plans WHERE generation=?)',(value,))
            cache.execute('DELETE FROM plans WHERE generation=?',(value,))
        self.cache=cache;self.identity=generation

    def key(self,b,lid,history):
        from corporium import word_analysis_memory
        return completion_native.digest([lid,b.get('revision'),b.get('boundaries',word_analysis_memory.MARKERS),b.get('word_edits',[]),history])

    def get(self,b,lid,history):
        self.open()
        if self.cache is None:return None
        row=self.cache.execute('SELECT id FROM plans WHERE generation=? AND kind=? AND owner=? AND request=?',
            (self.identity,b.get('kind'),b.get('id'),self.key(b,lid,history))).fetchone()
        return native_projection.read_many(self.cache,'plan_values',[row[0]]).get(row[0]) if row else None

    def put(self,b,lid,history,plan):
        self.open()
        if self.cache is None:return
        args=(self.identity,b['kind'],b['id'],self.key(b,lid,history))
        self.cache.execute('INSERT INTO plans(generation,kind,owner,request,token) VALUES(?,?,?,?,?) ON CONFLICT(generation,kind,owner,request) DO UPDATE SET token=excluded.token',(*args,plan['token']))
        owner=self.cache.execute('SELECT id FROM plans WHERE generation=? AND kind=? AND owner=? AND request=?',args).fetchone()[0]
        native_projection.write(self.cache,'plan_values',owner,plan)
        if owner%256==0:
            # A 20,000-sentence scan fits; repeated edit drafts cannot grow this
            # disposable store forever. Eviction only means recomputing a plan.
            stale=[r[0] for r in self.cache.execute('SELECT id FROM plans ORDER BY id DESC LIMIT -1 OFFSET 24000')]
            self.cache.executemany('DELETE FROM plan_values WHERE owner=?',((rid,) for rid in stale))
            self.cache.executemany('DELETE FROM plans WHERE id=?',((rid,) for rid in stale))


def current(db):
    session=completion_native.CURRENT.get()
    if session is None:return None
    if not hasattr(session,'plans'):session.plans=Plans(db)
    return session.plans
