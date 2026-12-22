import copy
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from corporium import analysis_workspace as analysis
from corporium import morpheme_citation_search as citations
from corporium import server
import test_sentence_search_index as fixture


class CitationSearchTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','seed','entries','undo','api','word','example','detail','link','compare'):
        locals()[name] = getattr(fixture.SentenceSearchIndexTests, name)

    def target(self, spelling):
        return self.api('morpheme-save', dict(form=spelling, body=dict(gloss='G', entry_type='unspecified')))

    def analyze(self, text, **extra):
        conditions=[dict(field='morpheme',value=text,mode=extra.pop('mode','exact'))]
        conditions += extra.pop('conditions', [])
        return self.api('analysis-run',dict(query=dict(scope={'source':'all'},conditions=conditions,**extra)))

    def test_literal_citations_all_markers_without_types_and_without_surface_inference(self):
        spellings=['-n','=n','+n','~n','n-','n=','n+','n~','<n>','.n','n.','pre-…-n','＝n']
        words=[('root-n','ROOT-G') for _ in spellings]
        e=self.seed('#pass([], ('+','.join('([root-n],[ROOT-G])' for _ in words)+'), [])')
        ex=self.example(words)
        for i,spelling in enumerate(spellings):
            target=self.target(spelling)
            for kind,row in [('corpus',e),('independent',ex)]:
                self.link(row,target,'1:host',word=i,kind=kind)
        for i,spelling in enumerate(spellings):
            with self.subTest(spelling=spelling):
                result=self.analyze(spelling)
                self.assertEqual(result['summary']['hits'],2)
                page=self.api('analysis-result?'+urlencode(dict(id=result['id'],language='ordos')))
                self.assertEqual({item['word'] for item in page['items']},{i})
                q=dict(field='morpheme',q=spelling,mode='exact',include_independent='true')
                result=self.compare(q)
                self.assertEqual((result['total'],result['tokens']),(2,2))
                self.assertEqual(self.compare(dict(q,source='all'),True)['total'],2)
        self.assertEqual(self.analyze('n')['summary']['hits'],2*len(words))
        self.assertEqual(self.analyze('-not-registered')['summary']['hits'],0)

    def test_modes_unicode_and_query_only_cleanup(self):
        e=self.seed('#pass([], (([root-n],[ROOT-G])), [])')
        x=self.target('-Ńx');self.link(e,x,'1:host')
        for query,mode,case,count in [('-Ńx','exact',True,1),('-ńx','exact',False,1),
                ('-ńx','exact',True,0),('-Ń','prefix',True,1),('Ńx','suffix',True,0),
                ('-Ń','contains',True,1),('=Ńx','exact',True,0)]:
            # Unmarked queries remain surface-form queries, not dictionary-name search.
            self.assertEqual(self.analyze(query,mode=mode,case=case)['summary']['hits'],count)
        with server.connect(audit=False) as db:
            with self.assertRaisesRegex(RuntimeError,'injected'):
                with patch.object(citations.Citations,'build',side_effect=RuntimeError('injected')):
                    with citations.prepare(db,'-Ńx'):pass
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_temp_master WHERE name LIKE 'morpheme_citation_%'").fetchone())
            with citations.prepare(db,'-Ńx',True,'exact') as context:
                self.assertEqual(context.positions('corpus',e['id']),[0])
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_temp_master WHERE name LIKE 'morpheme_citation_%'").fetchone())

    def test_citation_rename_relinks_undo_and_old_zero_result_cache(self):
        e=self.seed('#pass([], (([root-n],[ROOT-G])), [])')
        x=self.target('-n');self.link(e,x,'1:host')
        before=self.entries()[0]['words'][0]['form']
        self.assertEqual(self.analyze('-n')['summary']['hits'],1)
        x=self.api('morpheme?id='+x['id']);x['form']='=n';self.api('morpheme-save',x)
        self.assertEqual(self.analyze('-n')['summary']['hits'],0)
        self.assertEqual(self.analyze('=n')['summary']['hits'],1)
        self.assertEqual(self.entries()[0]['words'][0]['form'],before)
        self.undo()
        self.assertEqual(self.analyze('-n')['summary']['hits'],1)
        self.undo('redo')
        self.assertEqual(self.analyze('=n')['summary']['hits'],1)
        with server.connect(audit=False) as db:
            query=analysis.normalize(dict(scope={},conditions=[dict(field='morpheme',value='=n',mode='exact')]))
            old=copy.deepcopy(query);old['engine']=analysis.VERSION-1
            self.assertFalse(analysis.current_run(db,dict(version=analysis.version(db),id='old'),old))

    def test_script_spelling_and_whole_sentence_references(self):
        e=self.seed('#pass([], (([root-n],[ROOT-G])), [])')
        x=self.target('-n#sup[h]');self.link(e,x,'1:host')
        # A general citation to an example does not identify a word occurrence.
        self.api('example-save',dict(body=dict(words=[dict(form='root-n',gloss='ROOT-G')],targets=[dict(lexeme_id=x['id'])])))
        for query in ('-nh','-n#sup[h]'):
            self.assertEqual(self.analyze(query)['summary']['hits'],1)
            q=dict(field='morpheme',q=query,mode='exact',include_independent='true')
            self.assertEqual(self.compare(q)['total'],1)

    def test_combination_distance_negation_and_unlinked_occurrences(self):
        e=self.seed('#pass([], (([cat],[猫]),([root-n],[ROOT-G]),([root-n],[ROOT-G])), [])')
        n=self.word('cat',['猫']);self.link(e,n,'@word')
        m=self.target('-n');self.link(e,m,'1:host',word=1)
        with server.connect(audit=False) as db:
            noun=db.execute("SELECT id FROM category_classes WHERE language_id='ordos' AND kind='pos' AND name='名词'").fetchone()[0]
        condition=dict(field='class:'+noun,mode='belongs',relation='left',min=1,max=1,include_children=True)
        self.assertEqual(self.analyze('-n',conditions=[condition])['summary']['hits'],1)
        self.assertEqual(self.analyze('=n',conditions=[condition])['summary']['hits'],0)
        self.assertEqual(self.analyze('-n',conditions=[dict(condition,exclude=True)])['summary']['hits'],0)
        self.assertEqual(self.analyze('n')['summary']['hits'],2)


if __name__=='__main__':unittest.main()
