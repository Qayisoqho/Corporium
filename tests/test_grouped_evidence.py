import json
import unittest
from urllib.parse import urlencode
from corporium import server
import test_lexicon
from unittest.mock import patch
from corporium import lexicon


class GroupedEvidenceTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','seed','entries','word','link','undo'):
        locals()[name]=getattr(test_lexicon.LexiconTests,name)

    def api(self,path,body=None):
        code,result=self.call('/api/'+path,body)
        self.assertEqual(code,200,result)
        return result

    def page(self,x,**filters):
        return self.api('lexeme-examples?'+urlencode(dict(id=x['id'],sentences='1',**filters)))

    def repeated(self):
        e=self.seed('#pass([home home], (([home],[家]),([home],[家])), [repeated])')
        x=self.word()
        for w in e['words']:self.link(w['unit_id'],x)
        return e,x

    def assert_restored(self,before,after):
        self.assertEqual((after['total'],after['occurrences']),(before['total'],before['occurrences']))
        for old,new in zip(before['items'],after['items']):
            fields=('id','unit_id','entry_id','kind','word_position','usage_id','sense_id','notes','needs_review')
            self.assertEqual([{k:l[k] for k in fields} for l in old['links']],
                             [{k:l[k] for k in fields} for l in new['links']])
            self.assertEqual([(w['form'],w['gloss']) for w in old['entry']['words']],
                             [(w['form'],w['gloss']) for w in new['entry']['words']])

    def test_one_sentence_retains_all_links_counts_and_filtered_positions(self):
        e,x=self.repeated();self.link(e['words'][0]['morphemes'][0]['unit_id'],x)
        result=self.page(x)
        self.assertEqual((result['total'],result['occurrences'],result['reference_total']),(1,2,3))
        group=result['items'][0]
        self.assertEqual(group['entry_id'],e['id'])
        self.assertEqual(len(group['links']),3)
        self.assertEqual({l['word_position'] for l in group['links']},{0,1})
        self.assertTrue(all(l['notes']=='evidence' and not l['needs_review'] for l in group['links']))
        self.assertTrue(all('entry' not in l for l in group['links']))
        self.assertEqual(len(self.page(x,kind='word')['items'][0]['links']),2)
        self.assertEqual(len(self.page(x,kind='morpheme')['items'][0]['links']),1)
        # Legacy occurrence clients keep their existing API contract.
        self.assertEqual(self.api('lexeme-examples?id='+x['id'])['total'],3)

    def test_sentence_paging_never_splits_repetitions_and_cache_keeps_order(self):
        e,x=self.repeated()
        content='\n'.join('#pass([], (([home],[家]),([home],[家])), [])' for _ in range(20))
        self.api('import',dict(title='More',content=content))
        with server.connect() as db:
            words=db.execute("SELECT id FROM corpus_units WHERE kind='word' AND entry_id!=? AND active=1",(e['id'],)).fetchall()
            db.executemany('INSERT INTO lexical_links(id,unit_id,lexeme_id,language_id,revision) VALUES(?,?,?,?,1)',
                           [('page-'+w['id'],w['id'],x['id'],'ordos') for w in words])
        one,two=self.page(x),self.page(x,page=2)
        self.assertEqual((one['total'],one['pages'],len(one['items']),len(two['items'])),(21,2,20,1))
        self.assertTrue(all(len(item['links'])==2 for item in one['items']+two['items']))
        self.assertEqual(len({item['entry_id'] for item in one['items']+two['items']}),21)
        self.assertEqual(one,self.page(x))
        with patch.object(lexicon.CORPUS_EVIDENCE,'get',return_value=(None,21,42,42)):
            self.assertEqual(two,self.page(x,page=2))
        links=[l for item in one['items']+two['items'] for l in item['links']]
        code,_=self.call('/api/lexeme-unlink',dict(items=[dict(id=l['id'],revision=l['revision']) for l in links],sentences=True,lexeme_id=x['id']))
        self.assertEqual(code,400)
        self.assertEqual(one,self.page(x))

    def test_saved_group_refresh_respects_form_and_revision(self):
        e,x=self.repeated()
        links=self.page(x)['items'][0]['links'];form=x['body']['variants'][0]['id']
        with server.connect() as db:
            db.execute('UPDATE morphology_analyses SET form_id=? WHERE id=?',(form,links[0]['id']))
        for selected,count in [('all',2),(form,1),('unassigned',1)]:
            page=self.page(x,form_id=selected)
            query=dict(id=x['id'],sentences='1',form_id=selected,language='ordos',
                       view_revision=self.api('undo-state')['workspace_revision'],
                       corpus=json.dumps([page['items'][0]['id']]),independent='[]')
            fresh=self.api('lexeme-evidence-rows?'+urlencode(query))
            self.assertEqual(fresh['corpus'],page['items'])
            self.assertEqual(len(fresh['corpus'][0]['links']),count)
        self.undo()
        self.assertEqual(self.api('lexeme-evidence-rows?'+urlencode(query)),{'stale':True})

    def test_unlink_one_occurrence_preserves_other_and_undo_restores_group(self):
        e,x=self.repeated();before=self.page(x)
        link=before['items'][0]['links'][1]
        self.api('lexeme-unlink',dict(items=[dict(id=link['id'],revision=link['revision'])],sentences=True,lexeme_id=x['id']))
        self.assertEqual(len(self.page(x)['items'][0]['links']),1)
        self.assertEqual(self.undo()[0],200)
        self.assert_restored(before,self.page(x))
        self.assertEqual(self.undo('redo')[0],200)
        self.assertEqual(len(self.page(x)['items'][0]['links']),1)

    def test_one_page_can_unlink_over_100_occurrences_in_one_undo(self):
        e=self.seed('#pass([], ('+','.join('([home],[家])' for _ in range(105))+'), [])');x=self.word()
        with server.connect() as db:
            db.executemany('INSERT INTO lexical_links(id,unit_id,lexeme_id,language_id,revision) VALUES(?,?,?,?,1)',
                           [('many-'+w['unit_id'],w['unit_id'],x['id'],'ordos') for w in e['words']])
        before=self.page(x);links=before['items'][0]['links']
        self.assertEqual(len(links),105)
        self.api('lexeme-unlink',dict(items=[dict(id=l['id'],revision=l['revision']) for l in links],sentences=True,lexeme_id=x['id']))
        self.assertEqual(self.page(x)['total'],0)
        self.assertEqual(self.undo()[0],200)
        self.assert_restored(before,self.page(x))

    def test_deleted_sentence_unlinks_all_occurrences_and_undo_restores_one_card(self):
        e,x=self.repeated();before=self.page(x)
        self.api('delete-entry',dict(id=e['id'],text_id=e['text_id'],revision=e['revision'],confirmed=True))
        result=self.page(x)
        self.assertEqual((result['total'],result['occurrences'],result['items']),(0,0,[]))
        self.assertEqual(self.undo()[0],200)
        self.assert_restored(before,self.page(x))
        self.assertEqual(self.undo('redo')[0],200)
        self.assertEqual(self.page(x)['items'],[])
