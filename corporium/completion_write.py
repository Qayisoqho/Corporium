"""Persist annotation edits against source rows, never against display objects.

The edited view supplies only fields that annotation is allowed to change.
Everything else, including unknown research extensions, comes from the source.
This module is private to automatic annotation; association writers are unchanged.
"""
from copy import deepcopy

from corporium import lexicon
from corporium import sentence_rows


WORD_FIELDS = ('form', 'gloss', 'morph_groups', 'infix_confirmation', 'gloss_frozen')


def project(source, analyzed, positions, *, kind, word_sources=None):
    word_sources = word_sources or {}
    def prior_word(i):return {**source['words'][i], **word_sources.get(i, {})}
    result = dict(source, words=list(source['words']))
    if len(result['words']) != len(analyzed['words']):
        raise ValueError('词格数量已变化，请重新预览')
    for i in positions:
        word = prior_word(i)
        for key in WORD_FIELDS:
            if key in analyzed['words'][i]:word[key] = deepcopy(analyzed['words'][i][key])
            else:word.pop(key, None)
        result['words'][i] = word
    # Cleanup may remove a relation/identity in another word of the same sentence.
    for i, word in enumerate(analyzed['words']):
        prior = word_sources.get(i, source['words'][i])
        if word.get('redup_id') != prior.get('redup_id'):
            if i not in positions:result['words'][i] = prior_word(i)
            else:result['words'][i] = dict(result['words'][i])
            if 'redup_id' in word:result['words'][i]['redup_id'] = word['redup_id']
            else:result['words'][i].pop('redup_id', None)
    for key in ('reduplications',):
        if key in analyzed:result[key] = deepcopy(analyzed[key])
        else:result.pop(key, None)
    if source.get('reduplications') != analyzed.get('reduplications'):
        from corporium.reduplication import REVIEW_WARNING
        warnings = [w for w in source.get('warnings', []) if w != REVIEW_WARNING]
        if REVIEW_WARNING in analyzed.get('warnings', []):warnings.append(REVIEW_WARNING)
        if warnings or 'warnings' in source:result['warnings'] = warnings
    if kind == 'corpus':result['edited'] = True
    return result


def source(db, detail):
    value = detail.get('_completion_source')
    return value if value is not None else sentence_rows.one(db, detail['kind'], detail['id'])


def corpus_save(db, detail, body, stored, prior, changed, structural):
    """One source write and one synchronization, with bounded prefetched inputs."""
    rid = detail['id']
    state = detail.get('_completion_units')
    if state is None:state = lexicon.prepare_sync(db, [rid])[rid]
    units, _ = state
    words = [u for u in units if u['kind'] == 'word']
    children = {w['id']: [] for w in words}
    for unit in units:
        if unit['kind'] == 'morpheme':children[unit['parent_id']].append(unit['id'])
    stable = (not structural and prior.get('reduplications') == stored.get('reduplications')
              and len(words) == len(body['words']) and
              all(len(children[words[i]['id']]) == len(body['words'][i]['morphemes'])
                  and not any(body['words'][i].get(k) for k in ('morph_groups', 'infix_confirmation', 'redup_id'))
                  and all(m['kind'] == 'simple' for m in body['words'][i]['morphemes']) for i in changed))
    sentence_rows.write(db, 'corpus', rid, stored, previous=prior)
    if stable:
        lexicon.sync_entry(db, rid, preserve_complex=True, preserve_slots=True,
                          word_positions=changed, analyzed_body=body, stored_body=stored,
                          source=stored, unit_state=state)
    else:
        morph_ids = {w['id']: children[w['id']] for i, w in enumerate(words) if i not in structural}
        lexicon.sync_entry(db, rid, [w['id'] for w in words], morph_ids,
                          preserve_complex=True, analyzed_body=body, stored_body=stored,
                          source=stored, unit_state=state)
