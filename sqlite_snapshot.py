"""Compact a private, stripped snapshot without changing historical row IDs."""
from contextlib import closing
from pathlib import Path
import re
import sqlite3


def quote(name):return '"'+name.replace('"','""')+'"'


def compact(path,update=lambda *a:None):
    path=Path(path);pending=path.with_suffix('.compact.sqlite3')
    try:
        with closing(sqlite3.connect(path)) as db:
            db.execute('PRAGMA temp_store=FILE')
            db.execute('PRAGMA cache_size=-65536')
            pages=db.execute('PRAGMA page_count').fetchone()[0]
            free=db.execute('PRAGMA freelist_count').fetchone()[0]
            page_size=db.execute('PRAGMA page_size').fetchone()[0]
            if free*page_size<64*1024**2 or free<pages//5:return False
            if db.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view') LIMIT 1").fetchone():return False
            tables=db.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid").fetchall()
            if any(not re.match(r'CREATE\s+TABLE\b',sql,re.I) or '(' not in sql for _,sql in tables):return False
            db.execute('ATTACH DATABASE ? AS compact',(str(pending),))
            # This unpublished file is discarded completely on any failure.
            db.execute('PRAGMA compact.journal_mode=OFF');db.execute('PRAGMA compact.synchronous=OFF')
            db.execute('PRAGMA compact.cache_size=-65536')
            db.execute('BEGIN')
            for name,sql in tables:
                update(None,'正在压缩备份数据库空闲页…')
                db.execute('CREATE TABLE compact.'+quote(name)+sql[sql.index('('):])
                fields=[r[1] for r in db.execute('PRAGMA main.table_info('+quote(name)+')')]
                # VACUUM may renumber TEXT-keyed tables. Explicit rowid copying
                # keeps every identity referenced by historical undo images.
                if not re.search(r'\bWITHOUT\s+ROWID\b',sql,re.I):fields.insert(0,'rowid')
                columns=','.join(map(quote,fields))
                db.execute('INSERT INTO compact.'+quote(name)+'('+columns+') SELECT '+columns+' FROM main.'+quote(name))
            for name,sql in db.execute("SELECT name,sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL").fetchall():
                match=re.match(r'CREATE\s+(UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:"(?:[^"]|"")*"|`[^`]*`|\[[^]]*\]|\S+)\s+ON\s+',sql,re.I)
                if not match:raise ValueError('备份数据库完整性检查失败')
                db.execute('CREATE '+('UNIQUE ' if match[1] else '')+'INDEX compact.'+quote(name)+' ON '+sql[match.end():])
            if (db.execute("SELECT 1 FROM main.sqlite_master WHERE name='sqlite_sequence'").fetchone() and
                    db.execute("SELECT 1 FROM compact.sqlite_master WHERE name='sqlite_sequence'").fetchone()):
                db.execute('DELETE FROM compact.sqlite_sequence')
                db.execute('INSERT INTO compact.sqlite_sequence SELECT * FROM main.sqlite_sequence')
            for setting in ('user_version','application_id'):
                value=db.execute('PRAGMA main.'+setting).fetchone()[0]
                db.execute('PRAGMA compact.'+setting+'='+str(value))
            db.commit();db.execute('DETACH DATABASE compact')
        pending.replace(path)
        return True
    finally:pending.unlink(missing_ok=True)
