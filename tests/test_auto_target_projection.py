"""Guarded scalar dictionary projection retains canonical definition semantics."""
import unittest
from corporium import auto_target_projection
from corporium import dictionary_rows
from corporium import grammar
from corporium import lexicon
from corporium import server
import test_sentence_dictionary as fixture


class TargetProjectionTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','entry'):
        locals()[name]=getattr(fixture.SentenceDictionaryTests,name)

    def test_ordinary_multiple_usages_and_senses_keep_complete_candidates(self):
        self.api('lexeme-save',dict(headword='ǰi',body=dict(usages=[
            dict(pos='n',senses=[dict(short_gloss='home',definition='research definition'),dict(short_gloss='house')]),
            dict(pos='v',senses=[dict(short_gloss='live'),dict(short_gloss='')])],notes='unrelated notes')))
        with server.connect(audit=False) as db:
            target=dictionary_rows.targets(db,[db.execute("SELECT id FROM lexemes WHERE headword='ǰi'").fetchone()[0]]).popitem()[1]
            projected=auto_target_projection.bodies(db,[target])
            self.assertIn(target['id'],projected)
            self.assertEqual(list(lexicon.auto_definitions(target,{},{})),
                list(lexicon.auto_definitions(dict(target,body=projected[target['id']]),{},{})))
            self.assertEqual(list(lexicon.auto_definitions(target,{},{})),
                list(auto_target_projection.definitions(dict(target,body=projected[target['id']]),{},{})))

    def test_features_variants_and_additions_keep_complete_original_path(self):
        tag=self.api('grammar-save',dict(symbol='SG',explanation='single'))['id']
        values=[self.entry('a','A',features=[tag]),self.entry('b','B',variants=[dict(form='c')])]
        values.append(self.api('lexeme-save',dict(headword='d',body=dict(usages=[dict(senses=[dict(short_gloss='D',gloss_addition='SG')])]))))
        with server.connect(audit=False) as db:
            targets=dictionary_rows.targets(db,[row['id'] for row in values])
            self.assertEqual(auto_target_projection.bodies(db,list(targets.values())),{})

    def test_invalid_parent_order_is_never_accepted_as_an_ordinary_projection(self):
        target=self.entry('a','A')
        with server.connect(audit=False) as db:
            db.execute("UPDATE dictionary_value_rows SET node=-1 WHERE target_kind='lexeme' AND target_id=? AND slot='short_gloss'",(target['id'],))
            self.assertEqual(auto_target_projection.bodies(db,[dict(target,target_kind='lexeme')]),{})


if __name__=='__main__':unittest.main()
