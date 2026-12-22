"""Bounded review documents over complete immutable SQLite categories.

Only the public cursor is encoded as a small exchange value. Research data,
review rows and selection/conflict identities remain in their typed relations.
"""
from base64 import urlsafe_b64decode,urlsafe_b64encode
from hashlib import sha256
import json

CATEGORIES=('matches','ambiguous','suggestions','multipart_warnings')


class Category:
    def __init__(self,matches,name):
        if name not in CATEGORIES[1:]:raise ValueError('Invalid review category')
        self.matches=matches;self.name=name
        with matches.connection() as db:
            active,args=matches.active(db,'s')
            self.count=db.execute('SELECT count(*) FROM auto_sort s WHERE s.category=? AND '+active,(name,*args)).fetchone()[0]
    def __len__(self):return self.count
    def __iter__(self):
        with self.matches.lock,self.matches.connection() as db:
            cursor=self.matches._rows(db,self.name);templates={}
            while rows:=cursor.fetchmany(400):yield from self.matches._decode(db,rows,templates)
    def key_page(self,offset=0,after=None):return self.matches.key_page(self.name,offset,after)


def encode(token,name,key):
    if key is None:return None
    value=[sha256(token.encode()).hexdigest(),name,key]
    return urlsafe_b64encode(json.dumps(value,ensure_ascii=False,separators=(',',':')).encode()).decode().rstrip('=')


def decode(token,name,cursor):
    if cursor is None:return None
    try:
        if not isinstance(cursor,str) or len(cursor)>4096:raise ValueError()
        value=json.loads(urlsafe_b64decode(cursor+'='*(-len(cursor)%4)))
        if not isinstance(value,list) or len(value)!=3 or value[:2]!=[sha256(token.encode()).hexdigest(),name]:raise ValueError()
        key=value[2]
        if type(key) is int and key>=0:return key
        if (isinstance(key,list) and len(key)==7 and all(type(key[i]) is int for i in (0,1,3,5,6))
                and all(isinstance(key[i],str) for i in (2,4))):return key
    except (ValueError,TypeError,UnicodeError):pass
    raise ValueError('分页位置无效，请重新预览')


def page(plan,name,offset=0,cursor=None):
    from corporium import auto_preview_store
    if name not in CATEGORIES:raise ValueError('分页类型无效')
    offset=max(0,int(offset));rows=plan.get(name,[]);after=decode(plan['token'],name,cursor)
    if hasattr(rows,'key_page'):
        if name=='matches':items,key=rows.key_page(name,offset,after)
        else:items,key=rows.key_page(offset,after)
    else:
        start=after if after is not None else offset
        if type(start) is not int:raise ValueError('分页位置无效，请重新预览')
        items=rows[start:start+auto_preview_store.PAGE];key=start+len(items)
    next_offset=offset+len(items)
    return dict(items=items,total=len(rows),next_offset=next_offset,
                next_cursor=encode(plan['token'],name,key) if items and next_offset<len(rows) else None,category=name)


def public(plan):
    from corporium import auto_preview_store
    from corporium import replacement_preview
    if not str(plan.get('token','')).startswith((auto_preview_store.PREFIX,replacement_preview.REVIEWED,replacement_preview.CONTINUED)):
        return {name:list(rows) if isinstance(rows,(Category,auto_preview_store.Matches)) else rows for name,rows in plan.items()}
    matches=plan['matches']
    paged=isinstance(matches,auto_preview_store.Matches) or any(len(plan.get(name,[]))>auto_preview_store.PAGE for name in CATEGORIES[1:])
    if not paged:return plan
    value={**plan}
    for name in CATEGORIES:
        if name not in plan:continue
        rows=plan[name]
        if name=='matches' or isinstance(rows,Category) or len(rows)>auto_preview_store.PAGE:
            result=page(plan,name)
            value[name]=result['items'];value[name+'_count']=result['total'];value[name+'_paged']=True
            if result['next_cursor']:value[name+'_cursor']=result['next_cursor']
    # Selection needs complete occurrence/conflict identities, including hidden
    # pages. Send those four small fields, never all candidate display bodies.
    # This is transient wire metadata, not a second persistent content cache.
    if value.get('suggestions_paged'):
        value['suggestions_selection']=[{key:row[key] for key in ('candidate_id','unit_id','default_selected','conflicts') if key in row}
                                        for row in plan['suggestions']]
    if 'matches_count' in value:value['match_count']=value.pop('matches_count')
    return value
