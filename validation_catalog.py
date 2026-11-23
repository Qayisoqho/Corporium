"""Transaction-local catalogs for a complete validation, never a trusted proof."""
from contextlib import contextmanager
from contextvars import ContextVar

CURRENT=ContextVar('validation_catalog',default=None)

@contextmanager
def scope(db):
    if not db.in_transaction:db.execute('BEGIN')
    value=(db,db.total_changes,dict(db.execute('SELECT id,language_id FROM grammar_tags')))
    token=CURRENT.set(value)
    try:yield
    finally:CURRENT.reset(token)

def feature_language(db,key):
    current=CURRENT.get()
    if current is not None and current[0] is db and current[1]==db.total_changes:
        return current[2].get(key)
    row=db.execute('SELECT language_id FROM grammar_tags WHERE id=?',(key,)).fetchone()
    return row[0] if row else None
