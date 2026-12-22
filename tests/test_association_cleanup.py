import copy
import unittest
import uuid
from corporium import server
import test_reduplication


class AssociationCleanupTests(unittest.TestCase):
    setUp=test_reduplication.ReduplicationTests.setUp
    tearDown=test_reduplication.ReduplicationTests.tearDown
    call=test_reduplication.ReduplicationTests.call
    seed=test_reduplication.ReduplicationTests.seed
    entries=test_reduplication.ReduplicationTests.entries
    get=test_reduplication.ReduplicationTests.get
    undo=test_reduplication.ReduplicationTests.undo
    draft=test_reduplication.ReduplicationTests.draft
    example=test_reduplication.ReduplicationTests.example
    save=test_reduplication.ReduplicationTests.save

    def ok(self,path,body=None):
        code,result=self.call('/api/'+path,body)
        self.assertEqual(code,200,result)
        return result

    def link(self,e,kind,key='@word',word=0):
        d=self.get(e,kind)
        x=self.ok('lexeme-save',dict(headword='test-'+uuid.uuid4().hex,body={}))
        self.ok('segmentation-link',dict(kind=kind,id=e['id'],revision=d['revision'],word=word,key=key,
                                       lexeme_id=x['id'],lexeme_revision=x['revision']))
        return x

    def count(self,e,kind,x):
        with server.connect(audit=False) as db:
            if kind=='corpus':
                return db.execute('SELECT count(*) FROM lexical_links l JOIN corpus_units u ON u.id=l.unit_id WHERE u.entry_id=? AND l.lexeme_id=?',(e['id'],x['id'])).fetchone()[0]
            return db.execute('SELECT count(*) FROM independent_links WHERE example_id=? AND lexeme_id=?',(e['id'],x['id'])).fetchone()[0]

    def full(self,e,kind,words):
        d=self.get(e,kind)
        body={**d['body'],'words':words,'notes':d['body'].get('notes','')}
        if kind=='corpus':return self.ok('save',{**body,'id':e['id'],'revision':d['revision']})
        return self.ok('example-save',dict(id=e['id'],revision=d['revision'],body=body))

    def test_delete_slot_unlinks_word_morpheme_redup_and_undo_redo(self):
        for kind in ('corpus','independent'):
            e=self.example(kind);self.save(e,kind)
            word=self.link(e,kind);part=self.link(e,kind,'r:0:host');other=self.link(e,kind,word=1)
            before=self.get(e,kind)['body']['reduplications']
            d=self.draft(kind,e);d['slot_ids'].pop(0);d['body']['words'].pop(0);d['delete_confirmed']=True
            self.ok('inline-save',d)
            self.assertFalse(self.get(e,kind)['body'].get('reduplications'))
            self.assertEqual([self.count(e,kind,x) for x in (word,part,other)],[0,0,1])
            self.assertEqual(self.undo()[0],200)
            self.assertEqual(self.get(e,kind)['body']['reduplications'],before)
            self.assertEqual([self.count(e,kind,x) for x in (word,part,other)],[1,1,1])
            self.assertEqual(self.undo('redo')[0],200)
            self.assertEqual([self.count(e,kind,x) for x in (word,part,other)],[0,0,1])

    def test_batch_delete_nonadjacent_slots_layers_and_links_is_one_undo(self):
        for kind in ('corpus','independent'):
            e=self.example(kind)
            d=self.draft(kind,e)
            d['slot_ids'].append('new:tail')
            d['body']['words'].append(dict(form='tail',gloss='last'))
            self.ok('inline-save',d)
            self.save(e,kind)
            removed=self.link(e,kind)
            part=self.link(e,kind,'r:0:host')
            kept=self.link(e,kind,word=1)
            tail=self.link(e,kind,word=2)
            layer=self.ok('layer-save',dict(name='Batch deletion '+kind,anchor='word'))
            d=self.draft(kind,e)
            d['cells']=[dict(unit_id=unit,layer_id=layer['id'],value='note '+str(i))
                        for i,unit in enumerate(d['slot_ids'])]
            self.ok('inline-save',d)
            before=self.draft(kind,e)
            relations=copy.deepcopy(self.get(e,kind)['body']['reduplications'])
            d=copy.deepcopy(before)
            d['slot_ids']=[before['slot_ids'][1]]
            d['body']['words']=[before['body']['words'][1]]
            d['cells']=[c for c in d['cells'] if c['unit_id']==d['slot_ids'][0]]
            d['delete_confirmed']=True
            self.ok('inline-save',d)
            after=self.draft(kind,e)
            self.assertEqual(after['slot_ids'],[before['slot_ids'][1]])
            self.assertEqual([c['value'] for c in after['cells'] if c['unit_id'] in after['slot_ids']],['note 1'])
            # Removed word-layer cells retain their existing orphan/review path.
            self.assertEqual(len(self.ok('annotations?kind='+kind+'&id='+e['id'])['orphaned']),2)
            self.assertFalse(self.get(e,kind)['body'].get('reduplications'))
            self.assertEqual([self.count(e,kind,x) for x in (removed,part,kept,tail)],[0,0,1,0])
            self.assertEqual(self.undo()[0],200)
            restored=self.draft(kind,e)
            self.assertEqual(restored['slot_ids'],before['slot_ids'])
            self.assertEqual({c['unit_id']:c['value'] for c in restored['cells']},
                             {c['unit_id']:c['value'] for c in before['cells']})
            self.assertEqual(self.get(e,kind)['body']['reduplications'],relations)
            self.assertEqual([self.count(e,kind,x) for x in (removed,part,kept,tail)],[1,1,1,1])
            self.assertEqual(self.undo('redo')[0],200)
            self.assertEqual(self.draft(kind,e)['slot_ids'],[before['slot_ids'][1]])
            self.assertEqual([self.count(e,kind,x) for x in (removed,part,kept,tail)],[0,0,1,0])

    def test_full_delete_reorders_surviving_references_without_retargeting(self):
        for kind in ('corpus','independent'):
            e=self.example(kind);self.save(e,kind)
            removed=self.link(e,kind);kept=self.link(e,kind,word=1)
            words=self.get(e,kind)['body']['words'][1:]
            self.full(e,kind,words)
            self.assertFalse(self.get(e,kind)['body'].get('reduplications'))
            self.assertEqual([self.count(e,kind,x) for x in (removed,kept)],[0,1])
            if kind=='independent':
                refs=self.get(e,kind)['body']['targets']
                self.assertEqual(refs[0]['segmentation_ref']['word'],0)
                self.assertFalse(refs[0]['segmentation_review'])

    def test_changed_component_unlinks_without_replacing_manual_reduplication(self):
        examples=[(kind,self.example(kind)) for kind in ('corpus','independent')]
        self.ok('grammar-save',dict(symbol='RED',aliases=[]))
        for kind,e in examples:
            self.save(e,kind)
            part=self.link(e,kind,'r:0:host')
            d=self.draft(kind,e);d['body']['words'][0]['form']='jo~jepasu'
            self.ok('inline-save',d)
            self.assertFalse(self.get(e,kind)['body'].get('reduplications'))
            self.assertEqual(self.count(e,kind,part),0)
            self.assertEqual(self.undo()[0],200)
            self.assertEqual(self.count(e,kind,part),1)
            self.assertFalse(self.get(e,kind)['body']['reduplication_info']['relations'][0]['review'])

    def test_complex_links_survive_projected_gloss_full_and_inline_note_saves(self):
        import test_segmentation
        helper=test_segmentation.SegmentationTests();helper.call=self.call
        for form,gloss,component_key in [('we-amos-la','pst-go-pst',None),('so<l>ma','home<nom.pl>','0:infix:0')]:
            x=helper.word(form)
            for kind in ('corpus','independent'):
                with self.subTest(kind=kind,form=form):
                    if kind=='corpus':
                        tid=self.ok('import',dict(title='Complex association',content='#pass([ipa], ((['+form+'],['+gloss+']),), [translation])'))['id']
                        e=self.ok('entries?text='+tid)['items'][0]
                    else:e=self.example(kind,form=form,gloss=gloss)
                    d=helper.group(e,kind) if component_key is None else self.get(e,kind)
                    key=component_key or d['body']['words'][0]['morphemes'][0]['key']
                    helper.link(d,x,key,kind)
                    self.full(e,kind,self.get(e,kind)['body']['words'])
                    self.assertEqual(self.count(e,kind,x),1)
                    draft=self.draft(kind,e);draft['body']['notes']='Only the notes changed'
                    self.ok('inline-save',draft)
                    for action in (None,'undo','redo'):
                        if action:self.assertEqual(self.undo(action)[0],200)
                        self.assertEqual(self.count(e,kind,x),1)
                        d=self.get(e,kind)
                        self.assertTrue(any(m['key']==key for m in d['body']['words'][0]['morphemes']))
                        if kind=='corpus':
                            evidence=self.ok('lexeme-examples?id='+x['id'])['items']
                            self.assertEqual(len(evidence),1);self.assertFalse(evidence[0]['needs_review'])

    def test_reorder_gloss_and_translation_preserve_locatable_manual_relations(self):
        for kind in ('corpus','independent'):
            e=self.example(kind);self.save(e,kind)
            part=self.link(e,kind,'r:0:host');before=self.get(e,kind)['body']['reduplications']
            d=self.draft(kind,e);d['slot_ids'].reverse();d['body']['words'].reverse()
            d['body']['words'][1]['gloss']='ITER~go';d['body']['translation']='changed'
            self.ok('inline-save',d)
            b=self.get(e,kind)['body']
            self.assertEqual(b['reduplications'],before)
            self.assertEqual(b['reduplication_info']['relations'][0]['source_word'],1)
            self.assertEqual(self.count(e,kind,part),1)

    def test_whole_sentence_target_survives_deleting_all_words(self):
        x=self.ok('lexeme-save',dict(headword='topic',body={}))
        e=self.ok('example-save',dict(body=dict(ipa='ipa',words=[dict(form='x',gloss='X')],targets=[dict(lexeme_id=x['id'])])))
        word=self.link(e,'independent')
        d=self.draft('independent',e);d.update(slot_ids=[],delete_confirmed=True);d['body']['words']=[]
        self.ok('inline-save',d)
        self.assertEqual(self.count(e,'independent',x),1)
        self.assertEqual(self.count(e,'independent',word),0)

    def test_removing_group_unlinks_relations_to_that_component(self):
        for kind in ('corpus','independent'):
            e=self.example(kind,'a-b~c','A-B~C');d=self.get(e,kind)
            self.ok('segmentation-save',dict(kind=kind,id=e['id'],revision=d['revision'],word=0,
                action='save',members=['r:0:host','r:1:host'],type='stem',gloss='AB'))
            group=self.get(e,kind)['body']['words'][0]['morph_groups'][0]['id'];key='group:'+group
            self.save(e,kind,source=dict(word=0,key='r:2:host'),base=dict(word=0,key=key))
            x=self.link(e,kind,key);d=self.get(e,kind)
            self.ok('segmentation-save',dict(kind=kind,id=e['id'],revision=d['revision'],word=0,action='delete',group_id=group))
            self.assertFalse(self.get(e,kind)['body'].get('reduplications'))
            self.assertEqual(self.count(e,kind,x),0)
            self.assertEqual(self.undo()[0],200)
            self.assertEqual(self.count(e,kind,x),1)
            self.assertFalse(self.get(e,kind)['body']['reduplication_info']['relations'][0]['review'])

    def test_batch_form_replacement_also_unlinks_missing_parts(self):
        for kind in ('corpus','independent'):
            e=self.example(kind);self.save(e,kind);x=self.link(e,kind,'r:0:host')
            args=dict(owner_kind=kind,field='form',find='je~',replacement='')
            plan=self.ok('text-replace-preview',args)
            saved=self.ok('text-replace-apply',dict(**args,token=plan['token'],keys=[c['key'] for c in plan['changes']],confirm_conflicts=True))
            self.assertTrue(saved.get('ok'),saved)
            self.assertFalse(self.get(e,kind)['body'].get('reduplications'))
            self.assertEqual(self.count(e,kind,x),0)
            self.assertEqual(self.undo()[0],200)
            self.assertEqual(self.count(e,kind,x),1)

    def test_invalid_save_rolls_back_links_and_cleanup_children_restore_with_undo(self):
        e=self.example();self.save(e);x=self.link(e,'corpus','r:0:host')
        with server.connect(audit=False) as db:
            linkid=db.execute('SELECT id FROM lexical_links WHERE lexeme_id=?',(x['id'],)).fetchone()[0]
            db.execute('INSERT INTO lexical_reviews VALUES(?,?)',(linkid,'saved review'))
        d=self.draft('corpus',e);d['body']['words'][0]['form']='['
        self.assertEqual(self.call('/api/inline-save',d)[0],400)
        self.assertEqual(self.count(e,'corpus',x),1)
        d=self.draft('corpus',e);d.update(slot_ids=[],delete_confirmed=True);d['body']['words']=[]
        self.ok('inline-save',d)
        with server.connect(audit=False) as db:
            for table in ('lexical_links','lexical_reviews','morphology_analyses','component_links'):
                self.assertEqual(db.execute('SELECT count(*) FROM '+table+' WHERE id=?',(linkid,)).fetchone()[0],0)
        self.assertEqual(self.undo()[0],200)
        with server.connect(audit=False) as db:
            self.assertEqual(db.execute('SELECT reason FROM lexical_reviews WHERE id=?',(linkid,)).fetchone()[0],'saved review')
