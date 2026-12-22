"""Single authorities for dictionary occurrence selections and source identities.

The two views only adapt old row images and exchange formats. Current writers
use lexical_links, its ordered feature rows, and the typed sentence profiles.
"""
import json

from corporium import record_sources

MARKER = 'association-rows-20261120'
FEATURES = 'lexical_link_features'


def portable_link(row):
    return {key:value for key,value in dict(row).items() if key not in ('form_id','analysis_present','analysis_revision')}


def enabled(db):
    return (db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(FEATURES,)).fetchone() is not None
            and db.execute("SELECT 1 FROM sqlite_master WHERE name='storage_migrations'").fetchone() is not None
            and db.execute('SELECT 1 FROM storage_migrations WHERE id=?',(MARKER,)).fetchone() is not None)


def create_features(db):
    db.execute('''CREATE TABLE IF NOT EXISTS lexical_link_features(id TEXT PRIMARY KEY,link_id TEXT NOT NULL,
      position INTEGER NOT NULL CHECK(position>=0),tag_id TEXT NOT NULL,UNIQUE(link_id,position),
      FOREIGN KEY(link_id) REFERENCES lexical_links(id) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED,
      FOREIGN KEY(tag_id) REFERENCES grammar_tags(id) DEFERRABLE INITIALLY DEFERRED)''')
    db.execute('CREATE INDEX IF NOT EXISTS lexical_feature_tag ON lexical_link_features(tag_id,link_id)')


def needed(db):
    return not enabled(db)


def word_view(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='view' AND name='independent_words'").fetchone() is not None


def install(db):
    if not enabled(db):
        return
    db.execute('''CREATE VIEW IF NOT EXISTS independent_words AS
      SELECT s.owner_id example_id,s.position,p.annotation_id word_id
      FROM sentence_word_rows s JOIN word_value_profiles p ON p.id=s.extra WHERE s.kind='independent' ''')
    db.execute('''CREATE VIEW IF NOT EXISTS morphology_analyses AS
      SELECT l.rowid rowid,l.id,l.form_id,
        (SELECT json_group_array(tag_id) FROM
          (SELECT tag_id FROM lexical_link_features f WHERE f.link_id=l.id ORDER BY position)) features
      FROM lexical_links l WHERE l.analysis_present=1''')
    for event in ('INSERT', 'UPDATE', 'DELETE'):
        name = 'association_legacy_' + event.lower()
        if event == 'DELETE':
            body = '''DELETE FROM lexical_link_features WHERE link_id=OLD.id;
              UPDATE lexical_links SET form_id=NULL,analysis_present=0 WHERE id=OLD.id;'''
        else:
            body = '''SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM lexical_links WHERE id=NEW.id)
                THEN RAISE(ABORT,'morphological analysis requires a dictionary link') END;
              SELECT CASE WHEN json_valid(NEW.features) IS NOT 1
                THEN RAISE(ABORT,'morphological features require an array of tag IDs') END;
              SELECT CASE WHEN json_type(NEW.features)<>'array' OR EXISTS(
                SELECT 1 FROM json_each(NEW.features) WHERE type<>'text' OR value='')
                THEN RAISE(ABORT,'morphological features require an array of tag IDs') END;'''
            if event=='UPDATE':
                body+='''DELETE FROM lexical_link_features WHERE link_id=OLD.id AND OLD.id<>NEW.id;
                  UPDATE lexical_links SET form_id=NULL,analysis_present=0 WHERE id=OLD.id AND OLD.id<>NEW.id;'''
            body+='''UPDATE lexical_links SET form_id=NEW.form_id,analysis_present=1 WHERE id=NEW.id;
              DELETE FROM lexical_link_features WHERE link_id=NEW.id;
              INSERT INTO lexical_link_features(id,link_id,position,tag_id)
                SELECT NEW.id||':'||j.key,NEW.id,j.key,j.value FROM json_each(NEW.features) j;'''
        record_sources.trigger(db,name,f'INSTEAD OF {event} ON morphology_analyses BEGIN {body} END')
    # Feature changes also publish the parent occurrence, including external SQL.
    # Existing scoped cache guards and undo capture can therefore use its ID.
    for event in ('INSERT', 'UPDATE', 'DELETE'):
        refs = ('OLD', 'NEW') if event == 'UPDATE' else ('OLD',) if event == 'DELETE' else ('NEW',)
        body = ''.join(f'UPDATE lexical_links SET analysis_revision=analysis_revision+1 WHERE id={ref}.link_id;' for ref in refs)
        db.execute(f'CREATE TRIGGER IF NOT EXISTS association_features_{event.lower()} AFTER {event} ON {FEATURES} BEGIN {body} END')


def drop_views(db):
    for view in ('independent_words', 'morphology_analyses'):
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='view' AND name=?", (view,)).fetchone():
            db.execute('DROP VIEW ' + view)
    for name, in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name GLOB 'association_*'").fetchall():
        db.execute('DROP TRIGGER "'+name.replace('"','""')+'"')


def set_analysis(db, link, form, features):
    if not isinstance(features,list) or any(not isinstance(tag,str) or not tag for tag in features):
        raise ValueError('语法特征须引用已登记的标签')
    if not enabled(db):
        db.execute('''INSERT INTO morphology_analyses(id,form_id,features) VALUES(?,?,?)
          ON CONFLICT(id) DO UPDATE SET form_id=excluded.form_id,features=excluded.features''',
                   (link, form, json.dumps(features)))
        return
    if not db.execute('UPDATE lexical_links SET form_id=?,analysis_present=1 WHERE id=?', (form, link)).rowcount:
        raise ValueError('形态分析缺少词典关联')
    current = [r[0] for r in db.execute('SELECT tag_id FROM lexical_link_features WHERE link_id=? ORDER BY position', (link,))]
    if current != features:
        db.execute('DELETE FROM lexical_link_features WHERE link_id=?', (link,))
        db.executemany('INSERT INTO lexical_link_features(id,link_id,position,tag_id) VALUES(?,?,?,?)',
                       ((link + ':' + str(i), link, i, tag) for i, tag in enumerate(features)))


def analysis(db, link):
    row = db.execute('SELECT form_id,analysis_present FROM lexical_links WHERE id=?', (link,)).fetchone()
    return dict(form_id=row['form_id'], features=[r[0] for r in db.execute(
        'SELECT tag_id FROM lexical_link_features WHERE link_id=? ORDER BY position', (link,))]) if row and row['analysis_present'] else dict(form_id=None, features=[])


def migrate(db):
    if not record_sources.native(db) or not needed(db):
        return False
    from corporium import word_values
    if not word_values.enabled(db):
        return False
    from corporium import save_validation
    prior = save_validation.snapshot(db)
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    db.execute('SAVEPOINT association_row_migration')
    try:
        # Dropping the small compatibility tables must not rewrite trigger SQL
        # or publish transient partially migrated relationships to caches.
        triggers = db.execute("SELECT name,tbl_name,sql FROM sqlite_master WHERE type='trigger'").fetchall()
        for name, _, _ in triggers:
            db.execute('DROP TRIGGER ' + save_validation.quote(name))
        db.execute('ALTER TABLE lexical_links ADD COLUMN form_id TEXT')
        db.execute('ALTER TABLE lexical_links ADD COLUMN analysis_present INTEGER NOT NULL DEFAULT 0 CHECK(analysis_present IN (0,1) AND (analysis_present=1 OR form_id IS NULL))')
        db.execute('ALTER TABLE lexical_links ADD COLUMN analysis_revision INTEGER NOT NULL DEFAULT 0')
        create_features(db)
        if db.execute('SELECT 1 FROM lexical_link_features LIMIT 1').fetchone():
            raise ValueError('词典关系迁移后的关联检查未通过')
        db.execute('CREATE TABLE IF NOT EXISTS storage_migrations(id TEXT PRIMARY KEY)')
        db.execute('INSERT OR IGNORE INTO storage_migrations VALUES(?)',(MARKER,))
        analyses=db.execute('SELECT id,form_id,features FROM morphology_analyses').fetchall()
        for row in analyses:
            features = json.loads(row['features'])
            if not isinstance(features, list) or any(not isinstance(tag, str) for tag in features):
                raise ValueError('旧形态特征的格式不正确，保留原项目')
            set_analysis(db, row['id'], row['form_id'], features)
        mismatch = db.execute('''SELECT i.example_id FROM independent_words i LEFT JOIN sentence_word_rows s
          ON s.kind='independent' AND s.owner_id=i.example_id AND s.position=i.position
          LEFT JOIN word_value_profiles p ON p.id=s.extra
          WHERE s.owner_id IS NULL OR p.annotation_id IS NOT i.word_id LIMIT 1''').fetchone()
        old_count = db.execute('SELECT count(*) FROM independent_words').fetchone()[0]
        if mismatch or old_count != db.execute("SELECT count(*) FROM sentence_word_rows WHERE kind='independent'").fetchone()[0]:
            raise ValueError('独立例句词格身份核对失败，保留原项目')
        db.execute('DROP TABLE morphology_analyses')
        db.execute('DROP TABLE independent_words')
        # A root marker retains field presence and document order. Its value is
        # read from the indexed source column; it never stores a second number.
        rows = db.execute("SELECT target_id,node,value_type,value FROM dictionary_value_rows WHERE target_kind='lexeme' AND parent=0 AND slot='homonym_number'").fetchall()
        for row in rows:
            value = db.execute('SELECT homonym_number FROM lexemes WHERE id=?', (row['target_id'],)).fetchone()
            old = row['value']
            if row['value_type'] == 'integer' and isinstance(old, str):
                old = int(old)
            if not value or old != value[0]:
                raise ValueError('词条同形号的两个旧值不一致，保留原项目')
        db.execute("UPDATE dictionary_value_rows SET value_type='column',value=NULL WHERE target_kind='lexeme' AND parent=0 AND slot='homonym_number'")
        from corporium import morpheme_registry
        for row in db.execute('SELECT * FROM morpheme_components').fetchall():
            ref=morpheme_registry.component_ref(row)
            db.execute('UPDATE morpheme_components SET body=? WHERE id=?',(morpheme_registry.component_body(ref),row['id']))
        install(db)
        for old in analyses:
            current=analysis(db,old['id'])
            if current['form_id']!=old['form_id'] or current['features']!=json.loads(old['features']):
                raise ValueError('形态分析迁移核对失败，保留原项目')
        for name, table, sql in triggers:
            if table not in ('morphology_analyses', 'independent_words') and name != 'independent_delete':
                db.execute(sql)
        from corporium import independent_links
        independent_links._install_example_delete(db)
        from corporium import read_views
        read_views.initialize(db)
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('词典关系迁移后的关联检查未通过')
        save_validation.initialize(db, prior, source_equivalent=True)
        db.execute('RELEASE association_row_migration')
    except BaseException:
        db.execute('ROLLBACK TO association_row_migration')
        db.execute('RELEASE association_row_migration')
        raise
    return True
