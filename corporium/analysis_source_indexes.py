"""Shared covering indexes for complete relational analysis.

Index-only DDL retains an existing complete validation witness through the
original validation mechanism. An untrusted source never acquires trust here.
"""
from corporium import save_validation


INDEXES = (
    ('statistics_unit_owners',
     'CREATE INDEX IF NOT EXISTS statistics_unit_owners ON corpus_units(id,entry_id,active)'),
    ('statistics_link_units',
     'CREATE INDEX IF NOT EXISTS statistics_link_units ON lexical_links(unit_id,lexeme_id,id)'),
)


def ensure(db):
    missing = [sql for name, sql in INDEXES if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='index' AND name=?", (name,)).fetchone()]
    if not missing:
        return False
    previous = save_validation.snapshot(db)
    for sql in missing:
        db.execute(sql)
    save_validation.initialize(db, previous)
    return True
