"""Read the existing compressed JSON format without retaining every frozen card.

Decode one hit/card at a time with the standard JSON decoder. This keeps legacy
payloads, Unicode, validation and dictionary ordering intact; no data migration.
"""
import base64
import codecs
import json
import zlib
import hashlib
import threading
from collections import OrderedDict

from corporium import long_tasks


COUNTED_HITS = 'corporium_counted_hits_v1'


def can_group_counts(hits):
    return all(isinstance(hit,dict) and set(hit)=={'entry_id','word','form','value','unit_id'}
               and isinstance(hit['entry_id'],str) and type(hit['word']) is int
               and isinstance(hit['form'],str) and hit['unit_id']=='' and hit['value']==hit['form']
               for hit in hits)


def counted_groups(hits):
    """Losslessly group the fixed five fields of count occurrences by record."""
    from itertools import groupby
    for identifier, rows in groupby(hits,key=lambda hit:hit['entry_id']):
        yield (identifier,[(hit['word'],hit['form']) for hit in rows])


def count_hits(group):
    if not isinstance(group,list) or len(group)!=2 or not isinstance(group[0],str) or not isinstance(group[1],list):
        raise ValueError('分析结果 JSON 结构无效')
    for word in group[1]:
        if not isinstance(word,list) or len(word)!=2 or not isinstance(word[0],int) or not isinstance(word[1],str):
            raise ValueError('分析结果 JSON 结构无效')
        yield dict(entry_id=group[0],word=word[0],form=word[1],value=word[1],unit_id='')


def hit_values(reader,compact=False):
    for _ in reader.entries('array'):
        value=reader.value()
        if compact:yield from count_hits(value)
        else:yield value


STATISTICS_LIMIT=16*1024**2
_statistics=OrderedDict()
_statistics_bytes=0
_statistics_lock=threading.RLock()


def statistics_metadata(payload):
    """Reuse immutable, validated counts metadata, never live sentence cards."""
    global _statistics_bytes
    key=hashlib.sha256(payload.encode('ascii')).digest()
    with _statistics_lock:
        saved=_statistics.get(key)
        if saved is not None:_statistics.move_to_end(key)
    if saved is not None:
        long_tasks.checkpoint(None,'正在读取分析结果…')
        return json.loads(saved)
    # Validate the complete legacy payload, releasing hits/cards as we go.
    result=read(payload,only={'statistics','vocabulary'})
    encoded=json.dumps(result,ensure_ascii=False,separators=(',',':')).encode('utf8')
    if len(encoded)<=STATISTICS_LIMIT:
        long_tasks.checkpoint()
        with _statistics_lock:
            old=_statistics.pop(key,None)
            if old is not None:_statistics_bytes-=len(old)
            while _statistics and (_statistics_bytes+len(encoded)>STATISTICS_LIMIT or len(_statistics)>=4):
                _,old=_statistics.popitem(last=False);_statistics_bytes-=len(old)
            _statistics[key]=encoded;_statistics_bytes+=len(encoded)
    return result


def selected_hits(payload,indices,*,validated=False):
    """Preserve requested order/duplicates while retaining only the chosen hits."""
    if not indices:return []
    # Keep Python's historical indexing/error behavior for unusual old payloads.
    if any(not isinstance(i,int) or i<0 for i in indices):
        hits=read(payload,only={'hits'})['hits']
        return [{**hits[i],'index':i} for i in indices]
    wanted=set(indices);selected={}
    class Complete(Exception):pass
    def collect(index,hit):
        if index in wanted:selected[index]=hit
        # statistics_metadata has already validated this exact immutable
        # payload. Once all requested positions are found, the remaining
        # occurrences/frozen cards cannot change the selected result.
        if validated and len(selected)==len(wanted):raise Complete
    try:read(payload,only=set(),hit_sink=collect)
    except Complete:pass
    if wanted-selected.keys():raise IndexError('list index out of range')
    return [{**selected[i],'index':i} for i in indices]


def text_chunks(payload,size=65536):
    compressed=base64.b64decode(payload);decoder=codecs.getincrementaldecoder('utf-8')();inflate=zlib.decompressobj()
    for start in range(0,len(compressed),size):
        pending=compressed[start:start+size]
        while pending:
            raw=inflate.decompress(pending,size);pending=inflate.unconsumed_tail
            if raw:yield decoder.decode(raw)
    if not inflate.eof:raise zlib.error('incomplete analysis payload')
    tail=decoder.decode(inflate.flush(),final=True)
    if tail:yield tail


class Reader:
    def __init__(self,chunks):
        self.chunks=iter(chunks);self.buffer='';self.position=0;self.eof=False;self.decoder=json.JSONDecoder()
    def more(self):
        if self.eof:return False
        long_tasks.checkpoint(None,'正在读取分析结果…')
        try:chunk=next(self.chunks)
        except StopIteration:self.eof=True;return False
        self.buffer=self.buffer[self.position:]+chunk;self.position=0;return True
    def peek(self):
        while True:
            while self.position<len(self.buffer) and self.buffer[self.position] in ' \t\r\n':self.position+=1
            if self.position<len(self.buffer):return self.buffer[self.position]
            if not self.more():return ''
    def take(self,char):
        if self.peek()!=char:raise ValueError('分析结果 JSON 结构无效')
        self.position+=1
    def value(self,*,raw=False):
        self.peek()
        while True:
            try:value,end=self.decoder.raw_decode(self.buffer,self.position)
            except json.JSONDecodeError:
                # Retry a large value only after geometrically more input.
                # Retrying each 64 KiB block repeatedly decodes its full prefix.
                target=max(65536,2*(len(self.buffer)-self.position))
                extended=False
                while len(self.buffer)-self.position<target:
                    if not self.more():break
                    extended=True
                if extended:continue
                raise
            # A numeric token can straddle an input chunk. Do not accept a
            # valid prefix before seeing its delimiter or the end of input.
            if end==len(self.buffer) and not self.eof:
                if self.more():continue
            elif end<len(self.buffer) and self.buffer[end] not in ' \t\r\n,:]}':
                if self.more():continue
                raise ValueError('分析结果 JSON 值无效')
            source=self.buffer[self.position:end] if raw else None
            self.position=end;return (value,source) if raw else value
    def entries(self,kind):
        opening,closing=('{','}') if kind=='object' else ('[',']');self.take(opening)
        if self.peek()==closing:self.take(closing);return
        while True:
            key=self.value() if kind=='object' else None
            if kind=='object':
                if not isinstance(key,str):raise ValueError('分析结果 JSON 对象键无效')
                self.take(':')
            yield key
            if self.peek()==closing:self.take(closing);return
            self.take(',')


class SelectedRecords(dict):
    total=0
    def __bool__(self):return bool(self.total)


class HitPool:
    """Request-local sharing of repeated immutable-in-use hit dimensions."""
    def __init__(self):self.dimensions=OrderedDict();self.entries=OrderedDict();self.bytes=0
    def apply(self,hit):
        entry=hit.get('entry_id')
        if isinstance(entry,str) and len(entry)<1024:
            hit['entry_id']=self.entries.setdefault(entry,entry);self.entries.move_to_end(entry)
            if len(self.entries)>4096:self.entries.popitem(last=False)
        dims=hit.get('dimensions')
        if not isinstance(dims,dict):return hit
        # The native encoder is faster than visiting every dimension/member in
        # Python, and preserves distinctions such as 1, 1.0, true and "1".
        key=json.dumps(dims,ensure_ascii=False,separators=(',',':'));saved=self.dimensions.get(key)
        if saved is not None:self.dimensions.move_to_end(key);hit['dimensions']=saved[0];return hit
        size=2048+12*len(key)
        if size<=4*1024**2:
            while self.dimensions and (len(self.dimensions)>=4096 or self.bytes+size>4*1024**2):self.bytes-=self.dimensions.popitem(last=False)[1][1]
            self.dimensions[key]=(dims,size);self.bytes+=size
        return hit


def read(payload,*,record_ids=(),forms=None,normalize=None,only=None,record_sink=None,hit_sink=None):
    """Select cards, optionally using the preceding hit/label metadata.

    Nonselected cards are decoded and immediately released. The standard
    decoder still validates them, including data outside the current page.
    """
    reader=Reader(text_chunks(payload));result={};pool=HitPool()
    for key in reader.entries('object'):
        compact=key==COUNTED_HITS
        if compact:key='hits'
        wanted=only is None or key in only
        if key=='records' and reader.peek()=='{':
            ids=set(record_ids(result) if callable(record_ids) else record_ids);records=SelectedRecords()
            for rid in reader.entries('object'):
                if record_sink is None:record=reader.value()
                else:
                    record,raw=reader.value(raw=True);record_sink(rid,raw)
                records.total+=1
                if wanted and rid in ids:records[rid]=record
                if forms is not None:forms[rid]=tuple(normalize(w['form']) for w in record['body']['words'])
            if wanted:result[key]=records
        elif key=='hits' and reader.peek()=='[':
            hits=[]
            for position,hit in enumerate(hit_values(reader,compact)):
                if hit_sink is not None:hit_sink(position,hit)
                if wanted:hits.append(pool.apply(hit))
            if wanted:result[key]=hits
        else:
            value=reader.value()
            if wanted:result[key]=value
    if reader.peek():raise ValueError('分析结果 JSON 尾部内容无效')
    return result


def occurrence(payload,index):
    chosen=[]
    def take(position,hit):
        if position==index:chosen.append(hit)
    def ids(partial):return {chosen[0]['entry_id']} if chosen else ()
    result=read(payload,only={'records'},record_ids=ids,hit_sink=take)
    if not chosen:raise ValueError('请选择有效例证')
    records=result.get('records')
    if records and chosen[0]['entry_id'] not in records:
        records=read(payload,only={'records'},record_ids={chosen[0]['entry_id']})['records']
    return chosen[0],records


def items(payload,section):
    """Stream one top-level array/object section, retaining just one item."""
    reader=Reader(text_chunks(payload))
    for key in reader.entries('object'):
        if key==COUNTED_HITS:
            for value in hit_values(reader,True):
                if section=='hits':yield None,value
            if section=='hits':return
        elif key in ('records','hits'):
            kind='object' if key=='records' else 'array'
            for identity in reader.entries(kind):
                value=reader.value()
                if key==section:yield identity,value
            if key==section:return
        else:reader.value()


def sections(payload):
    """Yield top-level fields; consume each hit/card iterator before advancing."""
    reader=Reader(text_chunks(payload))
    for key in reader.entries('object'):
        if key==COUNTED_HITS:
            yield 'hits',((None,value) for value in hit_values(reader,True))
        elif key in ('hits','records'):
            def values(kind='array' if key=='hits' else 'object'):
                for identity in reader.entries(kind):yield identity,reader.value()
            yield key,values()
        else:yield key,reader.value()
    if reader.peek():raise ValueError('分析结果 JSON 尾部内容无效')
