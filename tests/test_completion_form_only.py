"""Form-driven completion preserves old labels, identity and atomic undo."""
import copy
import unittest
from unittest.mock import patch

from corporium import sentence_dictionary
import test_sentence_dictionary as base


class FormCompletionTests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','args','entry','undo'):
        locals()[name]=getattr(base.SentenceDictionaryTests,name)

    def preview(self,src):return self.api('sentence-gloss-preview',self.args(src))

    def apply(self,src,plan,keys,retained=()):
        choices=[dict(word=r['word'],key=r['key'],candidate_id=r['candidates'][0]['id'])
                 for r in plan['rows'] if r['key'] in keys]
        return self.api('sentence-gloss-apply',dict(**self.args(src),token=plan['token'],choices=choices,retained=list(retained)))

    def test_collapsed_middle_slot_matches_forms_and_retains_both_old_labels(self):
        for f,g in [('a','A'),('b','B'),('c','C')]:self.entry(f,g)
        for kind in ('corpus','independent'):
            src=self.source(kind,[('a-b-c','A-C')]);before=self.detail(src);history=self.api('undo-state')
            plan=self.preview(src)
            self.assertEqual({k:plan['words'][0][k] for k in ('word','form','gloss')},dict(word=0,form='a-b-c',gloss='A-C'))
            self.assertEqual([r['form'] for r in plan['rows']],['a','b','c'])
            self.assertTrue(all(len(r['candidates'])==1 and not r['automatic'] for r in plan['rows']))
            self.assertEqual(self.detail(src),before);self.assertEqual(self.api('undo-state'),history)
            self.apply(src,plan,{'1:host'},[dict(word=0,part=0,key='0:host'),dict(word=0,part=1,key='2:host')]);after=self.detail(src)
            self.assertEqual(after['body']['words'][0]['gloss'],'A-B-C')
            self.assertEqual(after['words'][0]['id'],before['words'][0]['id'])
            self.undo();self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'A-C')
            self.undo(True);self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'A-B-C')

    def test_unknown_existing_label_is_kept_in_the_only_unselected_position(self):
        self.entry('a','A');self.entry('b','B')
        for kind in ('corpus','independent'):
            for form,gloss,key,expected in [('a-b','manual','1:host','manual-B'),
                    ('a=b','manual','0:host','A=manual'),('a+b','manual','1:host','manual+B')]:
                src=self.source(kind,[(form,gloss)]);plan=self.preview(src)
                old_key='0:host' if key=='1:host' else '1:host'
                self.apply(src,plan,{key},[dict(word=0,part=0,key=old_key)])
                self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],expected)

    def test_reviewed_position_keeps_a_label_when_multiple_empty_slots_disappeared(self):
        for f,g in [('a','A'),('b','B'),('c','C')]:self.entry(f,g)
        for kind in ('corpus','independent'):
            src=self.source(kind,[('a-b-c','C')]);plan=self.preview(src)
            self.apply(src,plan,{'1:host'},[dict(word=0,part=0,key='2:host')])
            self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'-B-C')

    def test_unknown_label_with_multiple_possible_positions_aborts_every_selected_word(self):
        for f,g in [('a','A'),('b','B'),('c','C')]:self.entry(f,g)
        for kind in ('corpus','independent'):
            src=self.source(kind,[('a',''),('a-b-c','manual')]);plan=self.preview(src)
            before=self.detail(src);history=self.api('undo-state')
            choices=[dict(word=r['word'],key=r['key'],candidate_id=r['candidates'][0]['id'])
                     for r in plan['rows'] if (r['word'],r['key']) in {(0,'@word'),(1,'1:host')}]
            status,error=self.call('/api/sentence-gloss-apply',dict(**self.args(src),token=plan['token'],choices=choices))
            self.assertEqual(status,400,error);self.assertIn('原标注',error['error'])
            self.assertEqual(self.detail(src),before);self.assertEqual(self.api('undo-state'),history)
            self.apply(src,plan,{r['key'] for r in plan['rows']})
            self.assertEqual([w['gloss'] for w in self.detail(src)['body']['words']],['A','A-B-C'])

    def test_existing_aligned_label_is_not_preselected_but_can_be_explicitly_replaced(self):
        self.entry('a','A');self.entry('b','B')
        for kind in ('corpus','independent'):
            src=self.source(kind,[('a-b','manual-B')]);plan=self.preview(src)
            self.assertFalse(plan['rows'][0]['automatic'])
            self.assertEqual(plan['rows'][0]['existing_gloss'],'manual')
            self.assertFalse(plan['rows'][1]['automatic'])
            self.apply(src,plan,{'0:host'})
            self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'A-B')

    def test_empty_infix_uses_form_units_and_requires_a_valid_host_and_infix_pair(self):
        self.entry('ab','ROOT');self.entry('x','INF')
        for kind in ('corpus','independent'):
            src=self.source(kind,[('a<x>b','')]);plan=self.preview(src)
            self.assertEqual([r['form'] for r in plan['rows']],['a…b','x'])
            self.apply(src,plan,{'0:host','0:infix:0'})
            self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'ROOT<INF>')

    def test_infix_partial_failure_and_dictionary_revision_remain_atomic(self):
        x=self.entry('ab','ROOT');self.entry('x','INF')
        for kind in ('corpus','independent'):
            src=self.source(kind,[('a<x>b','')]);plan=self.preview(src);before=self.detail(src)
            r=plan['rows'][0];choice=dict(word=0,key=r['key'],candidate_id=r['candidates'][0]['id'])
            status,_=self.call('/api/sentence-gloss-apply',dict(**self.args(src),token=plan['token'],choices=[choice]))
            self.assertEqual(status,400);self.assertEqual(self.detail(src),before)
            x=self.api('lexeme?id='+x['id']);x['body']['notes']=kind;self.api('lexeme-save',x)
            status,_=self.call('/api/sentence-gloss-apply',dict(**self.args(src),token=plan['token'],choices=[choice]))
            self.assertEqual(status,400);self.assertEqual(self.detail(src),before)

    def test_one_ambiguous_meaning_is_never_selected_for_the_user(self):
        self.entry('a','A');x=self.entry('b','B')
        x['body']['usages'][0]['senses'].append(dict(short_gloss='OTHER'))
        self.api('lexeme-save',x)
        for kind in ('corpus','independent'):
            src=self.source(kind,[('a-b','')]);plan=self.preview(src)
            self.assertEqual(len(plan['rows'][1]['candidates']),2)
            self.assertFalse(plan['rows'][1]['automatic'])

    def test_reduplication_separator_and_rich_original_labels_are_preserved(self):
        self.entry('a','A');self.entry('b','B')
        for kind in ('corpus','independent'):
            src=self.source(kind,[('a~b','')]);plan=self.preview(src)
            self.assertTrue(all(r['automatic'] for r in plan['rows']))
            self.apply(src,plan,{'r:0:host','r:1:host'})
            self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'A~B')
            src=self.source(kind,[('a-b','manual#sub[1]')]);plan=self.preview(src)
            self.apply(src,plan,{'1:host'},[dict(word=0,part=0,key='0:host')])
            self.assertEqual(self.detail(src)['body']['words'][0]['gloss'],'manual#sub[1]-B')

    def test_invalid_retention_positions_are_rejected_without_changing_source(self):
        for f,g in [('a','A'),('b','B'),('c','C')]:self.entry(f,g)
        for kind in ('corpus','independent'):
            src=self.source(kind,[('a-b-c','A-C')]);plan=self.preview(src);before=self.detail(src)
            row=plan['rows'][1];choice=dict(word=0,key=row['key'],candidate_id=row['candidates'][0]['id'])
            for retained in ([dict(word=0,part=99,key='0:host')],
                    [dict(word=0,part=0,key='0:host'),dict(word=0,part=1,key='0:host')],
                    [dict(word=0,part=0,key='missing')],
                    [dict(word=True,part=0,key='0:host')]):
                status,_=self.call('/api/sentence-gloss-apply',dict(**self.args(src),token=plan['token'],choices=[choice],retained=retained))
                self.assertEqual(status,400);self.assertEqual(self.detail(src),before)


if __name__=='__main__':unittest.main()
