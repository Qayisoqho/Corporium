"""Guarded scalar projections; complex definitions retain the full tree reader."""

TOKEN=object()


def _cell(slot,field='value'):
    return "max(CASE WHEN c.slot='"+slot+"' THEN c."+field+' END)'


def bodies(db,records):
    from corporium import record_sources
    if not record_sources.native(db):return {}
    ids=[r['id'] for r in records if r['target_kind']=='lexeme']
    if not ids:return {}
    marks=','.join('?' for _ in ids)
    roots={};bad=set();usages={}
    child="EXISTS(SELECT 1 FROM dictionary_value_rows ch WHERE ch.target_kind=r.target_kind AND ch.target_id=r.target_id AND ch.parent=r.node)"
    invalid="""CASE WHEN r.node=0 THEN r.parent IS NOT NULL OR r.value_type<>'object'
      WHEN r.slot IN ('features','variants','paradigms','form_parts') THEN r.value_type<>'array' OR """+child+"""
      WHEN r.slot='usages' THEN r.value_type<>'array'
      WHEN r.slot IN ('entry_type','affix_position') THEN r.value_type NOT IN ('text','null') OR r.value='circumfix'
      ELSE 0 END"""
    query='''SELECT r.target_id,max(r.node=0),max(r.slot='usages'),max((r.parent IS NOT NULL AND r.node<=r.parent) OR '''+invalid+'''),
      max(CASE WHEN r.slot='entry_type' THEN r.value END),max(CASE WHEN r.slot='affix_position' THEN r.value END),
      max(r.slot='form_parts'),sum(r.node<>0)<>count(DISTINCT CASE WHEN r.node<>0 THEN r.slot END)
      FROM (SELECT * FROM dictionary_value_rows WHERE target_kind='lexeme' AND target_id IN ('''+marks+''') AND node=0
        UNION ALL SELECT * FROM dictionary_value_rows WHERE target_kind='lexeme' AND target_id IN ('''+marks+''') AND parent=0
          AND slot IN ('features','variants','paradigms','form_parts','entry_type','affix_position','usages')) r
      GROUP BY r.target_id'''
    for rid,root,has_usages,invalid,entry,affix,parts,duplicate in db.execute(query,(*ids,*ids)):
        if not root or not has_usages or invalid or duplicate:bad.add(rid);continue
        roots[rid]=dict(usages=[],features=[],variants=[],paradigms=[],entry_type=entry,affix_position=affix)
        if parts:roots[rid]['form_parts']=[]
    child="EXISTS(SELECT 1 FROM dictionary_value_rows ch WHERE ch.target_kind=c.target_kind AND ch.target_id=c.target_id AND ch.parent=c.node)"
    scope="a.target_kind='lexeme' AND a.target_id IN ("+marks+") AND a.parent=0 AND a.slot='usages'"
    prefix='''FROM dictionary_value_rows a CROSS JOIN dictionary_value_rows u
      ON u.target_kind=a.target_kind AND u.target_id=a.target_id AND u.parent=a.node'''
    query='''SELECT u.target_id,u.node,u.slot,u.value_type,'''+','.join((_cell('id'),_cell('id','value_type'),
      _cell('pos'),_cell('pos','value_type'),_cell('senses','value_type')))+''',
      max(u.node<=a.node OR c.node<=u.node OR c.slot='features' AND (c.value_type<>'array' OR '''+child+''')),
      count(c.node)<>count(DISTINCT c.slot) '''+prefix+'''
      LEFT JOIN dictionary_value_rows c ON c.target_kind=u.target_kind AND c.target_id=u.target_id
        AND c.parent=u.node AND c.slot IN ('id','pos','features','senses')
      WHERE '''+scope+''' GROUP BY u.target_id,u.node ORDER BY u.target_id,u.slot'''
    for rid,node,ordinal,typ,uid,uidtype,pos,postype,sensetype,features,duplicate in db.execute(query,ids):
        if rid in bad or rid not in roots:continue
        if (typ!='object' or type(ordinal) is not int or uidtype!='text' or postype!='text'
                or sensetype!='array' or features or duplicate):bad.add(rid);continue
        usages[rid,node]=dict(_ordinal=ordinal,id=uid,pos=pos,features=[],senses=[])
    invalid="""CASE WHEN c.slot='definition' THEN c.value_type NOT IN ('text','null')
      WHEN c.slot='features' THEN c.value_type<>'array' OR """+child+"""
      WHEN c.slot='gloss_addition' THEN c.value_type<>'text' OR c.value<>''
      WHEN c.slot='show_gloss_addition' THEN c.value_type NOT IN ('true','false') ELSE 0 END"""
    query='''SELECT s.target_id,u.node,s.node,s.slot,s.value_type,'''+','.join((_cell('id'),_cell('id','value_type'),
      _cell('short_gloss'),_cell('short_gloss','value_type'),_cell('definition')))+''',
      max(c.slot='definition'),max(s.node<=sa.node OR c.node<=s.node OR '''+invalid+'''),count(c.node)<>count(DISTINCT c.slot) '''+prefix+'''
      CROSS JOIN dictionary_value_rows sa ON sa.target_kind=u.target_kind AND sa.target_id=u.target_id
        AND sa.parent=u.node AND sa.slot='senses'
      CROSS JOIN dictionary_value_rows s ON s.target_kind=sa.target_kind AND s.target_id=sa.target_id AND s.parent=sa.node
      LEFT JOIN dictionary_value_rows c ON c.target_kind=s.target_kind AND c.target_id=s.target_id AND c.parent=s.node
        AND c.slot IN ('id','short_gloss','definition','features','gloss_addition','show_gloss_addition')
      WHERE '''+scope+''' GROUP BY s.target_id,u.node,s.node ORDER BY s.target_id,u.node,s.slot'''
    for rid,parent,node,ordinal,typ,sid,sidtype,gloss,glosstype,definition,has_definition,invalid,duplicate in db.execute(query,ids):
        if rid in bad or rid not in roots:continue
        if (typ!='object' or type(ordinal) is not int or sidtype!='text' or glosstype!='text'
                or invalid or duplicate or (rid,parent) not in usages):bad.add(rid);continue
        sense=dict(_ordinal=ordinal,id=sid,short_gloss=gloss,features=[])
        if has_definition:sense['definition']=definition
        usages[rid,parent]['senses'].append(sense)
    for (rid,node),usage in usages.items():
        if rid in bad:continue
        items=sorted(usage['senses'],key=lambda value:value['_ordinal'])
        if [s['_ordinal'] for s in items]!=list(range(len(items))):bad.add(rid);continue
        for sense in items:sense.pop('_ordinal')
        usage['senses']=items;roots[rid]['usages'].append(usage)
    result={}
    for rid,root in roots.items():
        if rid in bad:continue
        items=sorted(root['usages'],key=lambda value:value['_ordinal'])
        if [u['_ordinal'] for u in items]!=list(range(len(items))):continue
        if len({u['id'] for u in items})!=len(items):continue
        if any(len({s['id'] for s in u['senses']})!=len(u['senses']) for u in items):continue
        for usage in items:usage.pop('_ordinal')
        root['usages']=items;root['_auto_plain']=TOKEN;result[rid]=root
    return result


def definitions(row,lookup,tag_names):
    from corporium.lexicon import auto_definitions,auto_gloss_key
    body=row['body']
    if body.get('_auto_plain') is not TOKEN:
        yield from auto_definitions(row,lookup,tag_names);return
    # Guarded inputs have no variants, inherited features, additions or tables.
    # Their ordinary senses need one canonical gloss evaluation, not two full
    # paradigm projections and several cloned trees per definition.
    for ui,usage in enumerate(body['usages'],1):
        for si,sense in enumerate(usage['senses'],1):
            gloss=sense['short_gloss']
            if not gloss:continue
            yield auto_gloss_key(gloss,lookup),[],dict(target_kind=row['target_kind'],lexeme_id=row['id'],
                lexeme_revision=row['revision'],headword=row['headword'],homonym_number=body.get('homonym_number'),
                usage_id=usage['id'],pos=usage['pos'],sense_id=sense['id'],form_id=None,
                match_reason='词形一致；简短释义「'+gloss+'」 完整匹配',matched_form=row['headword'],short_gloss=gloss,
                sense_label=str(ui)+'.'+str(si),definition=sense.get('definition',''))
