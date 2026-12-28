"""Editing tests always run on a fresh temporary project."""
import unittest
from corporium import corpus, sentence_dictionary, server
import test_inline_slots


class EditableBoundaries(unittest.TestCase):
    for name in ('setUp','tearDown','call','entries','seed','layer','annotate','undo','draft'):
        locals()[name]=getattr(test_inline_slots.SlotTests,name)

    def api(self,path,payload=None):
        code,data=self.call('/api/'+path,payload)
        self.assertEqual(code,200,data)
        return data

    def example(self,kind):
        if kind=='corpus':
            return self.seed('#pass([abcd], (([a-b-c-d],[A-B-C-D]),), [QA])')
        return self.api('example-save',dict(body=dict(ipa='abcd',translation='QA',
            words=[dict(form='a-b-c-d',gloss='A-B-C-D')],targets=[])))

    def test_sparse_roundtrip_and_completion(self):
        for mark in '-=＝+~':
            for gloss in ('A--C','--C','A--','--'):
                form='a-b-c'.replace('-',mark)
                value=gloss.replace('-',mark)
                self.assertEqual(corpus.normalize_edited_pair(form,value),(form,value))
                word=dict(form=form,gloss=value)
                body=corpus.analyze(dict(ipa='',translation='',words=[word]))
                self.assertFalse(body['warnings'])
                self.assertEqual([m['gloss'] for m in word['morphemes']],gloss.split('-'))
                key=word['morphemes'][1]['key']
                completed=sentence_dictionary.complete_word(word,{key:('','B')},{})
                self.assertEqual(completed['gloss'],mark.join([gloss.split('-')[0],'B',gloss.split('-')[2]]))
                self.assertEqual(word['gloss'],value)
        for pair in [('a-','A'),('a-b','-B'),('a--b','A-ZERO-B'),('a-b','A=B'),('-',''),('a=b','A＝B')]:
            self.assertEqual(corpus.normalize_edited_pair(*pair),pair)

    def test_inline_both_kinds_positions_layers_and_history(self):
        layer=self.layer()
        for kind in ('independent','corpus'):
            record=self.example(kind)
            self.annotate(kind,record,layer)
            d=self.draft(kind,record)
            d['body']['words'][0].update(gloss='A--C-')
            self.api('inline-save',d)
            saved=self.draft(kind,record)
            self.assertEqual(saved['cells'],d['cells'])
            self.assertEqual(saved['slot_ids'],d['slot_ids'])
            self.assertEqual(saved['body']['words'][0]['gloss'],'A--C-')
            self.assertEqual([u['gloss'] for u in saved['body']['words'][0]['morphemes']],['A','','C',''])
            self.assertEqual(self.call('/api/inline-save',d)[0],400)
            self.undo()
            self.assertEqual(self.draft(kind,record)['body']['words'][0]['gloss'],'A-B-C-D')
            self.undo('redo')
            self.assertEqual(self.draft(kind,record)['body']['words'][0]['gloss'],'A--C-')

    def test_resegment_moves_survivors_and_requires_review_before_losing_link(self):
        for kind in ('corpus','independent'):
            e=self.example(kind)
            for j in (1,3):
                m=self.api('morpheme-save',dict(form='abcd'[j],body=dict(gloss='ABCD'[j])))
                d=self.draft(kind,e)
                self.api('segmentation-link',dict(kind=kind,id=e['id'],revision=d['revision'],
                    word=0,key=f'{j}:host',lexeme_id=m['id'],lexeme_revision=m['revision']))
            def links():
                if kind=='independent':
                    return sorted((r['segmentation_ref']['key'],r['segmentation_ref']['unit_form'])
                                  for r in self.draft(kind,e)['body']['targets'])
                with server.connect(audit=False) as db:
                    return [(str(i)+':host',form) for i,form in db.execute(
                        'SELECT u.position,u.form FROM corpus_units u JOIN lexical_links l ON u.id=l.unit_id WHERE u.entry_id=? AND u.active=1 ORDER BY u.position',(e['id'],))]
            original=[('1:host','b'),('3:host','d')]
            self.assertEqual(links(),original)
            d=self.draft(kind,e)
            d['body']['words'][0].update(form='a-bc-d',gloss='A-BC-D')
            code,result=self.call('/api/inline-save',d)
            self.assertEqual(code,409,result)
            self.assertEqual([item[-1] for item in result['boundary_review']],['b'])
            self.assertEqual(links(),original)
            self.assertEqual(self.draft(kind,e)['revision'],d['revision'])
            self.api('inline-save',{**d,'boundary_review':result['boundary_review']})
            self.assertEqual(links(),[('2:host','d')])
            self.undo()
            self.assertEqual(links(),original)
            self.undo('redo')
            self.assertEqual(links(),[('2:host','d')])


    def test_missing_gloss_is_pending_not_a_mismatch_in_cold_and_warm_audit(self):
        self.seed('#pass([abc], (([a-b-c],[A--C]),([d=e],[]),([x-y],[X=Y]),([p＝q],[P=Q])), [QA])')
        for _ in range(2):
            result=self.api('grammar-audit?language=ordos')
            issues=[(i['word'],i['issue'],i['message']) for i in result['items'] if i['issue'] in ('boundary','pending')]
            self.assertEqual(issues,[(1,'pending','尚有语素未填写标注'),(2,'pending','尚有语素未填写标注'),(3,'boundary','语素数量或连接符不一致')])
