"""Private SQLite paging for a completely classified grammar audit."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
from corporium import native_projection

WORK=tempfile.TemporaryDirectory(prefix='corporium-audit-')
LIMIT=64*1024**2
FIELDS=('kind','id','language_id','owner_language','title','title_default','text_id','position',
        'lexeme_id','issue','message','word','word_number','form','gloss','token','canonical','body')

class Result:
    def __init__(self,path):self.path=path;self.bytes=path.stat().st_size
    def __del__(self):
        try:self.path.unlink(missing_ok=True)
        except OSError:pass
    def page(self,q):
        with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True)) as db:
            db.row_factory=sqlite3.Row
            conditions=[];args=[];issue=q.get('issue','all')
            if issue!='all':conditions.append('issue=?');args.append(issue)
            if q.get('candidate'):
                conditions.append('token=?');args.append(q['candidate'])
                if 'candidate_language' in q:conditions.append('language_id=?');args.append(q['candidate_language'])
            if q.get('q'):
                conditions.append('instr(search,?)>0');args.append(q['q'].casefold())
            where=' WHERE '+' AND '.join(conditions) if conditions else ''
            selected='SELECT n FROM findings'+where
            order='n'
            if issue=='usage':selected='SELECT max(n) n,min(n) first FROM findings'+where+' GROUP BY kind,id';order='first'
            total=db.execute('SELECT count(*) FROM ('+selected+')',args).fetchone()[0]
            pages=max(1,(total+19)//20);page=max(1,min(int(q.get('page',1)),pages))
            ids=[r['n'] for r in db.execute('SELECT n FROM ('+selected+') ORDER BY '+order+' LIMIT 20 OFFSET ?',(*args,(page-1)*20))]
            data=native_projection.read_many(db,'audit_values',['meta',*ids])
            rows={r['n']:r for r in db.execute('SELECT * FROM findings WHERE n IN ('+','.join('?' for _ in ids)+')',ids)} if ids else {}
            items=[]
            for n in ids:
                row=rows[n];value={name:bool(row[name]) if row['bools']&(1<<i) else row[name] for i,name in enumerate(FIELDS) if row['present']&(1<<i)}
                value.update(data.get(n,{}));items.append(value)
            return dict(data['meta'],total=total,page=page,pages=pages,items=items)

def create(data):
    path=None
    try:
        with tempfile.NamedTemporaryFile(suffix='.sqlite3',dir=WORK.name,delete=False) as stream:path=Path(stream.name)
        with closing(sqlite3.connect(path)) as db:
            db.execute('PRAGMA journal_mode=OFF');db.execute('PRAGMA synchronous=OFF')
            db.execute('CREATE TABLE findings(n INTEGER PRIMARY KEY,present INTEGER,bools INTEGER,search TEXT,'+','.join(FIELDS)+')')
            native_projection.initialize(db,'audit_values')
            native_projection.write(db,'audit_values','meta',{k:data[k] for k in ('tags','unknown','ignored','counts','sentences')})
            pending=[]
            for n,item in enumerate(data['issues']):
                search=' '.join(str(item.get(k,'')) for k in ('message','token','canonical','title','form','gloss')).casefold()
                scalars={key:value for key,value in item.items() if key in FIELDS and isinstance(value,(str,int,float,type(None)))}
                extra={key:value for key,value in item.items() if key not in scalars}
                if extra:native_projection.write(db,'audit_values',n,extra)
                pending.append((n,sum(1<<i for i,key in enumerate(FIELDS) if key in scalars),
                    sum(1<<i for i,key in enumerate(FIELDS) if isinstance(scalars.get(key),bool)),search,*(scalars.get(key) for key in FIELDS)))
                if len(pending)>=400:
                    db.executemany('INSERT INTO findings VALUES('+','.join('?' for _ in pending[0])+')',pending);pending.clear()
            if pending:db.executemany('INSERT INTO findings VALUES('+','.join('?' for _ in pending[0])+')',pending)
            db.execute('CREATE INDEX findings_issue ON findings(issue,n)')
            db.execute('CREATE INDEX findings_candidate ON findings(token,language_id,n)')
            db.commit()
        if path.stat().st_size>LIMIT:path.unlink();return None
        return Result(path)
    except (OSError,sqlite3.Error):
        if path is not None:path.unlink(missing_ok=True)
        return None
