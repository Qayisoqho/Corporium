"""Bounded idle reclamation, protecting actual saved/run/evidence references."""
import time

from corporium import statistics_sql

BATCH=128


def _remove(db,table,fields,where,args=(),extra=()):
    columns=','.join((*fields,*extra))
    rows=db.execute('SELECT '+columns+' FROM '+table+' WHERE '+where+' LIMIT ?',(*args,BATCH)).fetchall()
    if not rows:return []
    keys=[tuple(r[:len(fields)]) for r in rows]
    db.executemany('DELETE FROM '+table+' WHERE '+' AND '.join(field+'=?' for field in fields),keys)
    return rows


def _nodes(db,table,owners):
    db.executemany('INSERT OR IGNORE INTO count_sql_garbage_nodes VALUES(?,?)',((table,owner) for owner in owners))


def _references(db):
    live=set();contexts=set();customs=set();values=set()
    # Read real reference rows, not an independently mutable refcount cache.
    for table in ('analysis_runs','analysis_saved','analysis_evidence'):
        for row in db.execute('SELECT payload FROM '+table+" WHERE payload GLOB 'sqlite-*'"):
            payload=row[0]
            if statistics_sql.native(payload):
                profile,generation,context=statistics_sql.parts(payload);live.add((profile,generation))
                if context:contexts.add(context)
                if statistics_sql.custom_id(payload):customs.add(statistics_sql.custom_id(payload))
            elif payload.startswith(statistics_sql.VALUE_PREFIX):values.add(payload.removeprefix(statistics_sql.VALUE_PREFIX))
    return live,contexts,customs,values


def reclaim(db,*,budget_ms=12):
    start=time.monotonic();removed=0
    try:live,contexts,customs,values=_references(db)
    except (ValueError,IndexError):return dict(pending=False,removed=0)
    profiles=list(db.execute('''SELECT p.id,p.generation,p.incarnation FROM count_sql_profiles p
      LEFT JOIN count_sql_profile_access a ON a.profile=p.id ORDER BY a.used DESC,p.rowid DESC'''))
    referenced={profile for profile,_ in live};retained=set(referenced);available=8
    for profile,generation,incarnation in profiles:
        if profile in referenced or incarnation and available>0:
            retained.add(profile);live.add((profile,generation))
            if profile not in referenced:available-=1
        elif incarnation:
            db.execute('INSERT OR IGNORE INTO count_sql_garbage_profiles VALUES(?)',(profile,))
            db.execute("UPDATE count_sql_profiles SET token=NULL,incarnation='' WHERE id=?",(profile,))
    db.execute('CREATE TEMP TABLE IF NOT EXISTS count_sql_live(profile TEXT,generation INTEGER,PRIMARY KEY(profile,generation)) WITHOUT ROWID')
    db.execute('DELETE FROM temp.count_sql_live');db.executemany('INSERT INTO temp.count_sql_live VALUES(?,?)',live)
    # Headers disappear before reclaiming their unreferenced nodes. A future
    # custom query receives a fresh identity and cannot see a partial object.
    keep_custom=set(customs)
    for row in db.execute('SELECT id FROM count_sql_custom ORDER BY rowid DESC LIMIT 8'):keep_custom.add(row[0])
    for row in db.execute('SELECT id FROM count_sql_custom').fetchall():
        if row[0] not in keep_custom:
            db.execute('INSERT OR IGNORE INTO count_sql_garbage_custom VALUES(?)',(row[0],))
            db.execute('DELETE FROM count_sql_custom WHERE id=?',(row[0],))
    for row in db.execute('SELECT id FROM count_sql_contexts').fetchall():
        if row[0] not in contexts:
            _nodes(db,'count_sql_frozen',[row[0]+':*'])
            db.execute('DELETE FROM count_sql_contexts WHERE id=?',(row[0],))
    for row in db.execute('SELECT id FROM analysis_native_headers').fetchall():
        if row[0] not in values:
            _nodes(db,'analysis_native_values',[row[0]])
            db.execute('DELETE FROM analysis_native_headers WHERE id=?',(row[0],))
    first=True
    while first or (time.monotonic()-start)*1000<budget_ms:
        first=False;progress=0
        row=db.execute('SELECT profile FROM count_sql_garbage_profiles LIMIT 1').fetchone()
        if row:
            profile=row[0]
            members=_remove(db,'count_sql_members',('profile','kind','owner','start'),'profile=?',(profile,),('version',))
            if members:
                db.executemany('INSERT OR IGNORE INTO count_sql_garbage_versions VALUES(?)',((r['version'],) for r in members));progress+=len(members)
            else:
                for table,fields in (('count_sql_items',('profile','item','start')),('count_sql_text_items',('profile','item','text_id')),('count_sql_item_forms',('profile','item','form')),
                    ('count_sql_totals',('profile','kind','text_id')),('count_sql_judgments',('profile','language','judgment')),('count_sql_judgment_sources',('profile','owner'))):
                    deleted=_remove(db,table,fields,'profile=?',(profile,))
                    if deleted:progress+=len(deleted);break
                else:
                    generations=list(db.execute('SELECT generation FROM count_sql_generations WHERE profile=?',(profile,)))
                    _nodes(db,'count_sql_values',(profile+':'+str(r[0]) for r in generations))
                    db.execute('DELETE FROM count_sql_generations WHERE profile=?',(profile,))
                    db.execute('DELETE FROM count_sql_garbage_profiles WHERE profile=?',(profile,));progress+=1
        else:
            members=_remove(db,'count_sql_members',('profile','kind','owner','start'),'''finish IS NOT NULL AND NOT EXISTS(
              SELECT 1 FROM temp.count_sql_live l WHERE l.profile=count_sql_members.profile AND l.generation>=start AND l.generation<finish)''',extra=('version',))
            if members:
                db.executemany('INSERT OR IGNORE INTO count_sql_garbage_versions VALUES(?)',((r['version'],) for r in members));progress+=len(members)
            else:
                items=_remove(db,'count_sql_items',('profile','item','start'),'''finish IS NOT NULL AND NOT EXISTS(
                  SELECT 1 FROM temp.count_sql_live l WHERE l.profile=count_sql_items.profile AND l.generation>=start AND l.generation<finish)''')
                progress+=len(items)
        if not progress:
            row=db.execute('SELECT id FROM count_sql_garbage_versions LIMIT 1').fetchone()
            if row:
                version=row[0]
                if db.execute('SELECT 1 FROM count_sql_members WHERE version=? LIMIT 1',(version,)).fetchone():
                    db.execute('DELETE FROM count_sql_garbage_versions WHERE id=?',(version,));progress+=1
                else:
                    for table,fields in (('count_sql_morpheme_words',('version','ordinal','word')),('count_sql_morphemes',('version','ordinal')),('count_sql_words',('version','ordinal'))):
                        deleted=_remove(db,table,fields,'version=?',(version,))
                        if deleted:progress+=len(deleted);break
                    else:
                        db.execute('INSERT OR IGNORE INTO count_sql_garbage_wordsets SELECT wordset FROM count_sql_version_wordsets WHERE version=?',(version,))
                        db.execute('DELETE FROM count_sql_version_wordsets WHERE version=?',(version,))
                        db.execute('DELETE FROM count_sql_versions WHERE id=?',(version,));db.execute('DELETE FROM count_sql_garbage_versions WHERE id=?',(version,));progress+=1
        if not progress:
            row=db.execute('SELECT id FROM count_sql_garbage_wordsets LIMIT 1').fetchone()
            if row:
                ws=row[0]
                used=(db.execute('SELECT 1 FROM count_sql_version_wordsets WHERE wordset=? LIMIT 1',(ws,)).fetchone() or
                      db.execute('SELECT 1 FROM statistics_fact_wordsets WHERE wordset=? LIMIT 1',(ws,)).fetchone())
                if used:
                    db.execute('DELETE FROM count_sql_garbage_wordsets WHERE id=?',(ws,));progress+=1
                else:
                    for table,fields in (('count_sql_wordset_words',('wordset','ordinal')),('count_sql_wordset_forms',('wordset','value'))):
                        deleted=_remove(db,table,fields,'wordset=?',(ws,))
                        if deleted:progress+=len(deleted);break
                    else:
                        db.execute('DELETE FROM count_sql_wordsets WHERE id=?',(ws,));db.execute('DELETE FROM count_sql_garbage_wordsets WHERE id=?',(ws,));progress+=1
        if not progress:
            row=db.execute('SELECT id FROM count_sql_garbage_custom LIMIT 1').fetchone()
            if row:
                custom=row[0]
                for table,fields in (('count_sql_custom_indices',('custom','ordinal','hit')),('count_sql_custom_rows',('custom','ordinal'))):
                    deleted=_remove(db,table,fields,'custom=?',(custom,))
                    if deleted:progress+=len(deleted);break
                else:
                    _nodes(db,'count_sql_values',[custom+':*']);db.execute('DELETE FROM count_sql_garbage_custom WHERE id=?',(custom,));progress+=1
        if not progress:
            generations=db.execute('''SELECT profile,generation FROM count_sql_generations g WHERE NOT EXISTS(
              SELECT 1 FROM temp.count_sql_live l WHERE l.profile=g.profile AND l.generation=g.generation) LIMIT ?''',(BATCH,)).fetchall()
            if generations:
                _nodes(db,'count_sql_values',(r['profile']+':'+str(r['generation']) for r in generations))
                db.executemany('DELETE FROM count_sql_generations WHERE profile=? AND generation=?',(tuple(r) for r in generations));progress+=len(generations)
        if not progress:
            row=db.execute('SELECT table_name,owner FROM count_sql_garbage_nodes LIMIT 1').fetchone()
            if row:
                table,owner=row
                if table not in ('count_sql_values','count_sql_frozen','analysis_native_values'):raise ValueError('无效的分析清理记录')
                where='owner GLOB ?' if owner.endswith(':*') else 'owner=?'
                deleted=_remove(db,table,('owner','node'),where,(owner,));progress+=len(deleted)
                if not deleted:
                    db.execute('DELETE FROM count_sql_garbage_nodes WHERE table_name=? AND owner=?',(table,owner));progress+=1
        removed+=progress
        if not progress:break
    pending=any(db.execute('SELECT 1 FROM '+table+' LIMIT 1').fetchone() for table in ('count_sql_garbage_profiles','count_sql_garbage_custom','count_sql_garbage_versions','count_sql_garbage_wordsets','count_sql_garbage_nodes'))
    pending|=bool(db.execute('''SELECT 1 FROM count_sql_members m WHERE m.finish IS NOT NULL AND NOT EXISTS(
      SELECT 1 FROM temp.count_sql_live l WHERE l.profile=m.profile AND l.generation>=m.start AND l.generation<m.finish) LIMIT 1''').fetchone())
    pending|=bool(db.execute('''SELECT 1 FROM count_sql_items i WHERE i.finish IS NOT NULL AND NOT EXISTS(
      SELECT 1 FROM temp.count_sql_live l WHERE l.profile=i.profile AND l.generation>=i.start AND l.generation<i.finish) LIMIT 1''').fetchone())
    pending|=bool(db.execute('''SELECT 1 FROM count_sql_generations g WHERE NOT EXISTS(
      SELECT 1 FROM temp.count_sql_live l WHERE l.profile=g.profile AND l.generation=g.generation) LIMIT 1''').fetchone())
    return dict(pending=pending,removed=removed)
