"""Ordered, typed SQLite rows for small structured disposable projections.

The source remains authoritative. This adapter preserves extension fields and
types without maintaining a serialized copy of the projected object.
"""
from collections import defaultdict
import re
import sqlite3

from corporium import dictionary_rows


def table(name):
    if not re.fullmatch('[a-z][a-z0-9_]*',name):raise ValueError('Invalid projection table')
    return name


def initialize(db,name):
    name=table(name)
    db.execute(f'''CREATE TABLE IF NOT EXISTS {name}(
      owner,node INTEGER,parent INTEGER,slot,value_type TEXT NOT NULL,value,
      PRIMARY KEY(owner,node)) WITHOUT ROWID''')


def write(db,name,owner,value):
    name=table(name)
    db.execute(f'DELETE FROM {name} WHERE owner=?',(owner,))
    db.executemany(f'INSERT INTO {name} VALUES(?,?,?,?,?,?)',
        ((owner,node,*row) for node,row in enumerate(dictionary_rows._encode(value))))


def read_many(db,name,owners):
    name=table(name);owners=list(owners);result={}
    cursor=db.cursor();cursor.row_factory=sqlite3.Row
    for start in range(0,len(owners),400):
        batch=owners[start:start+400];grouped=defaultdict(list)
        for row in cursor.execute(f'SELECT * FROM {name} WHERE owner IN ('+','.join('?' for _ in batch)+') ORDER BY owner,node',batch):
            grouped[row['owner']].append(row)
        result.update((owner,dictionary_rows._decode(rows)) for owner,rows in grouped.items())
    return result


def freeze(value):
    """Hash a structural value in memory, preserving scalar types."""
    if isinstance(value,dict):return ('object',tuple(sorted((k,freeze(v)) for k,v in value.items())))
    if isinstance(value,list):return ('array',tuple(map(freeze,value)))
    return type(value).__name__,value
