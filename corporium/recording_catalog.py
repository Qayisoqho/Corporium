"""Project-local, typed SQLite catalogue independent of the corpus writer lock."""
from contextlib import closing,contextmanager
from pathlib import Path
import re
import sqlite3

from corporium import native_projection


@contextmanager
def _connection(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(root/'recordings.sqlite3',timeout=10)) as db:
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('''CREATE TABLE IF NOT EXISTS takes(token TEXT PRIMARY KEY,folder TEXT NOT NULL,
          language TEXT,state TEXT,created TEXT,trial INTEGER NOT NULL,process_id INTEGER NOT NULL DEFAULT 0)''')
        if 'process_id' not in {r[1] for r in db.execute('PRAGMA table_info(takes)')}:
            db.execute('ALTER TABLE takes ADD COLUMN process_id INTEGER NOT NULL DEFAULT 0')
        db.execute('CREATE INDEX IF NOT EXISTS takes_pending ON takes(language,state,created)')
        native_projection.initialize(db,'take_values')
        with db:yield db


@contextmanager
def connection(root):
    try:
        with _connection(root) as db:yield db
    except sqlite3.Error as error:
        raise OSError('无法完整写入录音，请检查磁盘空间；已写部分保留在项目中') from error


def location(root,folder,value):
    token=value.get('token')
    if not isinstance(token,str) or not re.fullmatch('[a-f0-9]{32}',token) or Path(folder).name!=token:
        raise ValueError('录音记录无效')
    return Path(folder).resolve().relative_to(Path(root).resolve()).as_posix()


def _put(db,root,folder,value):
    relative=location(root,folder,value)
    db.execute('''INSERT INTO takes VALUES(?,?,?,?,?,?,?) ON CONFLICT(token) DO UPDATE SET
      folder=excluded.folder,language=excluded.language,state=excluded.state,created=excluded.created,
      trial=excluded.trial,process_id=excluded.process_id''',
      (value['token'],relative,value['context']['language_id'],value['state'],value['created'],bool(value['trial']),value.get('process_id',0)))
    native_projection.write(db,'take_values',value['token'],value)


def put(root,folder,value,*,claim=False,alive=None):
    with connection(root) as db:
        db.execute('BEGIN IMMEDIATE')
        if claim:
            for process, in db.execute("SELECT process_id FROM takes WHERE token<>? AND state IN ('starting','recording','stopping')",(value['token'],)):
                if alive(process):raise ValueError('录音正在另一个程序窗口进行，请在原窗口停止')
        _put(db,root,folder,value)


def import_legacy(root,values):
    with connection(root) as db:
        db.execute('BEGIN IMMEDIATE')
        for folder,value in values:
            # A cancelled migration may have committed before removing the old
            # manifest. Never replace a newer native take with that old image.
            if not db.execute('SELECT 1 FROM takes WHERE token=?',(value['token'],)).fetchone():
                _put(db,root,folder,value)


def available(root,alive):
    if not (Path(root)/'recordings.sqlite3').is_file():return
    with connection(root) as db:
        for process, in db.execute("SELECT process_id FROM takes WHERE state IN ('starting','recording','stopping')"):
            if alive(process):raise ValueError('录音正在另一个程序窗口进行，请在原窗口停止')


def rows(root,*,token=None,language=None):
    root=Path(root).resolve()
    if not (root/'recordings.sqlite3').is_file():return []
    with connection(root) as db:
        db.execute('BEGIN')
        where='token=?' if token is not None else "language=? AND state NOT IN ('linked','discarded') AND trial=0"
        selected=db.execute('SELECT token,folder FROM takes WHERE '+where+' ORDER BY created DESC',(token if token is not None else language,)).fetchall()
        values=native_projection.read_many(db,'take_values',[r['token'] for r in selected])
        result=[]
        for row in selected:
            folder=(root/row['folder']).resolve()
            if not folder.is_relative_to(root):
                if token is not None:raise ValueError('录音记录无效')
                continue
            if row['token'] in values:
                value=values[row['token']]
                if value.get('token')!=row['token'] or folder.name!=row['token']:
                    if token is not None:raise ValueError('录音记录无效')
                    continue
                result.append((folder,value))
        return result


def signature(root):
    result=[]
    for path in (Path(root)/'recordings.sqlite3',Path(root)/'recordings.sqlite3-wal'):
        try:
            state=path.stat();result.append((state.st_dev,state.st_ino,state.st_size,state.st_mtime_ns))
        except FileNotFoundError:result.append(None)
    return tuple(result)
