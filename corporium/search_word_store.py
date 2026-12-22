"""Typed, source-sharing effective-word recipes for disposable search indexes."""
from hashlib import sha256
import json
from corporium import native_projection as projection
from corporium import word_values

TABLES=('gloss_search_inputs','gloss_search_bindings','gloss_search_input_values','gloss_search_output_values')
FIELDS=('unit_key','meaning_id','mode','override_text','pattern','revision','source_binding_revision','source_meaning_revision','source_hash')

def initialize(db):
    db.execute('''CREATE TABLE IF NOT EXISTS gloss_search_inputs(
      recipe INTEGER PRIMARY KEY,present INTEGER,form_kind TEXT,gloss_kind TEXT,punctuation INTEGER,punctuation_form TEXT,
      source_root INTEGER,analysis_root INTEGER)''')
    db.execute('''CREATE TABLE IF NOT EXISTS gloss_search_bindings(
      recipe INTEGER,ordinal INTEGER,unit_key TEXT,meaning_id TEXT,mode TEXT,override_text TEXT,pattern TEXT,
      revision INTEGER,source_binding_revision INTEGER,source_meaning_revision INTEGER,source_hash TEXT,
      PRIMARY KEY(recipe,ordinal)) WITHOUT ROWID''')
    for table in TABLES[2:]:projection.initialize(db,table)

def digest(value):return sha256(repr(projection.freeze(value)).encode('utf8')).hexdigest()

def insert(db,identity,content,form,gloss,bindings):
    row=db.execute('SELECT id FROM gloss_search_recipes WHERE identity=?',(identity,)).fetchone()
    if row:return row[0],False
    key=db.execute('''INSERT INTO gloss_search_recipes(identity,content,source_form,source_gloss)
                      VALUES(?,?,?,?)''',(identity,content,form,gloss)).lastrowid
    db.executemany('INSERT INTO gloss_search_bindings VALUES('+','.join('?' for _ in range(11))+')',
        ((key,i,*(r[field] if field in r.keys() else None for field in FIELDS)) for i,r in enumerate(bindings)))
    db.executemany('INSERT INTO gloss_search_dependencies VALUES(?,?)',((mid,key) for mid in {r['meaning_id'] for r in bindings}))
    return key,True

def native(db,row,bindings):
    ref=row['extra'];semantic=ref.semantic
    content=digest((row['form'],row['gloss'],semantic))
    identity=digest((content,tuple(tuple(r[field] for field in FIELDS) for r in bindings)))
    key,new=insert(db,identity,content,row['form'],row['gloss'],bindings)
    if new:
        meta=ref.reader.metadata.get(int(ref))
        value=meta[0] if meta else db.execute('SELECT present,'+','.join(word_values.FIELDS)+
            ',source_id,analysis_id,order_id FROM word_value_profiles WHERE id=?',(int(ref),)).fetchone()
        db.execute('INSERT INTO gloss_search_inputs VALUES(?,?,?,?,?,?,?,?)',
                   (key,value[0]&~3,*value[3:7],value[-3],value[-2]))
    return key

def legacy(db,value):
    content=digest(value['word']);identity=digest(value)
    key,new=insert(db,identity,content,value['word']['form'],value['word']['gloss'],value['bindings'])
    if new:projection.write(db,'gloss_search_input_values',key,value['word'])
    return key

def source(db,row,reader=None):
    meta=db.execute('SELECT * FROM gloss_search_inputs WHERE recipe=?',(row['id'],)).fetchone()
    if meta is None:return projection.read_many(db,'gloss_search_input_values',[row['id']])[row['id']]
    reader=reader or word_values.Values(db)
    word=reader.value(meta['source_root']);word.update(reader.value(meta['analysis_root']))
    for i,name in enumerate(word_values.FIELDS[2:],2):
        if meta['present']&(1<<i):
            value=meta[name];word[name]=bool(value) if name=='punctuation' and value is not None else value
    word.pop('annotation_id',None);word.pop('unit_id',None)
    word.update(form=row['source_form'],gloss=row['source_gloss'])
    return word

def outputs(db,ids):
    ids=list(ids);result={};reader=word_values.Values(db) if word_values.enabled(db) else None
    for start in range(0,len(ids),200):
        batch=ids[start:start+200]
        rows=list(db.execute('SELECT * FROM gloss_search_recipes WHERE id IN ('+','.join('?' for _ in batch)+')',batch))
        changed=projection.read_many(db,'gloss_search_output_values',[r['id'] for r in rows if r['output_mode']])
        for row in rows:result[row['id']]=changed[row['id']] if row['output_mode'] else source(db,row,reader)
    return result

def refresh(db,row,meanings):
    """Return a small key projection without decoding unchanged native words."""
    from corporium import gloss_inheritance as gloss
    from corporium import gloss_search_index as words
    bindings=[dict(r) for r in db.execute('SELECT * FROM gloss_search_bindings WHERE recipe=? ORDER BY ordinal',(row['id'],))]
    current=[dict(r,meaning_revision=meanings[r['meaning_id']]['revision']) for r in bindings if r['meaning_id'] in meanings]
    base=gloss.current_bindings(current)
    output=dict(form=row['source_form'],gloss=row['source_gloss'])
    revision='native:'+row['content'];mode=0
    if not base:
        word=source(db,row);fingerprint=gloss.source_hash(word)
        active=[r for r in bindings if r['source_hash'] is None or r['source_hash']==fingerprint]
        output=words.render(words.recipe(word,active),meanings)
        if output!=word:mode=1;revision='rendered:'+digest(output)
    changed=revision!=row['revision']
    if changed:
        if mode:projection.write(db,'gloss_search_output_values',row['id'],output)
        else:db.execute('DELETE FROM gloss_search_output_values WHERE owner=?',(row['id'],))
        db.execute('''UPDATE gloss_search_recipes SET output_form=?,output_gloss=?,output_mode=?,revision=?,ready=1 WHERE id=?''',
                   (output['form'],output['gloss'],mode,revision,row['id']))
    return output,changed

def retire(db,key):
    db.execute('DELETE FROM gloss_search_inputs WHERE recipe=?',(key,))
    db.execute('DELETE FROM gloss_search_bindings WHERE recipe=?',(key,))
    for table in TABLES[2:]:db.execute('DELETE FROM '+table+' WHERE owner=?',(key,))
