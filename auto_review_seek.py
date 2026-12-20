"""Merge bounded, disjoint index ranges for a current strict review page."""


def rows(reader,after,limit):
    keys=("CASE o.kind WHEN 'corpus' THEN 0 ELSE 1 END",'o.text_sort','o.position','o.id')
    values=after[1:5];branches=[];args=[]
    fields='''m.*,o.position current_position,o.title current_title,
      s.phase cursor_phase,CASE o.kind WHEN 'corpus' THEN 0 ELSE 1 END cursor_kind,
      o.text_sort cursor_text,o.id cursor_owner,s.sequence cursor_sequence'''
    source=''' FROM auto_owners o
      CROSS JOIN auto_sort s ON s.kind=o.kind AND s.owner=o.id AND s.category='matches'
      CROSS JOIN match_rows m ON m.n=s.n WHERE o.finish IS NULL AND s.finish IS NULL AND s.phase=0'''
    for split in (4,3,2,1,0):
        conditions=[keys[i]+' IS ?' for i in range(split)]
        params=list(values[:split])
        if split==4:
            # The literal kind plus identity proves one current owner to the
            # planner, so a long sentence can seek its sequence without a
            # full remaining-sentence sort.
            conditions.append('o.kind IS ?');params.append('corpus' if after[1]==0 else 'independent')
            conditions.append('(s.sequence,s.n)>(?,?)');params.extend(after[5:7])
        else:
            conditions.append(keys[split]+'>?');params.append(values[split])
        # Equal prefix terms are constant inside this range. Omitting them
        # lets SQLite stream the remaining index suffix and stop at LIMIT,
        # instead of sorting every later owner before returning one page.
        ordering=','.join((*keys[split:],'s.sequence','s.n'))
        branches.append('SELECT * FROM (SELECT '+fields+source+' AND '+' AND '.join(conditions)+' ORDER BY '+ordering+' LIMIT ?)')
        args.extend((*params,limit))
    # Each range contains at most one page. The final merge sorts at most five
    # pages, instead of filtering the entire independent-example prefix.
    query='SELECT * FROM ('+' UNION ALL '.join(branches)+''') ORDER BY
      cursor_kind,cursor_text,current_position,cursor_owner,cursor_sequence,n LIMIT ?'''
    args.append(limit)
    return reader.execute(query,args)
