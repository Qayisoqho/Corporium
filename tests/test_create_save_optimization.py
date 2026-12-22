"""Regression and parity tests for create-and-save fast paths."""
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from corporium import corpus_search
from corporium import dictionary_targets
from corporium import example_groups
from corporium import lexicon
from corporium import morpheme_registry
from corporium import morphology
from corporium import save_validation
from corporium import server
import test_lexicon


class CreateSaveOptimizationTests(unittest.TestCase):
    setUp = test_lexicon.LexiconTests.setUp
    tearDown = test_lexicon.LexiconTests.tearDown
    call = test_lexicon.LexiconTests.call
    word = test_lexicon.LexiconTests.word
    undo = test_lexicon.LexiconTests.undo

    def ok(self, path, body=None):
        code, result = self.call('/api/' + path, body)
        self.assertEqual(code, 200, result)
        return result

    def prime_trusted(self):
        """Run one validated save so save_validation and example_groups are trusted."""
        w = self.word()
        draft = self.ok('lexeme?id=' + w['id'])
        draft['body']['notes'] = 'primed'
        self.ok('lexeme-save', draft)
        with server.connect(audit=False) as db:
            self.assertIsNotNone(save_validation.snapshot(db))
        return w

    def test_scoped_create_validation_skips_full_scan_and_keeps_invariants(self):
        seeded = self.prime_trusted()
        text = self.ok('import', {'title': 'T1', 'content': '#pass([a], (([w],[G]),), [tr])'})
        other = self.ok('save-language', {'name': 'Other', 'metadata': {}})['id']
        other_text = self.ok('import', {'title': 'T2', 'content': '#pass([b], (([x],[X]),), [tr2])', '_language': other})
        other_word = self.ok('lexeme-save', {'headword': 'otherw', 'body': {}, '_language': other})
        # Re-prime trusted state after language/import writes
        draft = self.ok('lexeme?id=' + seeded['id'])
        draft['body']['notes'] = 'primed2'
        self.ok('lexeme-save', draft)

        with patch.object(lexicon, 'validate_links', side_effect=AssertionError('unneeded global scan')):
            # 1. Corpus sentence create
            c = self.ok('sentence-create', {
                'kind': 'corpus',
                'text_id': text['id'],
                'body': {'ipa': 'new corpus', 'translation': 'tr', 'words': [{'form': 'w', 'gloss': 'G'}]},
                'layers': [], 'cells': [], 'slot_ids': ['new:1'],
            })
            self.assertTrue(c['id'])

            # 2. Independent example create
            ind = self.ok('sentence-create', {
                'kind': 'independent',
                'body': {'ipa': 'new indep', 'translation': 'tr', 'words': [], 'targets': []},
                'layers': [], 'cells': [], 'slot_ids': [],
            })
            self.assertTrue(ind['id'])

            # 3. Lexeme create
            lx = self.ok('lexeme-save', {'headword': 'freshlex', 'body': {'usages': [{'senses': [{'short_gloss': 'g'}]}]}})
            self.assertEqual(lx['headword'], 'freshlex')

            # 4. Morpheme create (including valid variant cleanup + relation to seeded lexeme)
            mp = self.ok('morpheme-save', {
                'form': '-fresh',
                'body': {
                    'gloss': 'FRS',
                    'variants': [{'form': '-fr'}, {'form': '  '}],
                    'relation': {'base_id': seeded['id'], 'type': 'derivation'},
                },
            })
            self.assertEqual(mp['form'], '-fresh')
            self.assertEqual(len(mp['body']['variants']), 1)

            # Invariants must still be enforced under scoped validation!
            # Missing text_id
            self.assertEqual(self.call('/api/sentence-create', {
                'kind': 'corpus', 'text_id': 'no-such-text',
                'body': {'ipa': 'bad', 'words': []}, 'layers': [], 'cells': [], 'slot_ids': [],
            })[0], 400)
            # Cross-language text_id
            self.assertEqual(self.call('/api/sentence-create', {
                'kind': 'corpus', 'text_id': other_text['id'], '_language': 'ordos',
                'body': {'ipa': 'bad', 'words': []}, 'layers': [], 'cells': [], 'slot_ids': [],
            })[0], 400)
            # Cross-language target on independent example
            self.assertEqual(self.call('/api/sentence-create', {
                'kind': 'independent',
                'targets': [{'lexeme_id': other_word['id']}],
                'body': {'ipa': 'bad', 'words': []},
                'layers': [], 'cells': [], 'slot_ids': [],
            })[0], 400)
            # Invalid writing type on new morpheme
            self.assertEqual(self.call('/api/morpheme-save', {
                'form': '-badw',
                'body': {'gloss': 'B', 'writings': [{'text': 'abc', 'type_id': 'missing-type'}]},
            })[0], 400)
            # Invalid semantic class on new morpheme
            self.assertEqual(self.call('/api/morpheme-save', {
                'form': '-bads',
                'body': {'gloss': 'B', 'semantic_classes': ['missing-class']},
            })[0], 400)
            # Cross-language base_id on new morpheme
            self.assertEqual(self.call('/api/morpheme-save', {
                'form': '-badrel',
                'body': {'gloss': 'B', 'relation': {'base_id': other_word['id'], 'type': 'derivation'}},
            })[0], 400)

    def test_example_groups_validate_changes_fast_path_and_guards(self):
        self.prime_trusted()
        # First independent create primes example_groups state if needed
        self.ok('sentence-create', {
            'kind': 'independent',
            'body': {'ipa': 'seed indep', 'words': [], 'targets': []},
            'layers': [], 'cells': [], 'slot_ids': [],
        })

        # Subsequent brand-new ungrouped independent example must take O(1) fast path
        with patch.object(example_groups, 'validate', side_effect=AssertionError('unneeded full example_groups.validate')):
            saved = self.ok('sentence-create', {
                'kind': 'independent',
                'body': {'ipa': 'fast indep', 'words': [], 'targets': []},
                'layers': [], 'cells': [], 'slot_ids': [],
            })
            self.assertTrue(saved['id'])

        # An external write to example_groups bumps epoch out of sync with changes;
        # next create must fall back to full example_groups.validate.
        with server.connect(audit=False) as db:
            db.execute("INSERT INTO example_groups(id,language_id,body,revision) VALUES('ext-g','ordos','{}',1)")
            db.execute("DELETE FROM example_groups WHERE id='ext-g'")
        with patch.object(example_groups, 'validate', wraps=example_groups.validate) as full_validate:
            self.ok('sentence-create', {
                'kind': 'independent',
                'body': {'ipa': 'after external write', 'words': [], 'targets': []},
                'layers': [], 'cells': [], 'slot_ids': [],
            })
            self.assertEqual(full_validate.call_count, 1)

    def test_corpus_create_view_update_receipt_stale_check_and_undo_redo(self):
        self.prime_trusted()
        text = self.ok('import', {
            'title': 'VU Text',
            'content': '#pass([s1], (([w1],[G1]),), [t1])\n\n#pass([s2], (([w2],[G2]),), [t2])',
        })
        rev0 = self.ok('undo-state?language=ordos')['workspace_revision']

        # Stale revision -> no _view_update receipt (client falls back safely)
        stale = self.ok('sentence-create', {
            'kind': 'corpus',
            'text_id': text['id'],
            'body': {'ipa': 's3', 'translation': 't3', 'words': []},
            'layers': [], 'cells': [], 'slot_ids': [],
            '_view_revision': '0' * 64,
            '_history_language': 'ordos',
        })
        self.assertNotIn('_view_update', stale)
        self.assertIn('_history', stale)

        # Fresh revision -> full _view_update create receipt with record, text_count, and embedded history
        rev1 = stale['_history']['workspace_revision']
        fresh = self.ok('sentence-create', {
            'kind': 'corpus',
            'text_id': text['id'],
            'body': {'ipa': 's4', 'translation': 't4', 'words': [{'form': 'w4', 'gloss': 'G4'}]},
            'layers': [], 'cells': [], 'slot_ids': ['new:1'],
            '_view_revision': rev1,
            '_history_language': 'ordos',
        })
        self.assertIn('_view_update', fresh)
        self.assertNotIn('_history', fresh)  # history lives inside _view_update
        vu = fresh['_view_update']
        self.assertTrue(vu['create'])
        self.assertEqual(vu['kind'], 'corpus')
        self.assertEqual(vu['id'], fresh['id'])
        self.assertEqual(vu['text_count'], 4)
        self.assertEqual(vu['record']['id'], fresh['id'])
        self.assertEqual(vu['record']['ipa'], 's4')
        with server.connect(audit=False) as db:
            expected_card = corpus_search.saved_card(db, fresh['id'])
        self.assertEqual(vu['record'], expected_card)
        actual_undo = self.ok('undo-state?language=ordos')
        self.assertEqual(vu['history'], actual_undo)
        self.assertEqual(vu['current'], actual_undo['workspace_revision'])

        # Undo and Redo restore count cleanly
        self.assertEqual(self.undo()[0], 200)
        self.assertEqual(self.ok('entries?text_id=' + text['id'])['total'], 3)
        self.assertEqual(self.undo('redo')[0], 200)
        self.assertEqual(self.ok('entries?text_id=' + text['id'])['total'], 4)

    def test_opt_in_embedded_history_and_counts_parity(self):
        self.prime_trusted()
        # Without opt-in keys: unchanged response shape
        plain_lex = self.ok('lexeme-save', {'headword': 'plain1', 'body': {}})
        self.assertNotIn('_history', plain_lex)
        self.assertNotIn('_counts', plain_lex)

        plain_morph = self.ok('morpheme-save', {'form': '-plain', 'body': {'gloss': 'P'}})
        self.assertNotIn('_history', plain_morph)
        self.assertNotIn('_counts', plain_morph)

        # With opt-in keys (language='ordos' and language='all')
        for hlang in ('ordos', 'all'):
            lx = self.ok('lexeme-save', {
                'headword': f'optlex_{hlang}',
                'body': {},
                '_history_language': hlang,
                '_include_counts': True,
            })
            self.assertEqual(lx['_history'], self.ok('undo-state?' + urlencode({'language': hlang})))
            self.assertEqual(lx['_counts'], self.ok('dictionary-counts?' + urlencode({'language': hlang})))

            mp = self.ok('morpheme-save', {
                'form': f'-optm_{hlang}',
                'body': {'gloss': 'OM'},
                '_history_language': hlang,
                '_include_counts': True,
            })
            self.assertEqual(mp['_history'], self.ok('undo-state?' + urlencode({'language': hlang})))
            self.assertEqual(mp['_counts'], self.ok('dictionary-counts?' + urlencode({'language': hlang})))

            ind = self.ok('sentence-create', {
                'kind': 'independent',
                'body': {'ipa': f'optind_{hlang}', 'words': [], 'targets': []},
                'layers': [], 'cells': [], 'slot_ids': [],
                '_history_language': hlang,
            })
            self.assertEqual(ind['_history'], self.ok('undo-state?' + urlencode({'language': hlang})))

    def test_lightweight_lexeme_and_morpheme_organization_parity(self):
        other = self.ok('save-language', {'name': 'Other', 'metadata': {}})['id']
        root = self.ok('dict-org-class-save', {'name': 'Nature'})
        child = self.ok('dict-org-class-save', {'name': 'Bird', 'parent_id': root['id']})
        order = self.ok('dict-org-order-save', {'name': 'Custom', 'alphabet': 'z b a'})

        seeded = []
        specs = [
            ('alpha', 'n.', [root['id']], '2026-01-01'),
            ('beta', 'v.', [child['id']], '2026-01-03'),
            ('beta', 'n.', [], '2026-01-02'),
            ('zeta', 'n.', [child['id']], '2026-01-05'),
            ('gamma', '', [], '2026-01-04'),
            ('aardvark', 'adj.', [root['id']], '2026-01-06'),
            ('delta', 'n.', [root['id']], '2026-01-07'),
            ('epsilon', 'v.', [], '2026-01-08'),
            ('eta', 'n.', [child['id']], '2026-01-09'),
            ('theta', 'adj.', [], '2026-01-10'),
            ('iota', 'n.', [root['id']], '2026-01-11'),
            ('kappa', 'v.', [child['id']], '2026-01-12'),
        ]
        from corporium import homonyms
        for hw, pos, scls, cdate in specs:
            body = {'semantic_classes': scls, 'created_at': cdate}
            if pos:
                body['usages'] = [{'pos': pos, 'senses': [{'short_gloss': hw}]}]
            payload = {'headword': hw, 'body': body}
            if any(x['headword'] == hw for x in seeded):
                with server.connect(audit=False) as db:
                    plan = homonyms.plan(db, 'ordos', hw)
                payload['homonym_confirmation'] = plan['token']
            seeded.append(self.ok('lexeme-save', payload))
        other_lex = self.ok('lexeme-save', {'headword': 'foreign_unclass', 'body': {}, '_language': other})

        morphs = []
        for idx in range(12):
            form = f'-m{12 - idx:02d}'
            cdate = f'2026-01-{idx + 1:02d}'
            morphs.append(self.ok('morpheme-save', {'form': form, 'body': {'gloss': f'G{idx}', 'created_at': cdate}}))

        # Compare optimized list_lexemes against full non-lightweight fallback across every mode!
        cases = [
            dict(language='ordos', sort_order='', page_size=10, focus=seeded[3]['id']),
            dict(language='ordos', sort_order='@added-desc', page_size=10, focus=seeded[0]['id']),
            dict(language='ordos', sort_order='@added-asc', page_size=10, focus=seeded[-1]['id']),
            dict(language='ordos', sort_order=order['id'], page_size=10, focus=seeded[0]['id']),
            dict(language='ordos', sort_order=order['id'], page_size=10, focus='nonexistent'),
            dict(language='ordos', sort_order='', semantic_class=root['id'], page_size=10, focus=seeded[3]['id']),
            dict(language='ordos', sort_order='', semantic_class=child['id'], page_size=10, focus=seeded[1]['id']),
            dict(language='ordos', sort_order='', semantic_class='@unclassified', page_size=10, focus=seeded[4]['id']),
            dict(language='all', sort_order='', semantic_class='@unclassified', page_size=10, focus=other_lex['id']),
            dict(language='ordos', sort_order='@classes', page_size=10, focus=seeded[2]['id']),
            dict(language='ordos', sort_order='@classes', sort_levels='pos,semantic', page_size=10, focus=seeded[3]['id']),
            dict(language='ordos', sort_order='@classes', sort_levels='pos,semantic,relation', page_size=10, focus=seeded[3]['id']),
            dict(language='ordos', sort_order=order['id'], page_size='all', focus=seeded[3]['id']),
        ]
        for query in cases:
            with self.subTest(query=query):
                optimized = self.ok('lexemes?' + urlencode(query))
                with patch.object(lexicon, '_lightweight_lexeme_list', return_value=None):
                    baseline = self.ok('lexemes?' + urlencode(query))
                self.assertEqual(optimized, baseline)

        # Morpheme listing focus parity across default & added sorts (multi-page)
        for order_val in ('', '@added-desc', '@added-asc'):
            full = self.ok('morphemes?' + urlencode({'language': 'ordos', 'sort_order': order_val, 'page_size': 'all'}))
            ids = [x['id'] for x in full['items']]
            for idx in (0, 9, 10, 11):
                mid = ids[idx]
                res = self.ok('morphemes?' + urlencode({'language': 'ordos', 'sort_order': order_val, 'page_size': 10, 'focus': mid}))
                self.assertTrue(res['focus_found'])
                self.assertEqual(res['page'], idx // 10 + 1)
                self.assertIn(mid, [x['id'] for x in res['items']])

    def test_morphology_options_reference_state_and_morpheme_detail(self):
        base = self.ok('lexeme-save', {'headword': 'rootw', 'body': {'usages': [{'senses': [{'short_gloss': 'root'}]}]}})
        affix = self.ok('morpheme-save', {'form': '-sfx', 'body': {'gloss': 'SFX'}})
        derived = self.ok('lexeme-save', {
            'headword': 'derivedw',
            'body': {
                'relation': {'base_id': base['id'], 'type': 'derivation'},
                'word_structure': {'analyses': [{'components': [
                    {'form': 'rootw', 'lexeme_id': base['id']},
                    {'form': '-sfx', 'lexeme_id': affix['id']},
                ]}]},
            },
        })
        empty_lex = self.ok('lexeme-save', {'headword': 'emptyw', 'body': {}})
        empty_morph = self.ok('morpheme-save', {'form': '-empty', 'body': {'gloss': 'E'}})
        other = self.ok('save-language', {'name': 'Other', 'metadata': {}})['id']

        with server.connect(audit=False) as db:
            # Brand-new empty entries return empty options list
            self.assertEqual(morphology.options(db, 'ordos', empty_lex['id'], editor=False)['entries'], [])
            self.assertEqual(morphology.options(db, 'ordos', empty_morph['id'], editor=True)['entries'], [])

            # Derived entry returns its forward base + component targets
            opts_der = {e['id'] for e in morphology.options(db, 'ordos', derived['id'], editor=False)['entries']}
            self.assertEqual(opts_der, {base['id'], affix['id']})

            # Base entry includes reverse incoming derived entry when editor=False, excludes when editor=True
            opts_base_view = {e['id'] for e in morphology.options(db, 'ordos', base['id'], editor=False)['entries']}
            opts_base_edit = {e['id'] for e in morphology.options(db, 'ordos', base['id'], editor=True)['entries']}
            self.assertIn(derived['id'], opts_base_view)
            self.assertNotIn(derived['id'], opts_base_edit)

            # dictionary_targets.reference_state for lexeme, morpheme, wrong language, missing
            self.assertEqual(dictionary_targets.reference_state(db, base['id'], 'ordos')['target_kind'], 'lexeme')
            self.assertEqual(dictionary_targets.reference_state(db, affix['id'], 'ordos')['target_kind'], 'morpheme')
            with self.assertRaises(ValueError):
                dictionary_targets.reference_state(db, base['id'], other)
            with self.assertRaises(ValueError):
                dictionary_targets.reference_state(db, 'missing-id', 'ordos')

            # morpheme_registry.detail returns headword via direct LEFT JOIN lexemes/morphemes
        analysis = derived['body']['word_structure']['analyses'][0]
        comp = analysis['components'][1]
        self.ok('morpheme-assign', {
            'lexeme_id': derived['id'],
            'components': [{'analysis_id': analysis['id'], 'component_id': comp['id']}],
            'morpheme_id': affix['id'],
            'morpheme_revision': affix['revision'],
            'lexeme_revision': derived['revision'],
        })
        with server.connect(audit=False) as db:
            det = morpheme_registry.detail(db, affix['id'], 'ordos')
            self.assertEqual(det['id'], affix['id'])
            self.assertEqual(len(det['components']), 1)
            self.assertEqual(det['components'][0]['headword'], 'derivedw')


if __name__ == '__main__':
    unittest.main()
