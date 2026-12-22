"""Typed, shared dictionary expressions. They are not corpus occurrences.

Only HTTP and portable bundles use dictionaries/JSON. Research text and stable
references live in the tables below; expression edits never synchronize words.
"""
import uuid
import unicodedata

TABLES = ('dictionary_expressions', 'expression_owners', 'expression_evidence',
          'expression_writings', 'expression_tags')
CATEGORIES = {'unspecified': ('未分类', 'Unclassified'), 'collocation': ('搭配', 'Collocation'),
              'fixed': ('固定表达', 'Fixed expression'), 'idiom': ('习语', 'Idiom'),
              'pattern': ('表达格式', 'Pattern'), 'other': ('其他', 'Other')}
FIELDS = {'form': '表达形式', 'meaning': '表达释义', 'category': '表达类别',
          'notes': '表达备注', 'source': '表达来源',
          'tags': '表达使用标签', 'writings': '表达书写形式', 'evidence': '表达例证数量'}
SCALARS = ('form', 'meaning', 'category', 'notes', 'source',
           'reference_id', 'reference_usage_id', 'reference_sense_id')


def needed(db):
    return not db.execute("SELECT 1 FROM sqlite_master WHERE name='dictionary_expressions'").fetchone() or usage_column(db)


def usage_column(db):
    return any(r[1]=='usage_note' for r in db.execute('PRAGMA table_info(dictionary_expressions)'))


def retire_usage(db):
    """Remove the retired scalar in one transaction; never rewrite old history.

    Startup takes a complete snapshot before calling initialize() on old files.
    The guarded ALTER keeps rowids, stable references and all remaining values.
    """
    if not usage_column(db):return False
    if not db.in_transaction:db.execute('BEGIN IMMEDIATE')
    db.execute('SAVEPOINT expression_without_usage')
    try:
        # This generated guard names every scalar, including the retired one.
        # Unknown dependencies are not discarded: ALTER fails and rolls back.
        db.execute('DROP TRIGGER IF EXISTS save_validation_watch_dictionary_expressions_update')
        db.execute('ALTER TABLE dictionary_expressions DROP COLUMN usage_note')
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='save_validation_state'").fetchone():
            from corporium import save_validation
            save_validation.initialize(db)
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='read_view_tokens'").fetchone():
            db.execute("UPDATE read_view_tokens SET token=randomblob(16) WHERE domain='dictionary'")
        db.execute('RELEASE expression_without_usage')
    except BaseException:
        db.execute('ROLLBACK TO expression_without_usage');db.execute('RELEASE expression_without_usage')
        raise
    return True


def initialize(db):
    # execute(), not executescript(): upgrades must stay inside their transaction.
    statements = [
        '''CREATE TABLE IF NOT EXISTS dictionary_expressions(
          id TEXT PRIMARY KEY,language_id TEXT NOT NULL,form TEXT NOT NULL DEFAULT '',
          meaning TEXT NOT NULL DEFAULT '',category TEXT NOT NULL DEFAULT 'unspecified',
          notes TEXT NOT NULL DEFAULT '',source TEXT NOT NULL DEFAULT '',
          reference_id TEXT NOT NULL DEFAULT '',reference_usage_id TEXT NOT NULL DEFAULT '',
          reference_sense_id TEXT NOT NULL DEFAULT '',revision INTEGER NOT NULL DEFAULT 1)''',
        '''CREATE TABLE IF NOT EXISTS expression_owners(
          id TEXT PRIMARY KEY,language_id TEXT NOT NULL,expression_id TEXT NOT NULL,target_id TEXT NOT NULL,
          usage_id TEXT NOT NULL DEFAULT '',sense_id TEXT NOT NULL DEFAULT '',notes TEXT NOT NULL DEFAULT '',
          position INTEGER NOT NULL DEFAULT 0,revision INTEGER NOT NULL DEFAULT 1,
          UNIQUE(expression_id,target_id,usage_id,sense_id))''',
        '''CREATE TABLE IF NOT EXISTS expression_evidence(
          id TEXT PRIMARY KEY,language_id TEXT NOT NULL,expression_id TEXT NOT NULL,
          kind TEXT NOT NULL,record_id TEXT NOT NULL,notes TEXT NOT NULL DEFAULT '',revision INTEGER NOT NULL DEFAULT 1,
          UNIQUE(expression_id,kind,record_id))''',
        '''CREATE TABLE IF NOT EXISTS expression_writings(
          id TEXT PRIMARY KEY,language_id TEXT NOT NULL,expression_id TEXT NOT NULL,
          type_id TEXT NOT NULL,text TEXT NOT NULL,position INTEGER NOT NULL DEFAULT 0,revision INTEGER NOT NULL DEFAULT 1)''',
        '''CREATE TABLE IF NOT EXISTS expression_tags(
          id TEXT PRIMARY KEY,language_id TEXT NOT NULL,expression_id TEXT NOT NULL,
          type TEXT NOT NULL,value TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',position INTEGER NOT NULL DEFAULT 0,
          revision INTEGER NOT NULL DEFAULT 1)''',
        'CREATE INDEX IF NOT EXISTS expressions_language ON dictionary_expressions(language_id,id)',
        'CREATE INDEX IF NOT EXISTS expressions_reference ON dictionary_expressions(reference_id)',
        'CREATE INDEX IF NOT EXISTS expressions_owner_target ON expression_owners(target_id,position,id)',
        'CREATE INDEX IF NOT EXISTS expressions_evidence_source ON expression_evidence(kind,record_id)',
        'CREATE INDEX IF NOT EXISTS expressions_writing_source ON expression_writings(type_id)',
    ]
    for table in TABLES[1:]:
        statements.append(f'CREATE INDEX IF NOT EXISTS {table}_expression ON {table}(expression_id)')
    for sql in statements:db.execute(sql)
    retire_usage(db)


def text(value):
    if not isinstance(value, str) or len(value)>100000:raise ValueError('表达字段应为不超过100000字的文本')
    return value


def target(db, lid, xid, usage='', sense=''):
    from corporium.dictionary_rows import targets
    row=targets(db,[xid]).get(xid)
    if not row or row['language_id']!=lid:raise ValueError('表达关联的条目不存在或不属于当前语言')
    from corporium import lexicon
    lexicon.selection(row['body'],usage or None,sense or None)
    return row


def require(db,lid,xid):
    row=db.execute("SELECT * FROM dictionary_expressions WHERE id=? AND (?='all' OR language_id=?)",(xid,lid,lid)).fetchone()
    if not row:raise ValueError('表达已不存在或不属于当前语言')
    return dict(row)


def revision(row, request):
    if row['revision']!=request.get('revision'):raise ValueError('表达已被修改，请保留草稿并重新加载后重试')


def resolved(db,rows):
    """Bounded read: inherited definitions are display values, never written back."""
    from corporium.dictionary_rows import targets
    ids={r['reference_id'] for r in rows if r['reference_id']}
    refs=targets(db,list(ids)) if ids else {}
    for row in rows:
        row['display_form']=row['form'];row['display_meaning']=row['meaning']
        if row['reference_id']:
            ref=refs.get(row['reference_id'])
            if not ref:raise ValueError('表达引用的词条已不存在')
            from corporium import lexicon
            usage,sense=lexicon.selection(ref['body'],row['reference_usage_id'] or None,row['reference_sense_id'] or None)
            senses=[sense] if sense else (usage or {}).get('senses',[]) if usage else [s for u in ref['body'].get('usages',[]) for s in u.get('senses',[])]
            row['display_form']=ref['headword']
            row['display_meaning']='；'.join(dict.fromkeys(s.get('definition') or s.get('short_gloss','') for s in senses))
    return rows


def details(db,rows):
    if not rows:return rows
    resolved(db,rows);byid={r['id']:r for r in rows};ids=list(byid);marks=','.join('?' for _ in ids)
    names={'expression_owners':'owners','expression_evidence':'evidence','expression_writings':'writings','expression_tags':'tags'}
    for key in names.values():
        for r in rows:r[key]=[]
    for table,key in names.items():
        order='position,id' if table!='expression_evidence' else 'id'
        for row in db.execute(f'SELECT * FROM {table} WHERE expression_id IN ({marks}) ORDER BY {order}',ids):byid[row['expression_id']][key].append(dict(row))
    owner_ids={o['target_id'] for r in rows for o in r['owners']}
    from corporium.dictionary_rows import targets
    owners=targets(db,list(owner_ids)) if owner_ids else {}
    for r in rows:
        for o in r['owners']:
            t=owners.get(o['target_id']);o['headword']=t['headword'] if t else ''
        for e in r['evidence']:
            scalar=db.execute('SELECT original,ipa,translation FROM sentence_text_rows WHERE kind=? AND owner_id=?',(e['kind'],e['record_id'])).fetchone()
            if scalar:e.update(preview=(scalar['ipa'] or scalar['original'] or '')[:500],translation=(scalar['translation'] or '')[:500])
    return rows


def listing(db,lid,q):
    from corporium import read_views
    snapshot=read_views.token(db,'dictionary')
    page=max(1,int(q.get('page',1)));size=20;args=[];where=[]
    if lid!='all':where.append('e.language_id=?');args.append(lid)
    if q.get('target'):
        if lid=='all':raise ValueError('请先选择一种语言')
        target(db,lid,q['target'])
        where.append('EXISTS(SELECT 1 FROM expression_owners o WHERE o.expression_id=e.id AND o.target_id=?)');args.append(q['target'])
        if q.get('grouped')=='1':return sense_groups(db,lid,q['target'],snapshot)
        if 'sense_id' in q:
            if q['sense_id']:
                where.append('EXISTS(SELECT 1 FROM expression_owners o WHERE o.expression_id=e.id AND o.target_id=? AND o.usage_id=? AND o.sense_id=?)');args.extend((q['target'],q.get('usage_id',''),q['sense_id']))
            else:
                where.append("EXISTS(SELECT 1 FROM expression_owners o WHERE o.expression_id=e.id AND o.target_id=? AND (o.usage_id='' OR o.sense_id=''))");args.append(q['target'])
    if q.get('category'):
        where.append('e.category=?');args.append(q['category'])
    sql='SELECT e.* FROM dictionary_expressions e'+(' WHERE '+' AND '.join(where) if where else '')
    if q.get('q','').strip():
        ids=Search(db,lid).find(q['q'])
        where.append('e.id IN (SELECT id FROM temp.expression_hits)')
        db.execute('CREATE TEMP TABLE IF NOT EXISTS expression_hits(id TEXT PRIMARY KEY) WITHOUT ROWID');db.execute('DELETE FROM expression_hits')
        db.executemany('INSERT INTO expression_hits VALUES(?)',[(x,) for x in ids])
        sql='SELECT e.* FROM dictionary_expressions e WHERE '+' AND '.join(where)
    total=db.execute('SELECT count(*) FROM ('+sql+')',args).fetchone()[0]
    pages=max(1,(total+size-1)//size);page=min(page,pages)
    rows=[dict(r) for r in db.execute(sql+' ORDER BY e.rowid LIMIT ? OFFSET ?',(*args,size,(page-1)*size))]
    return dict(items=details(db,rows),total=total,page=page,pages=pages,snapshot=snapshot.hex() if snapshot else None)


def sense_groups(db,lid,target_id,snapshot):
    """First pages for occupied senses in one request; empty senses need no read."""
    groups=[];records={}
    for usage,sense in db.execute("SELECT DISTINCT CASE WHEN usage_id<>'' AND sense_id<>'' THEN usage_id ELSE '' END,CASE WHEN usage_id<>'' AND sense_id<>'' THEN sense_id ELSE '' END FROM expression_owners WHERE target_id=?",(target_id,)).fetchall():
        data=listing(db,lid,dict(target=target_id,usage_id=usage,sense_id=sense))
        for item in data['items']:records[item['id']]=item
        groups.append(dict(usage_id=usage,sense_id=sense,ids=[r['id'] for r in data['items']],total=data['total'],page=data['page'],pages=data['pages']))
    # The materialized rows contain only each sense's first page. Count stable
    # expression identities across the whole entry, including shared senses.
    total=db.execute('SELECT count(DISTINCT expression_id) FROM expression_owners WHERE target_id=?',(target_id,)).fetchone()[0]
    return dict(groups=groups,items=list(records.values()),total=total,snapshot=snapshot.hex() if snapshot else None)


def stats(db,lid):
    args=() if lid=='all' else (lid,);where='' if lid=='all' else ' WHERE language_id=?'
    counts=dict(db.execute('SELECT category,count(*) FROM dictionary_expressions'+where+' GROUP BY category',args))
    return dict(total=sum(counts.values()),categories=counts,
        entries=db.execute('SELECT count(DISTINCT target_id) FROM expression_owners'+where,args).fetchone()[0],
        evidenced=db.execute('SELECT count(DISTINCT expression_id) FROM expression_evidence'+where,args).fetchone()[0],
        references=db.execute("SELECT count(*) FROM dictionary_expressions WHERE reference_id<>''"+(' AND language_id=?' if lid!='all' else ''),args).fetchone()[0])


def child_rows(db,table,xid,rows,fields,lid):
    if not isinstance(rows,list) or len(rows)>1000:raise ValueError('表达的关联或附加项目过多')
    old={r['id']:dict(r) for r in db.execute('SELECT rowid,* FROM '+table+' WHERE expression_id=?',(xid,))};seen=set();prepared=[]
    # Validate every supplied identity before coalescing logical owners. A bad
    # identity must not disappear inside an otherwise valid duplicate group.
    for value in rows:
        if not isinstance(value,dict):raise ValueError('表达附加项目格式无效')
        rid=value.get('id') or str(uuid.uuid4())
        if rid in seen or rid not in old and value.get('id'):raise ValueError('表达附加项目身份无效或重复')
        seen.add(rid);row={k:text(value.get(k,'')) for k in fields}
        # Empty optional editor rows are placeholders, not invalid research
        # records. Check their identities first; keep any substantive tag note.
        if table=='expression_tags' and not (row['value'].strip() or row['note'].strip()):continue
        if table=='expression_writings' and not row['text'].strip():continue
        row['id']=rid;prepared.append(row)
    unique_fields={'expression_owners':('target_id','usage_id','sense_id'),
                   'expression_evidence':('kind','record_id')}.get(table,())
    scope=lambda row:tuple(row[k] for k in unique_fields)
    if table=='expression_owners':
        groups={}
        for row in prepared:groups.setdefault(scope(row),[]).append(row)
        prepared=[]
        for key,group in groups.items():
            # Keep a persisted destination identity if present; otherwise keep
            # the old (possibly unassigned) owner instead of a new UI link.
            kept=next((r for r in group if r['id'] in old and scope(old[r['id']])==key),None)
            kept=kept or next((r for r in group if r['id'] in old),group[0])
            notes=dict.fromkeys(r['notes'] for r in group if r['notes'])
            prepared.append({**kept,'notes':text('\n\n'.join(notes))})
    seen={row['id'] for row in prepared};changed=[]
    for pos,row in enumerate(prepared):
        rid=row['id'];row.update(language_id=lid,expression_id=xid)
        if table!='expression_evidence':row['position']=pos
        before=old.get(rid);row['revision']=before['revision'] if before else 1
        if before and all(before[k]==v for k,v in row.items()):continue
        if before:row['revision']+=1;row['rowid']=before['rowid']
        changed.append(row)
    # Remove retired/key-changing rows before inserts or updates. The final
    # graph can be unique even when updating it in input order is not (swaps,
    # or moving onto a scope whose previous owner is removed by this save).
    removed=old.keys()-seen
    if unique_fields:removed|={r['id'] for r in changed if r['id'] in old and scope(r)!=scope(old[r['id']])}
    for rid in removed:db.execute('DELETE FROM '+table+' WHERE id=?',(rid,))
    # Reinsert preserved rowids before new rows can claim a vacated rowid.
    for row in sorted(changed,key=lambda r:r['id'] not in old):
        columns=','.join(row);marks=','.join('?' for _ in row)
        db.execute(f'INSERT INTO {table}({columns}) VALUES({marks}) ON CONFLICT(id) DO UPDATE SET '+','.join(k+'=excluded.'+k for k in row if k!='id'),tuple(row.values()))


def mutate(db,lid,action,b):
    if lid=='all':raise ValueError('请先选择一种语言')
    old=require(db,lid,b['id']) if b.get('id') else None
    if old:revision(old,b)
    if action=='delete':
        if not old or b.get('confirmed') is not True:raise ValueError('请确认删除表达及其所有引用')
        for table in reversed(TABLES[1:]):db.execute('DELETE FROM '+table+' WHERE expression_id=?',(old['id'],))
        db.execute('DELETE FROM dictionary_expressions WHERE id=?',(old['id'],));return {'ok':True}
    if action!='save':raise ValueError('未知表达操作')
    row={k:text(b.get(k,(old or {}).get(k,'unspecified' if k=='category' else ''))) for k in SCALARS}
    if row['category'] not in CATEGORIES:raise ValueError('表达类别无效')
    if row['reference_id']:
        ref=target(db,lid,row['reference_id'],row['reference_usage_id'],row['reference_sense_id'])
        if ref['body'].get('entry_type')!='expression':raise ValueError('请选择类型为固定表达的词条')
        row['form']=row['meaning']=''
    elif not row['form'].strip():raise ValueError('请填写表达形式')
    elif row['reference_usage_id'] or row['reference_sense_id']:raise ValueError('请先选择引用的固定表达词条')
    xid=old['id'] if old else str(uuid.uuid4());row.update(id=xid,language_id=lid,revision=old['revision'] if old else 1)
    # Children are authoritative too; a changed child bumps the parent revision.
    before_changes=db.total_changes
    if not old:
        db.execute('INSERT INTO dictionary_expressions('+','.join(row)+') VALUES('+','.join('?' for _ in row)+')',tuple(row.values()))
    configs=[('owners','expression_owners',('target_id','usage_id','sense_id','notes')),
             ('evidence','expression_evidence',('kind','record_id','notes')),
             ('writings','expression_writings',('type_id','text')),
             ('tags','expression_tags',('type','value','note'))]
    for key,table,fields in configs:
        if key in b:child_rows(db,table,xid,b[key],fields,lid)
    if not db.execute('SELECT 1 FROM expression_owners WHERE expression_id=?',(xid,)).fetchone():raise ValueError('表达至少需要关联一个词典条目')
    # Historical whole-entry links remain readable/importable/undoable, but an
    # explicit save must resolve every owner to a stable sense. Never guess one.
    if db.execute("SELECT 1 FROM expression_owners WHERE expression_id=? AND (usage_id='' OR sense_id='')",(xid,)).fetchone():raise ValueError('请为每处表达归属选择具体义项')
    if old and (db.total_changes!=before_changes or any(row[k]!=old[k] for k in SCALARS)):
        row['revision']+=1
        db.execute('UPDATE dictionary_expressions SET '+','.join(k+'=?' for k in row if k!='id')+' WHERE id=?',tuple(v for k,v in row.items() if k!='id')+(xid,))
    validate(db,[xid])
    return details(db,[require(db,lid,xid)])[0]


def save_embedded(db,lid,request,parent):
    """Save all local drafts in the parent's existing transaction/history."""
    if '_expressions' not in request:return
    drafts=request['_expressions']
    if not isinstance(drafts,list) or not drafts:raise ValueError('表达草稿列表无效')
    seen=set()
    for draft in drafts:
        if not isinstance(draft,dict):raise ValueError('表达草稿格式无效')
        xid=draft.get('id')
        if xid:
            if not isinstance(xid,str) or xid in seen:raise ValueError('同一表达不能重复提交草稿')
            seen.add(xid)
        owners=draft.get('owners',[])
        linked=isinstance(owners,list) and any(isinstance(o,dict) and o.get('target_id')==parent['id'] for o in owners)
        if not linked and xid:
            linked=db.execute('SELECT 1 FROM expression_owners WHERE expression_id=? AND target_id=?',(xid,parent['id'])).fetchone()
        if not linked:raise ValueError('表达草稿不属于当前词典条目')
    # Do not commit here. The parent route/task owns rollback and one undo record.
    parent['_expressions_saved']=[mutate(db,lid,'save',draft)['id'] for draft in drafts]


def validate(db,ids=None):
    if needed(db):return
    if ids is None:
        for table in TABLES[1:]:
            if db.execute('SELECT 1 FROM '+table+' c LEFT JOIN dictionary_expressions e ON e.id=c.expression_id WHERE e.id IS NULL LIMIT 1').fetchone():raise ValueError('表达存在失效的附属记录')
        ids=[r[0] for r in db.execute('SELECT id FROM dictionary_expressions')]
    for xid in ids:
        row=db.execute('SELECT * FROM dictionary_expressions WHERE id=?',(xid,)).fetchone()
        if row is None:
            if any(db.execute('SELECT 1 FROM '+t+' WHERE expression_id=?',(xid,)).fetchone() for t in TABLES[1:]):raise ValueError('表达存在失效的附属记录')
            continue
        lid=row['language_id']
        if not db.execute('SELECT 1 FROM languages WHERE id=?',(lid,)).fetchone():raise ValueError('表达所属语言不存在')
        if row['category'] not in CATEGORIES or not (row['form'].strip() or row['reference_id']):raise ValueError('表达形式或类别无效')
        owners=db.execute('SELECT * FROM expression_owners WHERE expression_id=?',(xid,)).fetchall()
        if not owners:raise ValueError('表达至少需要关联一个词典条目')
        if row['reference_id']:
            ref=target(db,lid,row['reference_id'],row['reference_usage_id'],row['reference_sense_id'])
            if ref['body'].get('entry_type')!='expression':raise ValueError('表达引用的词条必须保留固定表达类型')
        for o in owners:
            try:target(db,lid,o['target_id'],o['usage_id'],o['sense_id'])
            except ValueError:raise ValueError('条目或义项仍被搭配与表达引用，请先调整表达归属') from None
        for table in TABLES[1:]:
            if db.execute('SELECT 1 FROM '+table+' WHERE expression_id=? AND language_id<>?',(xid,lid)).fetchone():raise ValueError('表达附属记录的语言不一致')
        for e in db.execute('SELECT * FROM expression_evidence WHERE expression_id=?',(xid,)):
            if e['kind']=='corpus':
                from corporium import sentence_rows
                source=sentence_rows.one(db,'corpus',e['record_id'])
                language=db.execute('SELECT t.language_id FROM entries e JOIN texts t ON t.id=e.text_id WHERE e.id=?',(e['record_id'],)).fetchone()
                valid=source is not None and language and (source.get('language_id') or language[0])==lid
            elif e['kind']=='independent':valid=db.execute('SELECT 1 FROM dictionary_examples WHERE id=? AND language_id=?',(e['record_id'],lid)).fetchone()
            else:valid=False
            if not valid:raise ValueError('表达例证不存在或所属语言已变化，请先解除引用')
        for w in db.execute('SELECT * FROM expression_writings WHERE expression_id=?',(xid,)):
            if not w['text'].strip() or not db.execute('SELECT 1 FROM writing_types WHERE id=? AND language_id=?',(w['type_id'],lid)).fetchone():raise ValueError('表达书写类型已不存在或内容为空')
        for t in db.execute('SELECT * FROM expression_tags WHERE expression_id=?',(xid,)):
            if not t['type'].strip() or not t['value'].strip():raise ValueError('请填写表达使用标签的类型和内容')


def validate_changes(db,changes):
    ids=set()
    for (table,rid),(before,after) in changes.items():
        if table not in {*TABLES,'lexemes','morphemes','entries','dictionary_examples','writing_types','languages','texts'}:continue
        if before==after:continue
        rows=[r for r in (before,after) if r]
        rid=rows[0]['id']
        if table=='dictionary_expressions':ids.add(rid)
        elif table in TABLES:ids.update(r['expression_id'] for r in rows)
        elif table in ('lexemes','morphemes'):
            ids.update(r[0] for r in db.execute('SELECT expression_id FROM expression_owners WHERE target_id=? UNION SELECT id FROM dictionary_expressions WHERE reference_id=?',(rid,rid)))
        elif table in ('entries','dictionary_examples'):
            kind='corpus' if table=='entries' else 'independent'
            ids.update(r[0] for r in db.execute('SELECT expression_id FROM expression_evidence WHERE kind=? AND record_id=?',(kind,rid)))
        elif table=='writing_types':ids.update(r[0] for r in db.execute('SELECT expression_id FROM expression_writings WHERE type_id=?',(rid,)))
        elif table=='texts':ids.update(r[0] for r in db.execute("SELECT v.expression_id FROM expression_evidence v JOIN entries e ON e.id=v.record_id WHERE v.kind='corpus' AND e.text_id=?",(rid,)))
        elif table=='languages':ids.update(r[0] for r in db.execute('SELECT id FROM dictionary_expressions WHERE language_id=?',(rid,)))
    validate(db,ids)


def copy_owner(db,source,dest,identities):
    for r in db.execute('SELECT * FROM expression_owners WHERE target_id=?',(source,)).fetchall():
        row=dict(r);row.update(id=str(uuid.uuid4()),target_id=dest,usage_id=identities.get(row['usage_id'],row['usage_id']),sense_id=identities.get(row['sense_id'],row['sense_id']),revision=1)
        db.execute('INSERT INTO expression_owners('+','.join(row)+') VALUES('+','.join('?' for _ in row)+')',tuple(row.values()))
        db.execute('UPDATE dictionary_expressions SET revision=revision+1 WHERE id=?',(row['expression_id'],))


def export_bundle(db,lid):
    return {'expression_version':2,**{t:[dict(r) for r in db.execute('SELECT * FROM '+t+' WHERE language_id=?',(lid,))] for t in TABLES}}


def import_bundle(db,bundle,language_map,targets,subparts,entries,examples,types):
    if bundle.get('expression_version',1) not in (1,2):raise ValueError('表达交换格式较新，请更新 Corporium 后导入')
    mapping={r['id']:str(uuid.uuid4()) for r in bundle.get(TABLES[0],[])}
    def target_fields(row,field,usage,sense):
        old=row[field]
        if not old:return
        if old not in targets:raise ValueError('表达缺少关联词典条目')
        row[field]=targets[old]
        for key in (usage,sense):
            if row[key]:
                if (old,row[key]) not in subparts:raise ValueError('表达缺少关联义项')
                row[key]=subparts[(old,row[key])]
    for table in TABLES:
        for raw in bundle.get(table,[]):
            columns=[r[1] for r in db.execute('PRAGMA table_info('+table+')')]
            row={k:raw[k] for k in columns}
            row['language_id']=language_map[row['language_id']];row['revision']=1
            if table==TABLES[0]:
                row['id']=mapping[row['id']];target_fields(row,'reference_id','reference_usage_id','reference_sense_id')
            else:
                row['id']=str(uuid.uuid4());row['expression_id']=mapping[row['expression_id']]
                if table=='expression_owners':target_fields(row,'target_id','usage_id','sense_id')
                elif table=='expression_evidence':row['record_id']=(entries if row['kind']=='corpus' else examples)[row['record_id']]
                elif table=='expression_writings':row['type_id']=types[row['type_id']]
            db.execute('INSERT INTO '+table+'('+','.join(row)+') VALUES('+','.join('?' for _ in row)+')',tuple(row.values()))
    validate(db,mapping.values())
    return mapping


def retarget(db,old,new,mapping):
    """Merging retains expressions and maps their stable sense ownership."""
    for r in db.execute('SELECT * FROM expression_owners WHERE target_id=?',(old,)).fetchall():
        usage=mapping.get(r['usage_id'],r['usage_id']);sense=mapping.get(r['sense_id'],r['sense_id'])
        existing=db.execute('SELECT * FROM expression_owners WHERE expression_id=? AND target_id=? AND usage_id=? AND sense_id=?',(r['expression_id'],new,usage,sense)).fetchone()
        if existing:
            notes='\n'.join(dict.fromkeys(x for x in (existing['notes'],r['notes']) if x))
            db.execute('UPDATE expression_owners SET notes=?,revision=revision+1 WHERE id=?',(notes,existing['id']))
            db.execute('DELETE FROM expression_owners WHERE id=?',(r['id'],))
        else:db.execute('UPDATE expression_owners SET target_id=?,usage_id=?,sense_id=?,revision=revision+1 WHERE id=?',(new,usage,sense,r['id']))
        db.execute('UPDATE dictionary_expressions SET revision=revision+1 WHERE id=?',(r['expression_id'],))
    for r in db.execute('SELECT * FROM dictionary_expressions WHERE reference_id=?',(old,)).fetchall():
        db.execute('UPDATE dictionary_expressions SET reference_id=?,reference_usage_id=?,reference_sense_id=?,revision=revision+1 WHERE id=?',(new,mapping.get(r['reference_usage_id'],r['reference_usage_id']),mapping.get(r['reference_sense_id'],r['reference_sense_id']),r['id']))


class Search:
    """Scan only expression scalar rows; never serialize the dictionary or sentences."""
    def __init__(self,db,lid):
        self.items={};self.owners={}
        args=() if lid=='all' else (lid,);where='' if lid=='all' else ' WHERE language_id=?'
        rows=[dict(r) for r in db.execute('SELECT * FROM dictionary_expressions'+where,args)]
        for start in range(0,len(rows),100):resolved(db,rows[start:start+100])
        for r in rows:
            values={k:[r[k]] for k in FIELDS if k in r}
            values.update(form=[r['display_form']],meaning=[r['display_meaning']],category=[r['category'],*CATEGORIES.get(r['category'],())])
            self.items[r['id']]=values
        for table,field,columns in [('expression_tags','tags',('type','value','note')),('expression_writings','writings',('text',))]:
            for r in db.execute('SELECT * FROM '+table+where,args):
                if r['expression_id'] in self.items:self.items[r['expression_id']].setdefault(field,[]).extend(r[k] for k in columns)
        for xid,n in db.execute('SELECT expression_id,count(*) FROM expression_evidence'+where+' GROUP BY expression_id',args):
            if xid in self.items:self.items[xid]['evidence']=[str(n)]
        for r in db.execute('SELECT target_id,expression_id FROM expression_owners'+where,args):self.owners.setdefault(r['target_id'],set()).add(r['expression_id'])
    @staticmethod
    def match(doc,field,op,value,case=False):
        def norm(v):
            v=unicodedata.normalize('NFC',v)
            return v if case else v.casefold()
        values=[norm(v) for v in (doc.get(field,[]) if field!='all' else [v for vals in doc.values() for v in vals]) if v.strip()];q=norm(value.strip())
        if op=='empty':return not values
        if op=='present':return bool(values)
        if op=='not_contains':return not any(q in v for v in values)
        return any(v==q if op=='exact' else v.startswith(q) if op=='prefix' else v.endswith(q) if op=='suffix' else q in v for v in values)
    def find(self,q,case=False):return {x for x,d in self.items.items() if self.match(d,'all','contains',q,case)}
    def check(self,owner,conditions,case=False,any_=False,required=None):
        docs=[self.items[x] for x in self.owners.get(owner,()) if x in self.items]
        if not docs:docs=[{}]
        if required:docs=[d for d in docs if self.match(d,required['field'].removeprefix('expressions.'),'contains',required['value'],case)]
        return any((any if any_ else all)(self.match(d,c['field'].removeprefix('expressions.'),c.get('op','contains'),c.get('value',''),case) for c in conditions) for d in docs)


def union_predicate(db,lid,spec,query,predicate):
    if predicate is None or not query.strip() or (spec or {}).get('scope','all')!='all' or (spec or {}).get('field','all')!='all' or (spec or {}).get('conditions') or (spec or {}).get('class_id'):return predicate
    search=Search(db,lid);hits=search.find(query,(spec or {}).get('case',False))
    ids=[x for x,expressions in search.owners.items() if expressions&hits]
    if not ids:return predicate
    db.execute('CREATE TEMP TABLE IF NOT EXISTS expression_target_hits(id TEXT PRIMARY KEY) WITHOUT ROWID');db.execute('DELETE FROM expression_target_hits')
    db.executemany('INSERT INTO expression_target_hits VALUES(?)',[(x,) for x in ids])
    sql,args=predicate
    return (sql+" UNION SELECT 'lexeme',l.id FROM expression_target_hits h JOIN lexemes l ON l.id=h.id UNION SELECT 'morpheme',m.id FROM expression_target_hits h JOIN morphemes m ON m.id=h.id",args)


def snippets(db,lid,items,query):
    if not query.strip() or not items:return
    search=Search(db,lid);hits=search.find(query)
    for r in items:
        matched=search.owners.get(r['id'],set())&hits
        if matched:r['expression_match']=[dict(id=x,form=search.items[x]['form'][0]) for x in sorted(matched)[:3]]


def predicate(db,lid,spec,query):
    """Expression-only filters return IDs without loading every dictionary body."""
    s=spec or {}
    if not isinstance(s,dict) or s.get('scope','all')!='all' or s.get('class_id'):return None
    cs=s.get('conditions',[]);field=s.get('field','all')
    if not isinstance(field,str):return None
    if not isinstance(cs,list) or len(cs)>50 or s.get('combine','all') not in ('all','any') or type(s.get('case',False)) is not bool:return None
    if not cs and not query.strip():return None
    if query.strip() and not field.startswith('expressions.'):return None
    valid={'expressions.'+k for k in FIELDS}
    if field not in valid|{'all'}:return None
    if any(not isinstance(c,dict) or c.get('field') not in valid or c.get('op','contains') not in ('contains','exact','prefix','suffix','empty','present','not_contains') or not isinstance(c.get('value',''),str) or c.get('op','contains') not in ('empty','present') and not c.get('value','').strip() for c in cs):return None
    search=Search(db,lid)
    def matches(d):return (not query.strip() or search.match(d,field.removeprefix('expressions.'),'contains',query,s.get('case',False))) and (not cs or (any if s.get('combine')=='any' else all)(search.match(d,c['field'][12:],c.get('op','contains'),c.get('value',''),s.get('case',False)) for c in cs))
    matching={x for x,d in search.items.items() if matches(d)}
    hits=[(owner,) for owner,ids in search.owners.items() if ids&matching]
    db.execute('CREATE TEMP TABLE IF NOT EXISTS expression_filter_hits(id TEXT PRIMARY KEY) WITHOUT ROWID');db.execute('DELETE FROM expression_filter_hits')
    db.executemany('INSERT INTO expression_filter_hits VALUES(?)',hits)
    # Missing-value filters include entries with no expression, using SQL sets.
    if matches({}):
        for table in ('lexemes','morphemes'):
            db.execute(f"INSERT OR IGNORE INTO expression_filter_hits SELECT id FROM {table} t WHERE (?='all' OR language_id=?) AND NOT EXISTS(SELECT 1 FROM expression_owners o WHERE o.target_id=t.id)",(lid,lid))
    return "SELECT 'lexeme' kind,l.id record_id FROM expression_filter_hits h JOIN lexemes l ON l.id=h.id UNION ALL SELECT 'morpheme',m.id FROM expression_filter_hits h JOIN morphemes m ON m.id=h.id",[]
