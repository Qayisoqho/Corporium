"""Exact immutable grammar word/event sequences, independent of owner metadata."""
from array import array
from collections import OrderedDict
from hashlib import sha256
import sys

from corporium import record_sources


def initialize(db,*,indexes=True):
    record_sources.schema_sql(db,'''
      CREATE TABLE IF NOT EXISTS audit_wordsets(id INTEGER PRIMARY KEY,digest BLOB UNIQUE,n INTEGER,events INTEGER);
      CREATE TABLE IF NOT EXISTS audit_input_recipes(id INTEGER PRIMARY KEY,form TEXT,gloss TEXT,root INTEGER,
        present INTEGER,punctuation,punctuation_form);
      CREATE TABLE IF NOT EXISTS audit_set_words(wordset INTEGER,event INTEGER,word INTEGER,number INTEGER,content INTEGER,
        review INTEGER,boundary INTEGER,input INTEGER,PRIMARY KEY(wordset,event)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS audit_owner_wordsets(owner_key INTEGER PRIMARY KEY,wordset INTEGER,event_offset INTEGER);
      CREATE TABLE IF NOT EXISTS audit_garbage_wordsets(wordset INTEGER PRIMARY KEY);
      CREATE VIEW IF NOT EXISTS audit_word_rows AS SELECT a.owner_key,w.event+a.event_offset event,w.word,w.number,w.content
        FROM audit_owner_wordsets a JOIN audit_set_words w ON w.wordset=a.wordset;
    ''')
    if indexes:ensure_indexes(db)


def ensure_indexes(db):
    record_sources.schema_sql(db,'''
      CREATE INDEX IF NOT EXISTS audit_set_content ON audit_set_words(content,wordset,event);
      CREATE INDEX IF NOT EXISTS audit_wordset_owners ON audit_owner_wordsets(wordset,owner_key);
    ''')


class Store:
    """One build/delta transaction; discard before running reclamation."""
    def __init__(self,db,*,bulk=False):
        self.db=db;self.cache=OrderedDict();self.bytes=0;self.bulk=bulk
        self.limit=(64 if bulk else 8)*1024**2
        headers=list(db.execute('SELECT digest,id,n,events FROM audit_wordsets LIMIT 65537')) if bulk else []
        self.complete=bulk and len(headers)<=65536
        self.headers={r[0]:tuple(r[1:]) for r in headers[:65536]}
        self.next_id=db.execute('SELECT COALESCE(max(id),0)+1 FROM audit_wordsets').fetchone()[0]
        self.pending=[];self.words=[];self.identities={}

    def flush(self):
        if not self.pending:return
        self.db.executemany('INSERT INTO audit_wordsets VALUES(?,?,?,?)',self.pending)
        self.db.executemany('INSERT INTO audit_set_words VALUES(?,?,?,?,?,?,?,?)',self.words)
        self.pending.clear();self.words.clear();self.identities.clear()

    def intern(self,words,*,_raw_frame=None):
        # Exact compact integer bytes are the memo key, including the nullable
        # lexical-number presence bit. This is a full-content equality check,
        # not trusting a digest, and avoids retaining large Python tuple trees.
        if _raw_frame is not None:
            # Full native builds pin a complete recipe-ID -> immutable fact
            # mapping. Their exact (physical position,input ID) frame already
            # determines every expanded value below. Keep that private domain
            # separate from general/delta frames, retaining full row equality
            # verification whenever a stored digest is encountered.
            if not self.bulk or not isinstance(_raw_frame,bytes):raise ValueError('原生词序列只可用于完整构建')
            if sys.byteorder!='little':
                frame=array('q');frame.frombytes(_raw_frame);frame.byteswap();_raw_frame=frame.tobytes()
            key=b'\x01'+_raw_frame
        else:
            frame=array('q',(v for word in words for v in
                        (*word[:2],word[2] if word[2] is not None else 0,*word[3:],int(word[2] is not None))))
            if sys.byteorder!='little':frame.byteswap()
            key=b'\x00'+frame.tobytes()
        saved=self.cache.get(key)
        if saved is not None:self.cache.move_to_end(key);return saved[0]
        digest=sha256(key).digest()
        found=self.headers.get(digest)
        if found is None and not self.complete:
            found=self.db.execute('SELECT id,n,events FROM audit_wordsets WHERE digest=?',(digest,)).fetchone()
        events=words[-1][0]+1 if words else 0
        if found:
            ws=found[0]
            actual=self.identities.get(ws)
            if actual is None:actual=[tuple(r) for r in self.db.execute('SELECT event,word,number,content,review,boundary,input FROM audit_set_words WHERE wordset=? ORDER BY event',(ws,))]
            if actual!=words or tuple(found[1:])!=(len(words),events):raise ValueError('语法词序列身份校验失败')
        elif self.bulk:
            ws=self.next_id;self.next_id+=1
            self.pending.append((ws,digest,len(words),events));self.identities[ws]=words
            self.words.extend((ws,*word) for word in words)
            if len(self.headers)<65536:self.headers[digest]=(ws,len(words),events)
            else:self.complete=False
            if len(self.words)>=4096:self.flush()
        else:
            ws=self.db.execute('INSERT INTO audit_wordsets(digest,n,events) VALUES(?,?,?)',(digest,len(words),events)).lastrowid
            self.db.executemany('INSERT INTO audit_set_words VALUES(?,?,?,?,?,?,?,?)',((ws,*word) for word in words))
        cost=256+len(key)
        if cost<=self.limit:
            while self.cache and (self.bytes+cost>self.limit or len(self.cache)>=(65536 if self.bulk else 8192)):self.bytes-=self.cache.popitem(last=False)[1][1]
            self.cache[key]=(ws,cost);self.bytes+=cost
        return ws


def forget(db):
    db.execute('''INSERT OR IGNORE INTO audit_garbage_wordsets SELECT a.wordset FROM temp.audit_updated u
      JOIN audit_owners o ON o.kind=u.kind AND o.id=u.id JOIN audit_owner_wordsets a ON a.owner_key=o.owner_key''')
    db.execute('DELETE FROM audit_owner_wordsets WHERE owner_key IN (SELECT o.owner_key FROM temp.audit_updated u JOIN audit_owners o ON o.kind=u.kind AND o.id=u.id)')


def reclaim(db):
    for ws, in db.execute('SELECT wordset FROM audit_garbage_wordsets LIMIT 128').fetchall():
        if not db.execute('SELECT 1 FROM audit_owner_wordsets WHERE wordset=? LIMIT 1',(ws,)).fetchone():
            db.execute('INSERT OR IGNORE INTO audit_garbage_contents SELECT content FROM audit_set_words WHERE wordset=?',(ws,))
            db.execute('DELETE FROM audit_set_words WHERE wordset=?',(ws,))
            db.execute('DELETE FROM audit_wordsets WHERE id=?',(ws,))
        db.execute('DELETE FROM audit_garbage_wordsets WHERE wordset=?',(ws,))
