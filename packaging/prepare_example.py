"""Validate bundled Tëlira resources without reading any local research project."""
from pathlib import Path
import json
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from corporium import project_backup, record_sources, server, source_schema


def verify():
    assets=ROOT/'packaging/examples'
    with zipfile.ZipFile(assets/'Telira.corporium') as package:
        if package.namelist()!=['language.json']:raise ValueError('Unexpected example exchange contents')
        bundle=json.loads(package.read('language.json'))
        if bundle['media_files']:raise ValueError('The bundled example must not include media')
    (ROOT/'build').mkdir(exist_ok=True)
    old=server.DB
    try:
        with tempfile.TemporaryDirectory(prefix='telira-verify-',dir=ROOT/'build') as folder:
            server.DB=Path(folder)/'corpus.sqlite3'
            project_backup.restore(assets/'Telira.corporium-backup',server.DB)
            server.init(seed_default_language=False)
            with server.connect(audit=False) as db:
                assert record_sources.native(db)
                source_schema.validate_relations(db)
                assert [r[0] for r in db.execute('SELECT name FROM languages')]==['Tëlira']
                for table,n in [('texts',2),('entries',168),('lexemes',573),('grammar_tags',71),('gloss_bindings',1221),('undo_steps',0)]:
                    assert db.execute('SELECT count(*) FROM '+table).fetchone()[0]==n,table
                assert db.execute('PRAGMA quick_check').fetchone()[0]=='ok'
                assert not db.execute('PRAGMA foreign_key_check').fetchone()
        print('Bundled Telira exchange and SQLite starter verified.')
    finally:server.DB=old


if __name__=='__main__':verify()
