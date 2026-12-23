"""Read optional stylistic features from bounded OpenType tables."""
import re
from struct import unpack_from, error

TAG = re.compile(r"ss(?:0[1-9]|1[0-9]|20)|cv(?:0[1-9]|[1-9][0-9])|salt|liga|dlig|smcp|c2sc|hist|calt|hlig|swsh|onum|lnum|tnum|pnum|zero|frac|ordn|kern")
ROWS = ("ipa", "morpheme", "gloss", "translation")


def validate(settings):
    if not isinstance(settings, dict) or any(row not in ROWS or not isinstance(values, dict)
        or any(not TAG.fullmatch(tag) or type(value) is not int or not 0 <= value <= 99
               for tag, value in values.items()) for row, values in settings.items()):
        raise ValueError('OpenType 设置无效')


def names(table):
    result = {}
    if len(table) < 6:
        return result
    _, count, start = unpack_from(">HHH", table)
    for i in range(min(count, (len(table)-6)//12)):
        platform, _, lang, key, length, offset = unpack_from(">6H", table, 6+12*i)
        if key < 256 or platform not in (0, 3) or length > 512:
            continue
        text = table[start+offset:start+offset+length].decode("utf-16-be", "ignore").strip()
        if text and (key not in result or lang == 0x409):
            result[key] = text
    return result


def features(tables):
    labels = names(tables.get(b"name", b""))
    found = {}
    for table in (tables.get(b"GSUB"), tables.get(b"GPOS")):
        if not table:
            continue
        try:
            base, = unpack_from(">H", table, 6)
            count, = unpack_from(">H", table, base)
            for i in range(count):
                raw, offset = unpack_from(">4sH", table, base+2+6*i)
                tag = raw.decode("ascii", "replace")
                if not TAG.fullmatch(tag):
                    continue
                item = found.setdefault(tag, dict(tag=tag, label="", choices=[]))
                pos = base+offset
                params, = unpack_from(">H", table, pos)
                if params and tag.startswith(("ss", "cv")):
                    pos += params
                    _, key = unpack_from(">HH", table, pos)
                    item["label"] = labels.get(key, "")
                    if tag.startswith("cv"):
                        n, first = unpack_from(">HH", table, pos+8)
                        item["choices"] = [labels.get(first+j, str(j+1)) for j in range(min(n, 99))]
        except error:
            continue
    return sorted(found.values(), key=lambda f: (not f["tag"].startswith(("ss", "cv")), f["tag"]))
