"""Explicit ambiguity choices, sentence pages and form suggestions on fake data."""
import json,sqlite3,unittest
from pathlib import Path
from contextlib import closing
from urllib.parse import urlencode
from corporium import auto_sentence_review, auto_preview_store, auto_persistent, auto_review_pages, replacement_preview
from corporium import server
import test_sentence_dictionary as base


class AutoSentenceReviewTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','args','undo'):
        locals()[name]=getattr(base.SentenceDictionaryTests,name)
    def entry(self,form,gloss,**body):
        confirmation=self.api('homonym-preview?'+urlencode(dict(language='ordos',form=form)))['token']
        return self.api('lexeme-save',dict(headword=form,homonym_confirmation=confirmation,body=dict(usages=[dict(pos='',senses=[dict(short_gloss=gloss)])],**body)))
    def plan(self,**values):return self.api('lexeme-auto-preview?'+urlencode(dict(language='ordos',reuse_preview='1',**values)))
    def page(self,p,**values):return self.api('lexeme-auto-sentences?'+urlencode(dict(language='ordos',token=p['token'],text_id=p['text_id'],ignore_symbols=p['ignore_symbols'],ignore_position=p['ignore_position'],**values)))
    def apply(self,p,**values):return self.api('lexeme-auto-link',dict(token=p['token'],text_id=p['text_id'],ignore_symbols=p['ignore_symbols'],ignore_position=p['ignore_position'],reuse_preview=True,mode='reviewed',selected=[])|values)
    def lookup(self,form,**values):return self.api('dictionary-link-candidates?'+urlencode(dict(language='ordos',form=form,**values)))
    def corpus_sources(self,n,pairs):
        words=''.join(f'([{form}],[{gloss}]),' for form,gloss in pairs)
        tid=self.api('import',dict(title='Synthetic batch',content='\n'.join(f'#pass([Source {i}], ({words}), [Context])' for i in range(n))))['id']
        return [dict(kind='corpus',id=e['id']) for e in self.api('entries?text='+tid+'&page_size=100')['items']]

    def test_ambiguity_choice_is_local_and_whole_scope_unique_selection_crosses_pages(self):
        a=self.entry('qa','A');b=self.entry('qa','A');self.entry('b','B')
        sources=self.corpus_sources(14,[('qa','A'),('b','B')])
        p=self.plan();page=self.page(p,page_size=12);self.assertEqual((page['total'],len(page['items'])),(14,12))
        binding=next(r for r in page['items'][0]['bindings'] if r['category']=='ambiguous')
        selected=next(c for c in binding['choices'] if c['lexeme_id']==b['id'])['key'];generation=self.api('undo-state')['generation']
        result=self.apply(p,selected=[selected],all_unique=True);self.assertEqual(result['count'],15)
        with server.connect(audit=False) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM lexical_links WHERE lexeme_id=?',(b['id'],)).fetchone()[0],1)
            self.assertEqual(db.execute('SELECT count(*) FROM lexical_links WHERE lexeme_id=?',(a['id'],)).fetchone()[0],0)
        self.assertEqual(self.api('undo-state')['generation'],generation+1);self.undo()
        self.assertEqual(self.detail(sources[0])['body']['words'][0]['gloss'],'A')
        with server.connect(audit=False) as db:self.assertEqual(db.execute('SELECT count(*) FROM lexical_links').fetchone()[0],0)

    def test_independent_morpheme_selection_and_review_filter_keep_source_units(self):
        self.entry('a','A');self.entry('a','A');self.entry('b','B')
        src=self.source('independent',[('b-a','B-A')]);self.source('corpus',[('b','B')]);p=self.plan(text_id='@independent')
        page=self.page(p,review='1');self.assertEqual(page['total'],1);item=page['items'][0]
        self.assertEqual((item['kind'],item['id']),('independent',src['id']))
        binding=next(r for r in item['bindings'] if r['category']=='ambiguous');self.assertEqual((binding['word'],binding['unit']),(0,'1:host'))
        self.apply(p,selected=[binding['choices'][1]['key']]);after=self.detail(src)
        self.assertEqual(after['body']['words'][0]['gloss'],'B-A');self.assertEqual(len(after['body']['targets']),1)

    def test_duplicate_or_stale_choices_reject_the_entire_batch(self):
        a=self.entry('a','A');self.entry('a','A');src=self.source('corpus',[('a','A')]);p=self.plan();choices=self.page(p)['items'][0]['bindings'][0]['choices']
        before=self.api('undo-state')['generation']
        status,_=self.call('/api/lexeme-auto-link',dict(token=p['token'],reuse_preview=True,mode='reviewed',selected=[c['key'] for c in choices]));self.assertEqual(status,400)
        self.assertEqual(self.api('undo-state')['generation'],before)
        a=self.api('lexeme?id='+a['id']);a['body']['notes']='dictionary changed';self.api('lexeme-save',a)
        status,_=self.call('/api/lexeme-auto-sentences?'+urlencode(dict(language='ordos',token=p['token'])));self.assertEqual(status,400)
        with server.connect(audit=False) as db:self.assertEqual(db.execute('SELECT count(*) FROM lexical_links').fetchone()[0],0)

    def test_one_unique_occurrence_can_be_excluded_from_all_pages(self):
        self.entry('b','B');sources=self.corpus_sources(3,[('b','B')]);p=self.plan();page=self.page(p)
        key=page['items'][0]['bindings'][0]['choices'][0]['key'];result=self.apply(p,all_unique=True,excluded=[key]);self.assertEqual(result['count'],2)

    def test_persistent_review_pages_decode_only_the_chosen_sentence(self):
        self.entry('a','A');self.entry('a','A');self.entry('b','B')
        self.corpus_sources(3,[('a','A'),('b','B')])
        public=self.plan()
        with server.connect(audit=False) as db:
            plan=auto_sentence_review.saved(db,'ordos',public['token']);options=(plan['text_id'],plan['ignore_symbols'],plan['ignore_position'])
            path=Path(server.DB).parent/'typed-review.sqlite3'
            with closing(sqlite3.connect(path)) as cache,cache:
                cache.row_factory=sqlite3.Row;auto_persistent.initialize(cache);cache.execute("INSERT INTO auto_state VALUES(1,1,'policy',1)")
                owners={}
                for name in auto_review_pages.CATEGORIES:
                    for row in plan.get(name,[]):owners.setdefault((row.get('owner_kind','corpus'),row['entry_id']),row)
                for (kind,rid),row in owners.items():cache.execute('INSERT INTO auto_owners VALUES(?,?,?,?,?,?,1,NULL)',(kind,rid,'t',row['sentence_position'],row['title'],0))
                builder=auto_persistent.Builder(cache)
                for name in auto_review_pages.CATEGORIES:
                    for sequence,row in enumerate(plan.get(name,[])):
                        n=builder.count;builder.append(row);cache.execute('INSERT INTO auto_sort VALUES(?,?,?,?,?,?,1,NULL)',(n,name,0,row.get('owner_kind','corpus'),row['entry_id'],sequence))
                builder.flush()
            matches=auto_persistent.PersistentMatches(path,1);frozen={**plan,'matches':matches,**{name:auto_review_pages.Category(matches,name) for name in auto_review_pages.CATEGORIES[1:]}}
            self.assertTrue(auto_preview_store.remember(db,'ordos',frozen,options))
        page=self.page(frozen,page_size=1);self.assertEqual((page['total'],len(page['items'])),(3,1))
        self.assertEqual({b['category'] for b in page['items'][0]['bindings']},{'matches','ambiguous'})
        choice=next(b for b in page['items'][0]['bindings'] if b['category']=='ambiguous')['choices'][0]['key']
        self.assertEqual(self.apply(frozen,selected=[choice])['count'],1)

    def test_exact_variants_homonyms_and_boundary_differences_remain_distinct(self):
        x=self.entry('root','R',variants=[dict(form='surface')]);self.entry('root','OTHER');self.entry('-AAd','CVB');self.entry('=AAd','CL')
        self.assertEqual({r['link_match']['kind'] for r in self.lookup('root')['items']},{'exact'})
        self.assertEqual(self.lookup('surface')['items'][0]['id'],x['id']);self.assertEqual(self.lookup('surface')['items'][0]['link_match']['kind'],'variant')
        exact=self.lookup('-AAd')['items'];self.assertEqual([r['headword'] for r in exact],['-AAd'])
        more=self.lookup('-AAd',similar='1')['items'];self.assertEqual(next(r['link_match']['kind'] for r in more if r['headword']=='=AAd'),'boundary')

    def test_marked_alternatives_share_one_selector_and_never_become_strict_matches(self):
        self.entry('stem','S');alternative=self.entry('stem-','S');src=self.source('corpus',[('stem','S')]);p=self.plan()
        page=self.page(p);self.assertEqual(len(page['items'][0]['bindings']),1);binding=page['items'][0]['bindings'][0]
        self.assertEqual(binding['category'],'suggestions');self.assertEqual(len(binding['choices']),2)
        choice=next(c for c in binding['choices'] if c['lexeme_id']==alternative['id'])
        self.assertEqual(self.apply(p,selected=[choice['key']])['count'],1)

    def test_suggestions_follow_language_revision_and_do_not_filter_by_old_gloss(self):
        x=self.entry('éle','NEW');self.assertEqual(self.lookup('e\u0301le',gloss='OLD')['items'][0]['id'],x['id'])
        other=self.api('save-language',dict(name='Other',metadata={}))['id']
        self.assertFalse(self.api('dictionary-link-candidates?'+urlencode(dict(language=other,form='éle')))['items'])
        x['headword']='changed';self.api('lexeme-save',x);self.assertFalse(self.lookup('éle')['items'])
        self.assertEqual(self.lookup('changed')['items'][0]['id'],x['id'])

    def test_sentence_presentation_translates_only_system_reasons(self):
        import copy
        from corporium import ui_localization
        candidate=dict(match_reason='词形一致；简短释义「A」 完整匹配',headword='词形一致',definition='词形一致',short_gloss='词形一致')
        original=dict(items=[dict(kind='corpus',title='词形一致',words=[dict(form='词形一致',gloss='词形一致')],bindings=[dict(reason='',form='词形一致',gloss='词形一致',choices=[candidate])])])
        before=copy.deepcopy(original);translated=ui_localization.present(original,'/api/lexeme-auto-sentences','en');item=translated['items'][0]
        self.assertNotEqual(item['bindings'][0]['choices'][0]['match_reason'],candidate['match_reason'])
        self.assertEqual(item['title'],original['items'][0]['title']);self.assertEqual(item['words'],original['items'][0]['words'])
        self.assertEqual(item['bindings'][0]['choices'][0]['definition'],candidate['definition']);self.assertEqual(original,before)

    def test_multipart_choice_keeps_coverage_validation_and_one_step_undo(self):
        self.api('morpheme-save',dict(form='we-…-la',body=dict(entry_type='affix',affix_position='circumfix',gloss='PST',form_parts=['we-','-la'])))
        sources=[self.source(kind,[('we-amos-la','PST-go-PST')]) for kind in ('corpus','independent')]
        p=self.plan();page=self.page(p);keys=[]
        self.assertEqual(page['total'],2)
        for item in page['items']:
            binding=next(b for b in item['bindings'] if any(c.get('multipart_group') for c in b['choices']))
            self.assertEqual(binding['word'],0);keys.append(binding['choices'][0]['key'])
        self.assertEqual(self.apply(p,selected=keys)['count'],2)
        for src in sources:self.assertTrue(self.detail(src)['body']['words'][0]['morph_groups'])
        self.undo()
        for src in sources:self.assertFalse(self.detail(src)['body']['words'][0].get('morph_groups'))

    def test_morpheme_candidates_do_not_depend_on_declared_morphological_type(self):
        target=self.api('morpheme-save',dict(form='-n',body=dict(gloss='CASE')))
        found=self.lookup('-n')['items'];self.assertEqual(found[0]['id'],target['id']);self.assertEqual(found[0]['target_kind'],'morpheme')
        self.assertEqual(found[0]['link_match']['kind'],'exact')

    def test_empty_marker_options_remain_exact_when_reading_sentence_pages(self):
        self.entry('b','B');self.entry('b-','B');self.source('corpus',[('b','B')]);p=self.plan(ignore_symbols='')
        self.assertEqual(p['ignore_symbols'],'');binding=self.page(p)['items'][0]['bindings'][0]
        self.assertEqual(binding['category'],'matches');self.assertEqual(len(binding['choices']),1)
        self.assertEqual(self.apply(p,all_unique=True)['count'],1)


if __name__=='__main__':unittest.main()
