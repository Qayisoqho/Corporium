"""Bounded-memory reviewed auto matches, stored as private typed SQLite rows.

This is a disposable review snapshot, never project data or an undo journal.
The complete project snapshot is checked again before paging or applying it.
"""
from collections import OrderedDict
from contextlib import closing
from pathlib import Path
from secrets import token_urlsafe
from threading import RLock
import sqlite3
import tempfile

from corporium import native_projection
from corporium.word_values import _copy

THRESHOLD=500
PAGE=100
PREFIX='sqlite-review-'
WORK=tempfile.TemporaryDirectory(prefix='corporium-auto-review-')
CACHE=OrderedDict()
LOCK=RLock()
SOURCE=('entry_id','entry_revision','kind','form','gloss','title','sentence_position',
        'unit_id','unit_revision','effective_language_id','display_form','display_gloss','owner_kind')


class Matches:
    def __init__(self,rows=()):
        with tempfile.NamedTemporaryFile(suffix='.sqlite3',dir=WORK.name,delete=False) as stream:self.path=Path(stream.name)
        self.writer=sqlite3.connect(self.path)
        self.writer.execute('PRAGMA journal_mode=OFF')
        self.writer.execute('PRAGMA synchronous=OFF')
        self.writer.execute('PRAGMA cache_size=-32768')
        fields=','.join(name+(' INTEGER' if name in ('entry_revision','unit_revision','sentence_position') else ' TEXT') for name in SOURCE)
        self.writer.execute('CREATE TABLE matches(n INTEGER PRIMARY KEY,present INTEGER,extra INTEGER,'+fields+')')
        self.writer.execute('CREATE TABLE coverage(n INTEGER,position INTEGER,member TEXT,PRIMARY KEY(n,position)) WITHOUT ROWID')
        native_projection.initialize(self.writer,'extra_values')
        self.templates=OrderedDict();self.template_bytes=0;self.pending=[];self.parts=[];self.count=0;self.next_template=0
        self.multipart=False;self.independent=False
        self.candidates=OrderedDict();self.candidate_bytes=0;self.next_candidate=0
        self.references=OrderedDict();self.reference_bytes=0
        for row in rows:self.append(row)

    def __del__(self):
        try:
            if self.writer is not None:self.writer.close()
            self.path.unlink(missing_ok=True)
        except (AttributeError,OSError,sqlite3.Error):pass

    def append(self,row,candidate=None):
        self.multipart=self.multipart or bool(row.get('multipart_group'))
        self.independent=self.independent or bool(row.get('owner_kind'))
        if candidate is None:
            extra={key:value for key,value in row.items() if key not in SOURCE and key!='coverage'}
            if 'coverage' in row:extra['_coverage_present']=True
            key=('value',native_projection.freeze(extra))
        else:
            # Indexed choices are immutable for this read. Reuse their object
            # identity while holding the object itself, so IDs cannot suffer ABA.
            identity=id(candidate);saved_candidate=self.candidates.get(identity)
            if saved_candidate is None:
                candidate_id=self.next_candidate;self.next_candidate+=1
                cost=512+8*len(repr(candidate))
                if cost<=8*1024**2:
                    while self.candidates and (len(self.candidates)>=8192 or self.candidate_bytes+cost>8*1024**2):self.candidate_bytes-=self.candidates.popitem(last=False)[1][2]
                    self.candidates[identity]=(candidate,candidate_id,cost);self.candidate_bytes+=cost
            else:
                candidate_id=saved_candidate[1];self.candidates.move_to_end(identity)
            ref=row.get('segmentation_ref')
            reference=self.references.get(id(ref)) if ref is not None else None
            if reference is None:
                ref_key=native_projection.freeze(ref)
                if ref is not None:
                    cost=512+8*len(repr(ref_key))
                    if cost<=8*1024**2:
                        while self.references and (len(self.references)>=8192 or self.reference_bytes+cost>8*1024**2):self.reference_bytes-=self.references.popitem(last=False)[1][2]
                        self.references[id(ref)]=(ref,ref_key,cost);self.reference_bytes+=cost
            else:
                ref_key=reference[1];self.references.move_to_end(id(ref))
            key=('parts',candidate_id,ref_key,'segmentation_ref' in row,'coverage' in row)
            extra=None
        saved=self.templates.get(key)
        if saved is None:
            if extra is None:
                extra=dict(candidate)
                if 'segmentation_ref' in row:extra['segmentation_ref']=row['segmentation_ref']
                if 'coverage' in row:extra['_coverage_present']=True
            template=self.next_template;self.next_template+=1
            native_projection.write(self.writer,'extra_values',template,extra)
            cost=512+8*len(repr(key))
            if cost<=8*1024**2:
                while self.templates and (len(self.templates)>=8192 or self.template_bytes+cost>8*1024**2):self.template_bytes-=self.templates.popitem(last=False)[1][1]
                self.templates[key]=(template,cost);self.template_bytes+=cost
        else:
            template=saved[0];self.templates.move_to_end(key)
        self.pending.append((self.count,sum(1<<i for i,name in enumerate(SOURCE) if name in row),template,*(row.get(name) for name in SOURCE)))
        self.parts.extend((self.count,i,member) for i,member in enumerate(row.get('coverage',())))
        self.count+=1
        if len(self.pending)>=400:self.flush()

    def flush(self):
        if not self.pending:return
        self.writer.executemany('INSERT INTO matches VALUES('+','.join('?' for _ in range(3+len(SOURCE)))+')',self.pending)
        self.writer.executemany('INSERT INTO coverage VALUES(?,?,?)',self.parts)
        self.pending.clear();self.parts.clear()

    def seal(self):
        if self.writer is None:return
        self.flush()
        self.writer.execute('CREATE INDEX matches_unit ON matches(unit_id)')
        self.writer.execute('CREATE INDEX coverage_member ON coverage(member,n)')
        self.writer.commit();self.writer.close();self.writer=None;self.templates.clear();self.candidates.clear();self.references.clear()

    def __len__(self):return self.count

    @staticmethod
    def decode(db,rows,templates):
        missing={r['extra'] for r in rows if r['extra'] not in templates}
        templates.update(native_projection.read_many(db,'extra_values',missing))
        parts={}
        if rows:
            for row in db.execute('SELECT n,member FROM coverage WHERE n IN ('+','.join('?' for _ in rows)+') ORDER BY n,position',[r['n'] for r in rows]):
                parts.setdefault(row['n'],[]).append(row['member'])
        output=[]
        for row in rows:
            value={name:row[name] for i,name in enumerate(SOURCE) if row['present'] & (1<<i)}
            value.update(_copy(templates[row['extra']]))
            if value.pop('_coverage_present',False):value['coverage']=parts.get(row['n'],[])
            output.append(value)
        if len(templates)>8192:templates.clear()
        return output

    def __iter__(self):
        self.seal()
        with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True)) as db:
            db.row_factory=sqlite3.Row;templates={}
            cursor=db.execute('SELECT * FROM matches ORDER BY n')
            while rows:=cursor.fetchmany(400):yield from self.decode(db,rows,templates)

    def page(self,offset=0):
        self.seal()
        with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True)) as db:
            db.row_factory=sqlite3.Row
            rows=db.execute('SELECT * FROM matches ORDER BY n LIMIT ? OFFSET ?',(PAGE,offset)).fetchall()
            return self.decode(db,rows,{})

    def key_page(self,category='matches',offset=0,after=None):
        if category!='matches' or after is not None and type(after) is not int:raise ValueError('分页位置无效，请重新预览')
        self.seal()
        with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True)) as db:
            db.row_factory=sqlite3.Row
            rows=(db.execute('SELECT * FROM matches WHERE n>? ORDER BY n LIMIT ?',(after,PAGE)) if after is not None else
                  db.execute('SELECT * FROM matches ORDER BY n LIMIT ? OFFSET ?',(PAGE,offset))).fetchall()
            return self.decode(db,rows,{}),rows[-1]['n'] if rows else None

    def overlapping(self):
        self.seal()
        with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True)) as db:
            return db.execute('SELECT 1 FROM coverage GROUP BY member HAVING count(DISTINCT n)>1 LIMIT 1').fetchone() is not None

    def affected_visible(self,visible):
        self.seal()
        with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True)) as db:
            affected={r[0] for r in db.execute('SELECT DISTINCT entry_id FROM matches WHERE entry_id IN ('+','.join('?' for _ in visible)+')',visible)} if visible else set()
            return [key for key in visible if key in affected]

    def pop_competing(self,units,coverage):
        self.flush();db=self.writer
        db.execute('CREATE TEMP TABLE competing_units(value TEXT PRIMARY KEY) WITHOUT ROWID')
        db.execute('CREATE TEMP TABLE competing_parts(value TEXT PRIMARY KEY) WITHOUT ROWID')
        db.executemany('INSERT INTO competing_units VALUES(?)',((key,) for key in units))
        db.executemany('INSERT INTO competing_parts VALUES(?)',((key,) for key in coverage))
        db.execute('CREATE TEMP TABLE competing_matches(n INTEGER PRIMARY KEY)')
        db.execute('INSERT OR IGNORE INTO competing_matches SELECT m.n FROM matches m JOIN competing_units u ON u.value=m.unit_id')
        db.execute('INSERT OR IGNORE INTO competing_matches SELECT c.n FROM coverage c JOIN competing_parts p ON p.value=c.member')
        db.row_factory=sqlite3.Row;cursor=db.execute('SELECT m.* FROM matches m JOIN competing_matches c ON c.n=m.n ORDER BY m.n');templates={}
        while rows:=cursor.fetchmany(400):yield from self.decode(db,rows,templates)
        removed=db.execute('DELETE FROM matches WHERE n IN (SELECT n FROM competing_matches)').rowcount
        db.execute('DELETE FROM coverage WHERE n IN (SELECT n FROM competing_matches)');self.count-=removed
        for table in ('competing_units','competing_parts','competing_matches'):db.execute('DROP TABLE '+table)


def remember(db,lid,plan,options):
    from corporium import replacement_preview
    stamp=replacement_preview.snapshot(db)
    if stamp is None:return False
    matches=plan['matches']
    if not isinstance(matches,Matches):return False
    matches.seal();plan['token']=PREFIX+token_urlsafe(24)
    with LOCK:
        # Two complete active reviews; eviction releases files once ongoing
        # requests also release their references. No live result is truncated.
        while len(CACHE)>=2:CACHE.popitem(last=False)
        CACHE[plan['token']]=(stamp,lid,plan,options)
    return True


def lookup(db,lid,token,options=None):
    from corporium import replacement_preview
    if isinstance(token,str) and token.startswith((replacement_preview.REVIEWED,replacement_preview.CONTINUED)):
        saved=replacement_preview.AUTO_MATCH_CACHE.get((replacement_preview.snapshot(db),'auto-match',lid,token))
        return saved if saved is not None and (options is None or saved[2]==options) else None
    with LOCK:item=CACHE.get(token)
    if item is None or item[0]!=replacement_preview.snapshot(db) or item[1]!=lid or (options is not None and item[3]!=options):return None
    with LOCK:
        if token in CACHE:CACHE.move_to_end(token)
    return item[2],None,item[3]


def latest(db,lid,options):
    with LOCK:tokens=list(reversed(CACHE))
    for token in tokens:
        if (item:=lookup(db,lid,token,options)) is not None:return item[0]


def public(plan):
    from corporium import auto_review_pages
    return auto_review_pages.public(plan)


def page(db,lid,query):
    from corporium import auto_link_update
    saved=lookup(db,lid,query.get('token'))
    if saved is None:raise ValueError(auto_link_update.STALE)
    from corporium import auto_review_pages
    return auto_review_pages.page(saved[0],query.get('category','matches'),query.get('offset',0),query.get('after'))
