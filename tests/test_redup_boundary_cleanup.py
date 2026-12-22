import copy
import unittest

from corporium import corpus
import test_inline_slots


class RedupBoundaryCleanupTests(unittest.TestCase):
    for name in ('setUp', 'tearDown', 'call', 'seed', 'entries', 'undo', 'draft', 'layer', 'annotate'):
        locals()[name] = getattr(test_inline_slots.SlotTests, name)

    def test_empty_gloss_cleanup_treats_tilde_like_other_morpheme_boundaries(self):
        for mark in ('-', '=', '＝', '+', '~'):
            for value, expected in [(mark, ''), (' '+mark+' ', ''),
                                    ('A'+mark, 'A'), (mark+'B', 'B'),
                                    ('A'+mark+mark+'B', 'A'+mark+'B'),
                                    ('A.'+mark+'B', 'A'+mark+'B'),
                                    ('A'+mark+'.B', 'A'+mark+'B')]:
                with self.subTest(mark=mark, value=value):
                    self.assertEqual(corpus.compact_gloss(value), expected)

    def test_filled_reduplication_and_bracket_contents_are_preserved(self):
        for value in ('INTS~厚的', '厚的~INTS', 'INTS~厚的.PL',
                      '[A~]', 'A<RED~>', 'A#sub[~]', 'look_after~RED'):
            with self.subTest(value=value):
                self.assertEqual(corpus.compact_gloss(value), value)
        # Keep the previous literal-tilde outcome; do not newly erase it.
        self.assertEqual(corpus.compact_gloss(r'\~'), '~')
        self.assertEqual(corpus.normalize_edited_pair(r'\~', ''), (r'\~', ''))

    def test_pair_cleanup_preserves_nonempty_forms_and_only_realigns_empty_pieces(self):
        for form, gloss, expected in [
            ('zub~zuzaan', '~', ('zub~zuzaan', '')),
            ('a~', 'A', ('a', 'A')), ('~a', 'A', ('a', 'A')),
            ('a~~b', 'A~B', ('a~b', 'A~B')),
            ('a~b', 'A.~B~', ('a~b', 'A~B')),
            ('a~~b', 'A~ZERO~B', ('a~~b', 'A~ZERO~B')),
            ('a=b', 'A~B', ('a=b', 'A~B')),
        ]:
            with self.subTest(form=form, gloss=gloss):
                self.assertEqual(corpus.normalize_edited_pair(form, gloss), expected)

    def test_inline_save_both_kinds_and_payloads_preserves_word_identity_layers_and_undo(self):
        entry = self.seed('#pass([ipa], (([zub~zuzaan],[INTS~thick]),), [translation])')
        code, example = self.call('/api/example-save', dict(body=dict(ipa='ipa',
            words=[dict(form='zub~zuzaan', gloss='INTS~thick')], targets=[])))
        self.assertEqual(code, 200, example)
        layer = self.layer()
        for kind, record in [('corpus', entry), ('independent', example)]:
            self.annotate(kind, record, layer)
            for slots in (True, False):
                with self.subTest(kind=kind, slots=slots):
                    draft = self.draft(kind, record)
                    old = copy.deepcopy(draft)
                    draft['body']['words'][0]['gloss'] = '~'
                    if not slots:
                        draft.pop('slot_ids')
                    code, result = self.call('/api/inline-save', draft)
                    self.assertEqual(code, 200, result)
                    saved = self.draft(kind, record)
                    self.assertEqual(saved['body']['words'][0]['gloss'], '')
                    self.assertEqual(saved['body']['words'][0]['form'], 'zub~zuzaan')
                    self.assertEqual(saved['slot_ids'], old['slot_ids'])
                    self.assertEqual(saved['cells'], old['cells'])
                    self.assertEqual(self.undo()[0], 200)
                    self.assertEqual(self.draft(kind, record)['body']['words'][0]['gloss'], 'INTS~thick')
                    self.assertEqual(self.undo('redo')[0], 200)
                    self.assertEqual(self.draft(kind, record)['body']['words'][0]['gloss'], '')
                    self.assertEqual(self.undo()[0], 200)

    def test_full_edit_cleans_changed_pair_without_rewriting_untouched_material(self):
        entry = self.seed('#pass([ipa], (([a~b],[A~B]),([old],[~])), [translation])')
        entry['notes'] = ''
        entry['words'][0]['gloss'] = '~'
        code, result = self.call('/api/save', entry)
        self.assertEqual(code, 200, result)
        words = self.entries()[0]['words']
        self.assertEqual(words[0]['gloss'], '')
        self.assertEqual(words[1]['gloss'], '~')
        self.assertEqual(self.undo()[0], 200)
        self.assertEqual(self.entries()[0]['words'][0]['gloss'], 'A~B')

    def test_full_independent_save_uses_same_cleanup(self):
        code, example = self.call('/api/example-save', dict(body=dict(
            words=[dict(form='a~b', gloss='A~B')], targets=[])))
        self.assertEqual(code, 200, example)
        draft = self.draft('independent', example)
        draft['body']['words'][0]['gloss'] = '~'
        code, result = self.call('/api/example-save', dict(id=example['id'],
            revision=draft['revision'], body=draft['body']))
        self.assertEqual(code, 200, result)
        self.assertEqual(self.draft('independent', example)['body']['words'][0]['gloss'], '')
        self.assertEqual(self.undo()[0], 200)
        self.assertEqual(self.draft('independent', example)['body']['words'][0]['gloss'], 'A~B')
