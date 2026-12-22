"""Page reads preserve complete sentence/annotation semantics and identities."""
import unittest
import sqlite3
from contextlib import closing
from unittest.mock import patch

from corporium import annotations
from corporium import corpus_search
from corporium import gloss_inheritance
from corporium import lexicon
from corporium import read_views
from corporium import sentence_rows
from corporium import server
import test_dictionary_layers
import source_fixtures


class SentencePageReadTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','args','undo','layer','entry','link'):
        locals()[name]=getattr(test_dictionary_layers.DictionaryLayerTests,name)

    def fixture(self,kind):
        if not hasattr(self,'page_target'):
            self.layer('short_gloss');self.layer('pos');self.page_target=self.entry()
            self.page_layer=self.api('layer-save',dict(name='IPA note',font='Junicode',anchor='ipa'))
        src=self.source(kind,[('mala','old'),('other','')]);self.link(src,self.page_target)
        layer=self.page_layer
        snapshot=self.api('annotations?kind='+kind+'&id='+src['id'])
        self.api('annotation-save',dict(kind=kind,id=src['id'],revision=snapshot['revision'],before=snapshot['cells'],layers=snapshot['layers'],
            cells=[dict(unit_id=annotations.SENTENCE,layer_id=layer['id'],value='a\u0301 漢字')],discard=[]))
        return src

    def test_complete_batched_snapshots_match_single_reads_for_both_kinds(self):
        for kind in ('corpus','independent'):
            src=self.fixture(kind)
            with server.connect(audit=False) as db:
                expected=annotations.get(db,kind,src['id'])
                with patch.object(sentence_rows,'read',wraps=sentence_rows.read) as reads:
                    actual=annotations.get_many(db,kind,[src['id'],src['id']])[src['id']]
                self.assertEqual(actual,expected)
                self.assertEqual(reads.call_count,1)
                actual['body']['words'][0]['form']='caller edit'
                self.assertEqual(annotations.get(db,kind,src['id']),expected)

    def test_display_batches_match_full_independent_cards(self):
        src=self.fixture('independent')
        with server.connect(audit=False) as db:
            expected=annotations.independent_card(db,src['id'])
            self.assertEqual(annotations.independent_cards(db,[src['id']])[src['id']],expected)

    def test_shared_page_support_matches_existing_media_and_attribution_reads(self):
        from corporium import sentence_support, collaborators, object_media, timeline
        corpus=self.fixture('corpus');independent=self.fixture('independent')
        with server.connect(audit=False) as db:
            keys=['corpus:'+corpus['id'],'independent:'+independent['id']]
            actual=sentence_support.read(db,[*keys,keys[0]],server.sentence_clips)
            self.assertEqual(len(actual['items']),2)
            self.assertEqual(actual['items'][keys[0]],dict(audio=server.sentence_clips(db,[corpus['id']])[corpus['id']],people=collaborators.batch(db,'corpus',[corpus['id']])[corpus['id']]))
            self.assertEqual(actual['items'][keys[1]],dict(audio=server.sentence_clips(db,['independent:'+independent['id']])['independent:'+independent['id']],people=collaborators.batch(db,'independent',[independent['id']])[independent['id']],media=object_media.independent_listings(db,[independent['id']])[independent['id']]))
            self.assertEqual(actual['people']['speakers'],timeline.hierarchy.catalog(db)['speakers'])
            with self.assertRaises(ValueError):sentence_support.read(db,['invalid:x'],server.sentence_clips)
            with self.assertRaises(ValueError):sentence_support.read(db,['corpus:'+str(n) for n in range(201)],server.sentence_clips)

    def test_batch_headers_and_bodies_share_one_snapshot_across_external_commit(self):
        src=self.fixture('corpus')
        with closing(sqlite3.connect(server.DB)) as setup:setup.execute('PRAGMA journal_mode=WAL')
        with server.connect(audit=False) as db:
            expected=annotations.get(db,'corpus',src['id']);db.commit()
            original=sentence_rows.read;changed=False
            def concurrent(reader,kind,ids):
                nonlocal changed
                if not changed:
                    changed=True
                    with server.connect(audit=False) as writer:
                        body=original(writer,'corpus',[src['id']])[src['id']]
                        body['translation']='new committed translation';body['raw']='';body['edited']=True
                        source_fixtures.replace(writer,'entries',src['id'],body,bump=True)
                return original(reader,kind,ids)
            with patch.object(sentence_rows,'read',side_effect=concurrent):
                actual=annotations.get_many(db,'corpus',[src['id']])[src['id']]
            self.assertEqual(actual,expected)
        with server.connect(audit=False) as db:
            self.assertEqual(annotations.get(db,'corpus',src['id'])['body']['translation'],'new committed translation')

    def test_corpus_page_matches_full_enrichment_and_cached_cards_skip_body_reads(self):
        self.fixture('corpus')
        def previous_enrich(db,items,**kwargs):
            gloss_inheritance.prefetch(db,'corpus',[item['id'] for item in items])
            for item in items:gloss_inheritance.resolve(db,'corpus',item['id'],item)
            for item in items:annotations.enrich(db,item,'corpus',item['id'])
            lexicon.attach_units(db,items)
        with server.connect(audit=False) as db:
            with patch.object(corpus_search,'CARDS',read_views.Cache(24*1024**2)),patch.object(lexicon,'enrich',previous_enrich):
                expected=corpus_search.search(db,dict(page_size=100),'ordos')
            with patch.object(corpus_search,'CARDS',read_views.Cache(24*1024**2)):
                with patch.object(sentence_rows,'read',wraps=sentence_rows.read) as reads:
                    actual=corpus_search.search(db,dict(page_size=100),'ordos')
                self.assertEqual(actual,expected);self.assertEqual(reads.call_count,1)
                with patch.object(sentence_rows,'read',side_effect=AssertionError('cached identities must precede source expansion')):
                    self.assertEqual(corpus_search.search(db,dict(page_size=100),'ordos'),expected)
                actual['items'][0]['words'].clear()
                self.assertEqual(corpus_search.search(db,dict(page_size=100),'ordos'),expected)


if __name__=='__main__':unittest.main()
