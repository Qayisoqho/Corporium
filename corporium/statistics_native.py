"""One ordered native pass for count eligibility, scalar facts and word frames."""
from collections import OrderedDict
from itertools import groupby
from operator import itemgetter
import sys
import unicodedata

from corporium import corpus
from corporium import long_tasks
from corporium import mpw_statistics


class Memo:
    def __init__(self,items,bytes):
        self.items=items;self.limit=bytes;self.size=0;self.rows=OrderedDict();self.complete=False
    def get(self,key):
        value=self.rows.get(key)
        if value is not None:return value[0]
    def put(self,key,value,cost):
        if key in self.rows:
            self.rows[key]=(value,self.rows[key][1]);return
        if cost>self.limit or self.items<=0:self.complete=False;return
        while self.rows and (len(self.rows)>=self.items or self.size+cost>self.limit):
            _,(_,old)=self.rows.popitem(last=False);self.size-=old;self.complete=False
        self.rows[key]=(value,cost);self.size+=cost


class Forms:
    def __init__(self,db,*,bulk,cache_items=65536,cache_bytes=32*1024**2,batch_nodes=4096):
        self.db=db;self.forms=Memo(cache_items,cache_bytes);self.values=Memo(cache_items,cache_bytes)
        self.pending_forms={};self.pending_values={};self.bytes=0;self.batch_nodes=batch_nodes
        self.next_id=db.execute('SELECT COALESCE(max(id),0)+1 FROM count_sql_word_values').fetchone()[0]
        if bulk:
            rows=list(db.execute('SELECT form,normal,lexical,m,c FROM statistics_form_facts LIMIT ?',(cache_items+1,)))
            self.forms.complete=len(rows)<=cache_items
            for raw,normal,lexical,m,c in rows[:cache_items]:
                self.forms.put(raw,(normal,lexical,m,c,None),self.form_cost(raw,normal))
            rows=list(db.execute('SELECT id,form,fold FROM count_sql_word_values LIMIT ?',(cache_items+1,)))
            self.values.complete=len(rows)<=cache_items
            for value,form,fold in rows[:cache_items]:self.values.put((form,fold),value,self.value_cost(form,fold))

    @staticmethod
    def form_cost(raw,normal):return 384+sys.getsizeof(raw)+sys.getsizeof(normal)
    @staticmethod
    def value_cost(form,fold):return 320+sys.getsizeof(form)+sys.getsizeof(fold)

    def flush(self):
        if self.pending_values:
            self.db.executemany('INSERT INTO count_sql_word_values(id,form,fold) VALUES(?,?,?)',
                ((value,form,fold) for (form,fold),value in self.pending_values.items()))
        if self.pending_forms:
            self.db.executemany('INSERT INTO statistics_form_facts VALUES(?,?,?,?,?)',
                ((raw,*value[:4]) for raw,value in self.pending_forms.items()))
        self.pending_values.clear();self.pending_forms.clear();self.bytes=0

    def value(self,normal):
        key=normal,normal.casefold()
        found=self.pending_values.get(key)
        if found is None:found=self.values.get(key)
        if found is not None:return found
        if not self.values.complete:
            row=self.db.execute('SELECT id FROM count_sql_word_values WHERE form=? AND fold=?',key).fetchone()
            if row is not None:found=row[0]
        if found is None:
            found=self.next_id;self.next_id+=1;self.pending_values[key]=found
            self.bytes+=self.value_cost(*key)
        self.values.put(key,found,self.value_cost(*key))
        return found

    def get(self,raw):
        found=self.pending_forms.get(raw)
        if found is None:found=self.forms.get(raw)
        if found is not None and (not found[1] or found[4] is not None):return found
        if found is None and not self.forms.complete:
            row=self.db.execute('SELECT normal,lexical,m,c FROM statistics_form_facts WHERE form=?',(raw,)).fetchone()
            if row is not None:found=(*row,None)
        if found is None:
            lexical=corpus.is_word(dict(form=raw));m,c=mpw_statistics.cells(raw) if lexical else (0,0)
            found=(unicodedata.normalize('NFC',raw.strip()),lexical,m,c,None)
            self.pending_forms[raw]=found;self.bytes+=self.form_cost(raw,found[0])
        normal,lexical,m,c,value=found
        if lexical and value is None:
            value=self.value(normal);found=(normal,lexical,m,c,value)
            if raw in self.pending_forms:self.pending_forms[raw]=found
        self.forms.put(raw,found,self.form_cost(raw,normal))
        if len(self.pending_values)+len(self.pending_forms)>=self.batch_nodes or self.bytes>=1024**2:self.flush()
        return found


class Frames:
    def __init__(self,db,kind,count):
        self.db=db;self.kind=kind;self.forms=Forms(db,bulk=count>400);self.roots=OrderedDict()
        self.sequences=Memo(32768,32*1024**2)
    def flush(self):self.forms.flush()

    def root_mask(self,source):
        mask=0
        for (slot,) in self.db.execute("SELECT slot FROM word_value_edges WHERE parent_id=? AND slot IN ('punctuation','punctuation_form')",(source,)):
            mask|=16 if slot=='punctuation' else 32
        self.roots[source]=mask
        while len(self.roots)>8192:self.roots.popitem(last=False)
        return mask

    def __iter__(self):
        cursor=self.db.cursor();cursor.row_factory=None
        rows=cursor.execute('''SELECT o.n,w.position,w.form,p.id IS NULL,p.present,p.source_id,
          ((p.present&16)!=0 AND COALESCE(p.punctuation,0)!=0 AND (p.present&32)!=0 AND p.punctuation_form IS w.form)
          FROM temp.statistics_fast_owners o CROSS JOIN sentence_word_rows w ON w.kind=? AND w.owner_id=o.id
          LEFT JOIN word_value_profiles p ON p.id=w.extra ORDER BY o.n,w.position''',(self.kind,))
        form_get=self.forms.get;root_get=self.roots.get;root_mask=self.root_mask
        for owner,items in groupby(rows,itemgetter(0)):
            # Complete input tuples, including position, missing profiles and
            # punctuation presence, are the identity. No digest-only reuse.
            inputs=tuple(row[1:] for row in long_tasks.steps(items))
            saved=self.sequences.get(inputs)
            if saved is not None:
                self.sequences.rows.move_to_end(inputs)
                yield owner,*saved
                continue
            raw=0;words=[];m=c=0;valid=True
            for position,form,missing,present,source,excluded in inputs:
                if raw%256==0:long_tasks.checkpoint()
                if type(position) is not int or position!=raw or missing or not isinstance(form,str):valid=False
                raw+=1
                if not valid:continue
                if present&48!=48:
                    mask=root_get(source)
                    if mask is None:mask=root_mask(source)
                    if mask&~present:valid=False;continue
                if excluded:continue
                _,lexical,wm,wc,value=form_get(form)
                if lexical:words.append((position,value));m+=wm;c+=wc
            result=(raw,tuple(words) if valid else None,m,c)
            cost=384+sum(192+sys.getsizeof(row[1]) for row in inputs)+32*len(words)
            self.sequences.put(inputs,result,cost)
            yield owner,*result
