"""Immutable creation dates travel inside entry bodies; missing means unknown."""
from datetime import datetime, timezone

ORDERS = ('@added-asc', '@added-desc')

def parse(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError('添加时间格式无效')
    try:
        date = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if date.tzinfo is None:
            raise ValueError()
        return date.astimezone(timezone.utc).isoformat(timespec='microseconds')
    except (ValueError, OverflowError):
        raise ValueError('添加时间须包含有效日期和时区') from None

def stamp(data, old=None,*,imported=False,source_date=None):
    # Never accept a client-supplied date while creating/editing a normal entry.
    data.pop('created_at', None)
    if imported and old is None:
        value=parse(source_date)
        if value is not None:data['created_at']=value
        return data
    if old is None:
        data['created_at'] = datetime.now(timezone.utc).isoformat(timespec='microseconds')
    elif old.get('created_at') is not None:
        data['created_at'] = parse(old['created_at'])
    return data

def imported(db, table, xid, source):
    assert table in ('lexemes', 'morphemes')
    from corporium import record_sources
    data = record_sources.read(db,table,xid)
    data.pop('created_at', None)
    value = parse(source.get('created_at'))
    if value is not None:
        data['created_at'] = value
    record_sources.write(db,table,xid,data,bump=False)

def sort_rows(rows, order):
    if order not in ORDERS:
        raise ValueError('排序方式无效')
    # Unknown dates always follow dated entries, including descending order.
    known, unknown = [], []
    for row in rows:
        value = parse(row['body'].get('created_at'))
        (known if value else unknown).append((value, row))
    known.sort(key=lambda x: x[1]['id'])
    known.sort(key=lambda x: x[0], reverse=order == '@added-desc')
    unknown.sort(key=lambda x: x[1]['id'])
    return [r for _, r in known+unknown]

def sql_order(order, alias, *, date=None):
    if order not in ORDERS:
        raise ValueError('排序方式无效')
    if date is None:date = "json_extract("+alias+".body,'$.created_at')"
    direction = 'ASC' if order == '@added-asc' else 'DESC'
    return f'{date} IS NULL ASC,{date} {direction},{alias}.id ASC'


def relational_date(alias, kind):
    return (f"(SELECT d.value FROM dictionary_value_rows d WHERE d.target_kind='{kind}' "
            f"AND d.target_id={alias}.id AND d.parent=0 AND d.slot='created_at' LIMIT 1)")
