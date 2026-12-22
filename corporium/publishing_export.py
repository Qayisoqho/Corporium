"""Read-only publishing snapshots and project-bound, short-lived output files.

JSON here is an HTTP interchange value, never a second authoritative sentence body.
"""
import base64
import binascii
import io
import re
import tempfile
import zipfile
from pathlib import Path

from corporium import annotations
from corporium import language_exchange

MAX_BYTES = 14 * 1024 * 1024
MAX_SENTENCES = 20000
EXTENSIONS = {'.tex', '.typ', '.png', '.svg'}


def snapshot(db, body, lid):
    text = db.execute('SELECT id,title FROM texts WHERE id=? AND language_id=?',
                      (body.get('id'), lid)).fetchone()
    if not text:
        raise ValueError('请选择当前语言的文本')
    rows = [dict(r) for r in db.execute(
        'SELECT e.id,e.position,t.language_id FROM entries e JOIN texts t ON t.id=e.text_id '
        'WHERE e.text_id=? ORDER BY e.position,e.id LIMIT ?', (text['id'], MAX_SENTENCES + 1))]
    if not rows:
        raise ValueError('此文本暂无可导出的例句')
    if len(rows) > MAX_SENTENCES:
        raise ValueError('单次排版导出最多20000句，请按文本分批处理')
    records = []
    for start in range(0, len(rows), 200):
        batch = rows[start:start + 200]
        values = annotations.evidence_cards(db, 'corpus', batch)
        for row in batch:
            value = values[row['id']]
            value.setdefault('text_language_id', lid)
            records.append(dict(id=row['id'], position=row['position'], body=value))
    return dict(title=text['title'], records=records)


def safe_name(value):
    if not isinstance(value, str) or not value or len(value) > 180:
        raise ValueError('输出文件名无效')
    if value in ('.', '..') or re.search(r'[\\/:*?"<>|\x00-\x1f]', value) or value.endswith((' ', '.')):
        raise ValueError('输出文件名无效')
    if value.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(10)), *(f'LPT{i}' for i in range(10))}:
        raise ValueError('输出文件名无效')
    return value


def stage(dbpath, body):
    files = body.get('files')
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_SENTENCES:
        raise ValueError('请选择1至20000个输出文件')
    encoded = []
    names = set()
    total = 0
    for item in files:
        if not isinstance(item, dict):
            raise ValueError('输出文件格式无效')
        name = safe_name(item.get('name'))
        ext = Path(name).suffix.lower()
        if ext not in EXTENSIONS or name.casefold() in names:
            raise ValueError('输出文件类型无效或文件名重复')
        names.add(name.casefold())
        if ext == '.png':
            data = item.get('data')
            if not isinstance(data, str) or len(data) > MAX_BYTES * 4 // 3 + 4:
                raise ValueError('图片超过输出大小限制')
            try:
                raw = base64.b64decode(data, validate=True)
            except (ValueError, binascii.Error):
                raise ValueError('图片编码无效') from None
            if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
                raise ValueError('请选择PNG图片')
        else:
            text = item.get('text')
            if not isinstance(text, str):
                raise ValueError('排版源码须为文字')
            raw = text.encode('utf-8')
            if ext == '.svg' and not text.startswith('<svg xmlns="http://www.w3.org/2000/svg"'):
                raise ValueError('SVG文件格式无效')
        total += len(raw)
        if total > MAX_BYTES:
            raise ValueError('输出超过14MB，请按文本或减少所选内容后重试')
        encoded.append((name, raw))
    if len(encoded) == 1:
        name, raw = encoded[0]
    else:
        name = safe_name(body.get('name', 'Corporium')) + '.zip'
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
            for filename, content in encoded:
                archive.writestr(filename, content)
        raw = stream.getvalue()
    path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=Path(name).suffix, dir=language_exchange.STAGING.name, delete=False) as stream:
            path = Path(stream.name)
            stream.write(raw)
        token = language_exchange.stage(dbpath, path, 'publishing-export')
        return dict(name=name, data=base64.b64encode(raw).decode('ascii'), token=token, kind='publishing-export')
    except BaseException:
        if path:
            path.unlink(missing_ok=True)
        raise
