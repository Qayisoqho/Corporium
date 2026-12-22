"""One snapshot for a page's media and attribution; no source writes."""
from corporium import collaborators
from corporium import object_media
from corporium import timeline


def read(db,keys,clips):
    keys=list(dict.fromkeys(keys))
    if len(keys)>200:raise ValueError('一次最多查询 200 个句子')
    ids={'corpus':[],'independent':[]}
    for key in keys:
        kind,sep,rid=key.partition(':')
        if not sep or kind not in ids or not rid:raise ValueError('例句来源无效')
        ids[kind].append(rid)
    audio_ids=[rid if kind=='corpus' else 'independent:'+rid for kind in ids for rid in ids[kind]]
    audio=clips(db,audio_ids)
    people={kind:collaborators.batch(db,kind,values) for kind,values in ids.items()}
    media=object_media.independent_listings(db,ids['independent']) if ids['independent'] else {}
    items={}
    for kind,values in ids.items():
        for rid in values:
            item=dict(audio=audio.get(rid if kind=='corpus' else 'independent:'+rid,[]),people=people[kind][rid])
            if kind=='independent':item['media']=media[rid]
            items[kind+':'+rid]=item
    return dict(items=items,people={**timeline.hierarchy.catalog(db),'writing_types':[dict(r) for r in db.execute(
        'SELECT w.*,l.name language_name FROM writing_types w JOIN languages l ON l.id=w.language_id ORDER BY l.name,w.position,w.name')]})
