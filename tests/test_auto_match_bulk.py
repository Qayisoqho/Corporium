"""The bulk source projection must be identical to canonical per-owner inputs."""
import unittest
from unittest.mock import patch
from corporium import auto_match_bulk
from corporium import auto_match_index
from corporium import auto_match_sources
from corporium import grammar
from corporium import lexicon
from corporium import save_validation
from corporium import server
import test_sentence_dictionary as fixture


class BulkSourceTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','entry','detail','undo'):
        locals()[name]=getattr(fixture.SentenceDictionaryTests,name)

    def prepare(self,db,minimum):
        tags=grammar.listing(db);names={t['id']:t['symbol'] for t in tags};lookups={}
        for tag in tags:
            for label in (tag['symbol'],*tag['aliases']):lookups.setdefault(tag['language_id'],{})[label.casefold()]=tag['id']
        with patch.object(auto_match_bulk,'MIN_OWNERS',minimum):
            auto_match_index.prepare(db,'ordos','',tags,lookups,names,auto_match_sources.word_cache(db,_pinned=True))

    def image(self,db):
        return [tuple(r) for r in db.execute('''SELECT a.kind,a.owner_id,o.position,o.ordinal,o.unit,o.shadow,
          k.lid,k.match_form,k.match_gloss,k.form,k.gloss,k.display_form,k.alias,k.form_key,k.edge_key,k.all_key,k.gloss_key
          FROM auto_match_occurrences o JOIN auto_match_owners a ON a.id=o.owner JOIN auto_match_keys k ON k.id=o.key_id
          ORDER BY a.kind,a.owner_id,o.position,o.ordinal''')]

    def reset(self,db):
        proof=save_validation.snapshot(db)
        auto_match_index.initialize(db);save_validation.initialize(db,proof)

    def test_complete_source_projection_matches_for_unicode_splits_shadow_and_special_fallback(self):
        pairs=[('a','A'),('a-b','A-B'),('a-a','A-A'),('ǰi','home'),('ǰi','home'),
               ('#',''),('ir<e>','go<IPFV>'),('a~a','A~A'),('x',''),('a\\#','A')]
        for kind in ('corpus','independent'):self.source(kind,pairs)
        self.entry('a','A');self.entry('b','B');self.entry('ǰi','home')
        with server.connect(audit=False) as db:
            db.execute('BEGIN');self.reset(db);self.prepare(db,10**9);expected=self.image(db)
            self.reset(db);self.prepare(db,0);self.assertEqual(self.image(db),expected)
            self.assertFalse(db.execute('SELECT 1 FROM auto_match_dirty LIMIT 1').fetchone())
        with server.connect(audit=False) as db:
            expected=lexicon.auto_link_plan(db,'ordos',prepare_index=False,_persistent=False)
            self.assertEqual(lexicon.auto_link_plan(db,'ordos',prepare_index=True,_persistent=False),expected)

    def test_bulk_failure_rolls_back_projection_and_keeps_source_and_history(self):
        self.source('corpus',[('a','A'),('a-b','A-B')]);self.source('independent',[('a','A')])
        self.entry('a','A')
        with server.connect(audit=False) as db:
            db.execute('BEGIN');self.prepare(db,0)
            before=self.image(db);clock=db.execute('SELECT identity,epoch FROM derived_change_state').fetchall()
            history=db.execute('SELECT count(*) FROM undo_steps').fetchone()[0]
            proof=save_validation.snapshot(db)
        publish=auto_match_bulk._publish
        def fail(*args):
            publish(*args)
            raise RuntimeError('bulk failure after projection write')
        with self.assertRaisesRegex(RuntimeError,'bulk failure'):
            with server.connect(audit=False) as db:
                db.execute('BEGIN');db.execute("INSERT OR IGNORE INTO auto_match_dirty SELECT 'corpus',id FROM entries UNION ALL SELECT 'independent',id FROM dictionary_examples")
                with patch.object(auto_match_bulk,'_publish',side_effect=fail):self.prepare(db,0)
        with server.connect(audit=False) as db:
            self.assertEqual(self.image(db),before)
            self.assertEqual([tuple(r) for r in db.execute('SELECT identity,epoch FROM derived_change_state')],[tuple(r) for r in clock])
            self.assertEqual(db.execute('SELECT count(*) FROM undo_steps').fetchone()[0],history)
            self.assertEqual(save_validation.snapshot(db),proof)


if __name__=='__main__':unittest.main()
