"""Entry predicates reuse existing rules; only eligible owners need source reads."""
from hashlib import sha256
import uuid
import math
import unicodedata

from corporium import corpus_statistics
from corporium import independent_links
from corporium import long_tasks
from corporium import native_projection
from corporium import read_views
from corporium import record_sources
from corporium import statistics_sql
from corporium import vocabulary_selection
from corporium.vocabulary_statistics import Collector


class OffsetHits:
    def __init__(self,offset):self.offset=offset;self.rows=[]
    def __len__(self):return self.offset+len(self.rows)
    def append(self,value):self.rows.append(value)
    def __getitem__(self,index):return self.rows[index-self.offset]


def prepare(db,lid,payload,value):
    profile,generation,_=statistics_sql.parts(payload)
    own=read_views.token(db,'own')
    lookup=sha256(repr(native_projection.freeze([profile,generation,value,own.hex() if own else None])).encode()).hexdigest()
    cached=db.execute('SELECT id FROM count_sql_custom WHERE lookup=?',(lookup,)).fetchone()
    if cached:return statistics_sql.marker(profile,generation,custom=cached[0]),True
    identity=uuid.uuid4().hex
    stats=statistics_sql.statistics(db,payload);selection=vocabulary_selection.Selection(db,lid,value,stats['case'])
    db.execute('CREATE TEMP TABLE IF NOT EXISTS count_custom_targets(id TEXT PRIMARY KEY) WITHOUT ROWID')
    db.execute('DELETE FROM temp.count_custom_targets')
    db.executemany('INSERT INTO temp.count_custom_targets VALUES(?)',((key,) for key in selection.eligible))
    if value['target']=='morpheme':
        db.execute('''INSERT OR IGNORE INTO temp.count_custom_targets SELECT lexeme_id FROM morpheme_components
          WHERE morpheme_id IN (SELECT id FROM temp.count_custom_targets)''')
    wanted={('corpus',r[0]) for r in db.execute('''SELECT DISTINCT u.entry_id FROM temp.count_custom_targets t
      CROSS JOIN lexical_links l ON l.lexeme_id=t.id JOIN corpus_units u ON u.id=l.unit_id WHERE u.active=1''')}
    wanted.update(('independent',r[0]) for r in db.execute('''SELECT DISTINCT l.example_id FROM temp.count_custom_targets t
      CROSS JOIN independent_links l ON l.lexeme_id=t.id'''))
    native_ids=selection.eligible.keys() if value['target']=='morpheme' else []
    collector=Collector(db,stats['case'],selection,native_ids=native_ids)
    word_counter=corpus_statistics.WordCounter();offset=0
    for owner in long_tasks.steps(statistics_sql._members(db,profile,generation)):
        key=owner['kind'],owner['owner']
        if key in wanted:
            body=record_sources.read(db,'entries' if key[0]=='corpus' else 'dictionary_examples',key[1])
            if key[0]=='corpus':collector.load_batch([key[1]])
            else:independent_links.source_body(db,key[1],body)
            collector.hits=OffsetHits(offset)
            for values in (collector.forms,collector.morphemes,collector.row_types,collector.morpheme_words,collector.root_words):values.clear()
            rid=('independent:' if key[0]=='independent' else '')+key[1]
            count=collector.record(rid,body,owner['language'],owner['text_id'],word_counter)
            if count!=owner['slots']:raise ValueError('统计事实与条目用例的词格身份不一致，请重新核对')
        offset+=owner['slots']
    result=selection.finish();rows=result.pop('rows')
    native_projection.write(db,'count_sql_values',identity+':selection',result)
    for ordinal,row in enumerate(rows):
        native_projection.write(db,'count_sql_values',identity+':row:'+str(ordinal),{key:value for key,value in row.items() if key!='indices'})
        db.execute('INSERT INTO count_sql_custom_rows VALUES(?,?,?,?,?,?,?,?)',(identity,ordinal,row['key'],row['form'],row['gloss'],row['language_id'],row['count'],row['words']))
        db.executemany('INSERT INTO count_sql_custom_indices VALUES(?,?,?)',((identity,ordinal,hit) for hit in row['indices']))
    db.execute('INSERT INTO count_sql_custom VALUES(?,?,?,?,?)',(identity,profile,generation,own,lookup))
    return statistics_sql.marker(profile,generation,custom=identity),False


def hits(db,payload,indices):
    profile,generation,_=statistics_sql.parts(payload);indices=list(indices)
    if not indices:return []
    result=[];cursor=0;base=0
    for owner in statistics_sql._members(db,profile,generation):
        while cursor<len(indices) and indices[cursor]<base+owner['slots']:
            from corporium import statistics_wordsets
            word=db.execute('SELECT position,form FROM '+statistics_wordsets.word_relation(db)+' WHERE version=? AND ordinal=?',(owner['id'],indices[cursor]-base)).fetchone()
            rid=('independent:' if owner['kind']=='independent' else '')+owner['owner']
            result.append(dict(entry_id=rid,word=word['position'],form=word['form'],value=word['form'],unit_id='',index=indices[cursor]));cursor+=1
        if cursor==len(indices):break
        base+=owner['slots']
    return result


def page(db,payload,request):
    custom=statistics_sql.custom_id(payload);stats=statistics_sql.statistics(db,payload)
    selection=native_projection.read_many(db,'count_sql_values',[custom+':selection'])[custom+':selection']
    query='SELECT * FROM count_sql_custom_rows WHERE custom=?';args=[custom]
    needle=request.get('vocabulary_query','')
    if not isinstance(needle,str) or len(needle)>2000:raise ValueError('词频筛选内容无效')
    norm=lambda s:unicodedata.normalize('NFC',s) if stats['case'] else unicodedata.normalize('NFC',s).casefold()
    needle=norm(needle.strip())
    if needle:
        db.create_function('custom_search',1,norm,deterministic=True)
        query+=' AND (instr(custom_search(form),?)>0 OR instr(custom_search(gloss),?)>0)';args.extend((needle,needle))
    total=db.execute('SELECT count(*) FROM ('+query+')',args).fetchone()[0];pages=max(1,math.ceil(total/100))
    try:requested=int(request.get('vocabulary_page',1))
    except (ValueError,TypeError):raise ValueError('词频页码无效') from None
    current=max(1,min(requested,pages));rows=[];selected=None;indices=[];example_total=0
    if request.get('vocabulary_item'):
        item=db.execute(query+' AND key=?',(*args,request['vocabulary_item'])).fetchone()
        if item is None:raise ValueError('词频项目已不存在于当前结果中')
        example_total=item['words'];pages=max(1,math.ceil(example_total/30));current=max(1,min(requested,pages))
        key=custom+':row:'+str(item['ordinal']);selected=native_projection.read_many(db,'count_sql_values',[key])[key]
        indices=[r[0] for r in db.execute('SELECT hit FROM count_sql_custom_indices WHERE custom=? AND ordinal=? ORDER BY hit LIMIT 30 OFFSET ?',(custom,item['ordinal'],(current-1)*30))]
    else:
        ordering='n DESC,form,language,key' if request.get('vocabulary_order','frequency')=='frequency' else 'form,language,key'
        items=list(db.execute(query+' ORDER BY '+ordering+' LIMIT 100 OFFSET ?',(*args,(current-1)*100)))
        keys=[custom+':row:'+str(row['ordinal']) for row in items];values=native_projection.read_many(db,'count_sql_values',keys)
        rows=[values[key] for key in keys]
    return stats,dict(view='custom',order=request.get('vocabulary_order','frequency'),total=total,denominator=selection['occurrences'],
        page=current,pages=pages,rows=rows,selected=selected,example_total=example_total,selection=selection),hits(db,payload,indices)
