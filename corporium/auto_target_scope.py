"""Effective source languages and exact affected morpheme peer groups."""

# Keep id out of the exact seek: the NOCASE listing index covers id, which
# otherwise tempts the planner into a language-wide scan. Fetch nullable ids
# only after the BINARY covering lookup has selected its narrow rowid set.
SMALL_PEERS_SQL='''WITH exact AS MATERIALIZED (
  SELECT k.language_id,k.form,m.rowid rid FROM temp.auto_morpheme_peer_keys k
  CROSS JOIN morphemes m ON m.language_id=k.language_id AND m.form COLLATE BINARY=k.form COLLATE BINARY)
  SELECT e.language_id,e.form FROM exact e CROSS JOIN morphemes m ON m.rowid=e.rid
  GROUP BY e.language_id,e.form HAVING count(m.id)>1'''


def languages(db,lid,text_id):
    result={lid}
    if text_id!='@independent':
        if text_id:
            sql="""SELECT DISTINCT s.language_id FROM texts t CROSS JOIN entries e ON e.text_id=t.id
              CROSS JOIN sentence_text_rows s ON s.kind='corpus' AND s.owner_id=e.id
              WHERE t.language_id=? AND s.language_id<>? AND s.language_id<>'' AND t.id=?"""
            args=[lid,lid,text_id]
        else:
            # Most headers have no override (or explicitly use the base
            # language). Filter them before visiting wide UUID-keyed owners.
            sql="""SELECT DISTINCT s.language_id FROM sentence_text_rows s
              CROSS JOIN entries e ON e.id=s.owner_id CROSS JOIN texts t ON t.id=e.text_id
              WHERE s.kind='corpus' AND s.language_id<>? AND s.language_id<>'' AND t.language_id=?"""
            args=[lid,lid]
        result.update(r[0] for r in db.execute(sql,args))
    if text_id in ('','@independent'):
        result.update(r[0] for r in db.execute("""SELECT DISTINCT s.language_id FROM sentence_text_rows s
          CROSS JOIN dictionary_examples e ON e.id=s.owner_id
          WHERE s.kind='independent' AND s.language_id<>? AND s.language_id<>'' AND e.language_id=?""",(lid,lid)))
    # Code spans may name another workspace language. Retain these targets too,
    # even where the current matcher only uses the sentence's effective language.
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='code_spans'").fetchone():
        condition="p.language_id=?";args=[lid]
        if text_id=='@independent':condition+=" AND p.owner_kind='independent'"
        elif text_id:
            condition+=" AND p.owner_kind='corpus' AND EXISTS(SELECT 1 FROM entries e WHERE e.id=p.record_id AND e.text_id=?)";args.append(text_id)
        result.update(r[0] for r in db.execute("""SELECT DISTINCT c.metadata->>'$.workspace_language_id'
          FROM code_spans p JOIN timeline_codes c ON c.id=p.code_id WHERE """+condition+"""
          AND json_type(c.metadata,'$.workspace_language_id')='text' AND c.metadata->>'$.workspace_language_id'<>''""",args))
    return result


def target_condition(table,languages):
    if languages is None:return '',[]
    values=sorted(languages)
    return (' AND (EXISTS(SELECT 1 FROM '+table+' t WHERE t.id=d.id AND t.language_id IN ('+
            ','.join('?' for _ in values)+')) OR NOT EXISTS(SELECT 1 FROM '+table+' t WHERE t.id=d.id))'),values


def morpheme_peers(db,languages=None):
    db.execute('CREATE TEMP TABLE IF NOT EXISTS auto_morpheme_peers(language_id TEXT,form TEXT,PRIMARY KEY(language_id,form)) WITHOUT ROWID')
    db.execute('DELETE FROM temp.auto_morpheme_peers')
    condition,args=target_condition('morphemes',languages)
    dirty=list(db.execute("SELECT d.id FROM auto_match_dirty d WHERE d.kind='morpheme'"+condition+' LIMIT 51',args))
    if not dirty:return
    if len(dirty)<=50:
        db.execute('CREATE TEMP TABLE IF NOT EXISTS auto_morpheme_peer_keys(language_id TEXT,form TEXT,PRIMARY KEY(language_id,form)) WITHOUT ROWID')
        db.execute('DELETE FROM temp.auto_morpheme_peer_keys')
        db.executemany('''INSERT OR IGNORE INTO temp.auto_morpheme_peer_keys SELECT language_id,form FROM morphemes
          WHERE id=? AND language_id IS NOT NULL AND form IS NOT NULL''',dirty)
        db.execute('INSERT INTO temp.auto_morpheme_peers '+SMALL_PEERS_SQL)
    else:
        where='language_id IS NOT NULL AND form IS NOT NULL';args=[]
        if languages is not None:
            args=sorted(languages);where+=' AND language_id IN ('+','.join('?' for _ in args)+')'
        db.execute('INSERT INTO temp.auto_morpheme_peers SELECT language_id,form FROM morphemes WHERE '+where+
                   ' GROUP BY language_id,form COLLATE BINARY HAVING count(id)>1',args)
