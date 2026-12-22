import copy
import json
import unittest
from contextlib import closing
from unittest import mock
from urllib.parse import urlencode
import test_word_structure
from corporium import server
from corporium import dictionary_expressions as expressions


class ExpressionsTests(unittest.TestCase):
    setUp=test_word_structure.WordStructureTests.setUp
    tearDown=test_word_structure.WordStructureTests.tearDown
    call=test_word_structure.WordStructureTests.call
    undo=test_word_structure.WordStructureTests.undo
    def save(self,form,body=None,old=None):
        if body is None and old is None:body=dict(usages=[dict(senses=[dict(short_gloss=form)])])
        return test_word_structure.WordStructureTests.save(self,form,body,old)

    def owner(self,x,index=0):
        record=self.get(x);u=record['body']['usages'][0]
        return dict(target_id=x['id'],usage_id=u['id'],sense_id=u['senses'][index]['id'])
    get=test_word_structure.WordStructureTests.get

    def expression(self,owner,**kw):
        code,value=self.call('/api/expression-save',dict(form='eat bullets',meaning='be shot',owners=[self.owner(owner)],**kw))
        self.assertEqual(code,200,value);return value

    def read(self,e):return self.call('/api/dictionary-expression?id='+e['id'])[1]

    def test_crud_sharing_revision_and_history(self):
        x=self.save('eat');y=self.save('bullets');e=self.expression(x)
        before=self.call('/api/undo-state')[1]['generation']
        self.assertEqual(self.call('/api/expression-save',e)[0],200)
        self.assertEqual(self.call('/api/undo-state')[1]['generation'],before)
        e['owners'].append(self.owner(y))
        code,new=self.call('/api/expression-save',e);self.assertEqual(code,200,new)
        self.assertEqual(self.call('/api/expression-save',e)[0],400)
        self.assertEqual(self.call('/api/expression-statistics')[1]['total'],1)
        self.assertEqual(self.call('/api/expression-statistics')[1]['entries'],2)
        self.assertEqual(self.undo()[0],200)
        self.assertEqual(len(self.read(e)['owners']),1)
        self.assertEqual(self.undo('redo')[0],200)
        self.assertEqual(len(self.read(e)['owners']),2)
        new=self.read(e)
        self.assertEqual(self.call('/api/expression-delete',dict(id=e['id'],revision=new['revision'],confirmed=True))[0],200)
        self.assertEqual(self.undo()[0],200);self.assertEqual(self.read(e)['form'],'eat bullets')

    def test_search_same_expression_and_exact_headword(self):
        x=self.save('eat');e=self.expression(x,category='idiom')
        self.expression(x,category='collocation')
        def search(q='',**spec):
            code,result=self.call('/api/lexemes?'+urlencode(dict(q=q,search=json.dumps(spec))))
            self.assertEqual(code,200,result);return result
        self.assertEqual(search('bullets')['total'],1)
        self.assertEqual(search('bullets',field='headword')['total'],0)
        spec=dict(conditions=[dict(field='expressions.category',value='idiom'),dict(field='expressions.meaning',value='be shot')])
        self.assertEqual(search(**spec)['total'],1)
        e['meaning']='different';self.assertEqual(self.call('/api/expression-save',e)[0],200)
        self.assertEqual(search(**spec)['total'],0)
        self.assertEqual(search(**{**spec,'combine':'any'})['total'],1)

    def test_reference_inherits_current_meaning_and_guards_deletion(self):
        x=self.save('eat');full=self.save('eat bullets',dict(entry_type='expression',usages=[dict(pos='verb',senses=[dict(short_gloss='shot')])]))
        e=self.expression(x,reference_id=full['id'])
        self.assertEqual(e['form'],'');self.assertEqual(e['display_meaning'],'shot')
        full['body']['usages'][0]['senses'][0]['short_gloss']='executed';full=self.save(full['headword'],full['body'],full)
        self.assertEqual(self.read(e)['display_meaning'],'executed')
        self.assertEqual(self.call('/api/lexeme-delete',{**full,'confirmed':True})[0],400)
        self.assertEqual(self.call('/api/lexeme-delete',{**x,'confirmed':True})[0],400)
        from corporium import dictionary_targets
        with server.connect(audit=False) as db:
            state=dictionary_targets.reference_state(db,x['id'])
            self.assertFalse(state['can_delete']);self.assertEqual(state['expressions'],1)

    def test_mixed_search_correlates_query_and_conditions(self):
        x=self.save('eat');e=self.expression(x,category='idiom')
        self.call('/api/expression-save',dict(form='eat rice',meaning='meal',category='collocation',owners=[self.owner(x)]))
        spec=dict(field='expressions.form',conditions=[dict(field='expressions.category',value='collocation'),dict(field='headword',value='eat')])
        code,result=self.call('/api/lexemes?'+urlencode(dict(q='bullets',search=json.dumps(spec))))
        self.assertEqual(code,200,result);self.assertEqual(result['total'],0)
        spec['conditions'][0]['value']='idiom'
        self.assertEqual(self.call('/api/lexemes?'+urlencode(dict(q='bullets',search=json.dumps(spec))))[1]['total'],1)

    def test_export_snapshot_and_orphan_protection(self):
        x=self.save('eat');e=self.expression(x)
        first=self.call('/api/dictionary-expressions')[1]
        e['notes']='Changed';self.call('/api/expression-save',e)
        second=self.call('/api/dictionary-expressions')[1]
        self.assertNotEqual(first['snapshot'],second['snapshot'])
        with server.connect(audit=False) as db:
            db.execute('BEGIN');db.execute('DELETE FROM dictionary_expressions WHERE id=?',(e['id'],))
            with self.assertRaises(ValueError):expressions.validate(db)
            db.rollback()

    def test_sense_guard_atomic_failure_and_language(self):
        x=self.save('eat',dict(usages=[dict(pos='verb',senses=[dict(short_gloss='eat')])]))
        u=x['body']['usages'][0]
        code,e=self.call('/api/expression-save',dict(form='eat rice',owners=[dict(target_id=x['id'],usage_id=u['id'],sense_id=u['senses'][0]['id'])]))
        self.assertEqual(code,200,e)
        bad=copy.deepcopy(x);bad['body']['usages']=[]
        self.assertEqual(self.call('/api/lexeme-save',bad)[0],400)
        self.assertEqual(self.get(x)['body']['usages'],x['body']['usages'])
        with mock.patch.object(server.journal,'record',side_effect=ValueError('injected')):
            self.assertEqual(self.call('/api/expression-save',{**e,'notes':'failed'})[0],400)
        self.assertEqual(self.read(e)['notes'],'')
        _,foreign=self.call('/api/save-language',dict(name='Foreign',metadata={}))
        self.assertEqual(self.call('/api/expression-save',{**e,'_language':foreign['id']})[0],400)

    def test_evidence_copy_exchange_and_backup(self):
        x=self.save('eat');_,sample=self.call('/api/example-save',dict(body=dict(ipa='Eat rice.',words=[dict(form='eat',gloss='EAT')],targets=[])))
        e=self.expression(x,evidence=[dict(kind='independent',record_id=sample['id'])])
        self.assertEqual(self.call('/api/example-delete',{**sample,'confirmed':True})[0],400)
        _,copied=self.call('/api/dictionary-copy',dict(id=x['id'],revision=x['revision'],kind='lexeme',confirmed=True))
        self.assertEqual(self.call('/api/dictionary-expressions?language=ordos&target='+copied['id'])[1]['total'],1)
        bundle=self.call('/api/export-language?language=ordos')[1]
        self.assertEqual(len(bundle['dictionary_expressions']),1)
        _,other=self.call('/api/save-language',dict(name='Copy',metadata={}))
        code,result=self.call('/api/import-language',dict(_language=other['id'],bundle=bundle))
        self.assertEqual(code,200,result)
        copied_e=self.call('/api/dictionary-expressions?language='+other['id'])[1]['items'][0]
        self.assertNotEqual(copied_e['id'],e['id']);self.assertNotEqual(copied_e['evidence'][0]['record_id'],sample['id'])
        self.assertEqual(len(copied_e['owners']),2)

    def test_backup_restore_and_old_bundle(self):
        from pathlib import Path
        from corporium.restore_backup import restore
        x=self.save('eat');e=self.expression(x)
        backup=self.call('/api/backup')[1]
        path=Path(self.temp.name)/'backup.json';path.write_text(json.dumps(backup),encoding='utf-8')
        destination=Path(self.temp.name)/'restored.sqlite3';restore(path,destination)
        original=server.DB
        try:
            server.DB=destination
            self.assertEqual(self.read(e)['form'],e['form'])
            self.assertEqual(self.undo()[0],200)
            self.assertEqual(self.call('/api/expression-statistics')[1]['total'],0)
        finally:server.DB=original
        bundle=self.call('/api/export-language?language=ordos')[1]
        for k in (*expressions.TABLES,'expression_version'):bundle.pop(k,None)
        _,lid=self.call('/api/save-language',dict(name='Legacy',metadata={}))
        self.assertEqual(self.call('/api/import-language',dict(_language=lid['id'],bundle=bundle))[0],200)
        self.assertEqual(self.call('/api/expression-statistics?language='+lid['id'])[1]['total'],0)

    def test_sqlite_package_and_language_delete(self):
        from corporium import project_backup, language_exchange
        from pathlib import Path
        x=self.save('eat');e=self.expression(x)
        with server.connect(audit=False) as db:package=project_backup.prepare(db,server.DB)
        restored=Path(self.temp.name)/'package.sqlite3'
        project_backup.restore(language_exchange.staged(server.DB,package['token'],'project-backup'),restored)
        original=server.DB
        try:
            server.DB=restored;server.init();self.assertEqual(self.read(e)['form'],e['form'])
            self.assertEqual(self.undo()[0],200)
            self.assertEqual(self.call('/api/expression-statistics')[1]['total'],0)
        finally:server.DB=original
        language=next(r for r in self.call('/api/languages')[1] if r['id']=='ordos')
        code,plan=self.call('/api/language-delete-preview',dict(id='ordos',revision=language['revision']))
        self.assertEqual(code,200,plan)
        code,result=self.call('/api/delete-language',dict(id='ordos',revision=plan['revision'],token=plan['token'],confirmed=True))
        self.assertEqual(code,200,result)
        with server.connect(audit=False) as db:
            for table in expressions.TABLES:self.assertEqual(db.execute('SELECT count(*) FROM '+table).fetchone()[0],0)

    def test_writing_replace_and_no_corpus_side_effects(self):
        x=self.save('eat');_,w=self.call('/api/writing-save',dict(name='IPA',font='Junicode'))
        e=self.expression(x,writings=[dict(type_id=w['id'],text='eːt')],tags=[dict(type='register',value='colloquial')])
        self.assertEqual(self.call('/api/writing-delete',{**w,'confirmed':True})[0],400)
        _,other=self.call('/api/writing-save',dict(name='Other',font='Junicode'))
        self.assertEqual(self.call('/api/writing-delete',{**w,'confirmed':True,'replacement_id':other['id']})[0],200)
        self.assertEqual(self.read(e)['writings'][0]['type_id'],other['id'])
        with server.connect(audit=False) as db:
            for table in ('entries','dictionary_examples','corpus_units','lexical_links'):
                self.assertEqual(db.execute('SELECT count(*) FROM '+table).fetchone()[0],0)
        self.assertEqual(self.undo()[0],200)
        self.assertEqual(self.read(e)['writings'][0]['type_id'],w['id'])

    def test_corpus_evidence_and_sentence_delete_protection(self):
        self.call('/api/import',dict(title='Fictional',content='#pass([test], (([eat],[EAT]),), [translation])'))
        sample=self.call('/api/entries')[1]['items'][0]
        x=self.save('eat');e=self.expression(x,evidence=[dict(kind='corpus',record_id=sample['id'])])
        self.assertEqual(e['evidence'][0]['preview'],'test')
        with server.connect(audit=False) as db:
            db.execute('BEGIN');db.execute('DELETE FROM entries WHERE id=?',(sample['id'],))
            with self.assertRaises(ValueError):expressions.validate(db)
            db.rollback()

    def test_shared_morpheme_merge_preserves_ownership(self):
        _,a=self.call('/api/morpheme-save',dict(form='a',body=dict(gloss='A')))
        _,b=self.call('/api/morpheme-save',dict(form='b',body=dict(gloss='B')))
        e=self.expression(a)
        code,result=self.call('/api/morpheme-merge',dict(id=a['id'],revision=a['revision'],target_id=b['id'],target_revision=b['revision'],confirmed=True))
        self.assertEqual(code,200,result)
        self.assertEqual(self.read(e)['owners'][0]['target_id'],b['id'])
        self.assertEqual(self.undo()[0],200)
        self.assertEqual(self.read(e)['owners'][0]['target_id'],a['id'])

    def test_concrete_sense_required_and_grouped_paging(self):
        x=self.save('eat',dict(usages=[dict(senses=[dict(short_gloss='consume'),dict(short_gloss='corrode')])]))
        one=self.owner(x);two=self.owner(x,1)
        for scope in [dict(target_id=x['id']),dict(target_id=x['id'],usage_id=one['usage_id'])]:
            code,error=self.call('/api/expression-save',dict(form='invalid',owners=[scope]))
            self.assertEqual(code,400,error)
        self.assertEqual(self.call('/api/expression-statistics')[1]['total'],0)
        e=self.expression(x);e['owners'].append(two)
        self.assertEqual(self.call('/api/expression-save',e)[0],200)
        with server.connect(audit=False) as db:
            db.execute('BEGIN')
            for i in range(21):expressions.mutate(db,'ordos','save',dict(form=str(i),owners=[one]))
            grouped=expressions.listing(db,'ordos',dict(target=x['id'],grouped='1'))
            groups={g['sense_id']:g for g in grouped['groups']}
            self.assertEqual(groups[one['sense_id']]['total'],22)
            self.assertEqual(groups[two['sense_id']]['total'],1)
            self.assertEqual(len(grouped['items']),20)
            self.assertEqual(grouped['total'],22)  # Unique expressions, not first-page length or summed sense totals.
            second=expressions.listing(db,'ordos',dict(target=x['id'],usage_id=one['usage_id'],sense_id=one['sense_id'],page=2))
            self.assertEqual(len(second['items']),2)
            db.rollback()

    def test_legacy_pending_assignment_and_undo(self):
        x=self.save('eat');e=self.expression(x);scope=self.owner(x)
        with server.connect(audit=False) as db:
            db.execute("UPDATE expression_owners SET usage_id='',sense_id='' WHERE expression_id=?",(e['id'],));db.commit()
            expressions.validate(db)
        pending=self.call('/api/dictionary-expressions?'+urlencode(dict(language='ordos',target=x['id'],grouped='1')))[1]
        self.assertEqual(pending['groups'][0]['sense_id'],'');self.assertEqual(pending['groups'][0]['ids'],[e['id']])
        e=self.read(e)
        self.assertEqual(self.call('/api/expression-save',e)[0],400)
        e['owners'][0].update(scope)
        self.assertEqual(self.call('/api/expression-save',e)[0],200)
        self.assertEqual(self.read(e)['owners'][0]['sense_id'],scope['sense_id'])
        self.assertEqual(self.undo()[0],200)
        self.assertEqual(self.read(e)['owners'][0]['sense_id'],'')
        self.assertEqual(self.undo('redo')[0],200)
        self.assertEqual(self.read(e)['owners'][0]['sense_id'],scope['sense_id'])

    def test_read_cache_invalidation_and_page_size(self):
        x=self.save('eat');e=self.expression(x)
        url='/api/lexemes?language=ordos&q=unique-new-expression'
        self.assertEqual(self.call(url)[1]['total'],0)
        e['form']='unique-new-expression';self.assertEqual(self.call('/api/expression-save',e)[0],200)
        self.assertEqual(self.call(url)[1]['total'],1)
        self.assertEqual(self.undo()[0],200)
        self.assertEqual(self.call(url)[1]['total'],0)
        scope=self.owner(x)
        with server.connect(audit=False) as db:
            db.execute('BEGIN')
            for i in range(23):expressions.mutate(db,'ordos','save',dict(form='item '+str(i),owners=[scope]))
            result=expressions.listing(db,'ordos',dict(target=x['id']))
            self.assertEqual(len(result['items']),20);self.assertEqual(result['pages'],2)
            db.rollback()

    def test_duplicate_owner_selection_keeps_legacy_identity_and_both_notes(self):
        x=self.save('arsalang');e=self.expression(x);scope=self.owner(x);oid=e['owners'][0]['id']
        with server.connect(audit=False) as db:
            db.execute("UPDATE expression_owners SET usage_id='',sense_id='',notes='old local note' WHERE id=?",(oid,));db.commit()
        e=self.read(e);e['owners'][0].update(scope)
        e['owners'].insert(0,{**scope,'notes':'new local note'})
        code,saved=self.call('/api/expression-save',e);self.assertEqual(code,200,saved)
        self.assertEqual(len(saved['owners']),1);self.assertEqual(saved['owners'][0]['id'],oid)
        self.assertEqual(saved['owners'][0]['notes'],'new local note\n\nold local note')
        self.assertEqual(self.undo()[0],200);restored=self.read(e)['owners'][0]
        self.assertEqual(restored['id'],oid);self.assertEqual(restored['sense_id'],'');self.assertEqual(restored['notes'],'old local note')
        self.assertEqual(self.undo('redo')[0],200);self.assertEqual(self.read(e)['owners'][0]['notes'],saved['owners'][0]['notes'])

    def test_duplicate_saved_owners_keep_destination_identity_and_distinct_notes(self):
        x=self.save('eat',dict(usages=[dict(senses=[dict(short_gloss='one'),dict(short_gloss='two')])]))
        one=self.owner(x);two=self.owner(x,1)
        code,e=self.call('/api/expression-save',dict(form='expression',owners=[{**one,'notes':'first'},{**two,'notes':'second'}]));self.assertEqual(code,200,e)
        original=copy.deepcopy(e);destination=e['owners'][1]['id'];e['owners'][0].update(two)
        code,saved=self.call('/api/expression-save',e);self.assertEqual(code,200,saved)
        self.assertEqual(len(saved['owners']),1);self.assertEqual(saved['owners'][0]['id'],destination);self.assertEqual(saved['owners'][0]['notes'],'first\n\nsecond')
        self.assertEqual(self.undo()[0],200);restored=self.read(e)
        self.assertEqual([(o['id'],o['sense_id'],o['notes']) for o in restored['owners']],[(o['id'],o['sense_id'],o['notes']) for o in original['owners']])
        self.assertEqual(self.undo('redo')[0],200);saved=self.read(e);generation=self.call('/api/undo-state')[1]['generation']
        saved['owners'].append({**two,'notes':saved['owners'][0]['notes']})
        self.assertEqual(self.call('/api/expression-save',saved)[0],200);self.assertEqual(self.call('/api/undo-state')[1]['generation'],generation)

    def test_owner_scope_swap_and_replacement_do_not_hit_transient_uniqueness(self):
        x=self.save('eat',dict(usages=[dict(senses=[dict(short_gloss='one'),dict(short_gloss='two')])]))
        one=self.owner(x);two=self.owner(x,1)
        _,e=self.call('/api/expression-save',dict(form='expression',owners=[{**one,'notes':'first'},{**two,'notes':'second'}]))
        ids=[o['id'] for o in e['owners']];e['owners'][0].update(two);e['owners'][1].update(one)
        code,saved=self.call('/api/expression-save',e);self.assertEqual(code,200,saved)
        self.assertEqual([o['id'] for o in saved['owners']],ids)
        self.assertEqual([o['sense_id'] for o in saved['owners']],[two['sense_id'],one['sense_id']])
        self.assertEqual(self.undo()[0],200);self.assertEqual(self.undo('redo')[0],200)
        saved=self.read(e);saved['owners']=saved['owners'][:1];saved['owners'][0].update(one)
        code,saved=self.call('/api/expression-save',saved);self.assertEqual(code,200,saved)
        self.assertEqual(saved['owners'][0]['id'],ids[0]);self.assertEqual(self.undo()[0],200)
        self.assertEqual(len(self.read(e)['owners']),2)

    def test_owner_move_preserves_rowid_before_new_link_can_reuse_it(self):
        x=self.save('eat',dict(usages=[dict(senses=[dict(short_gloss='one'),dict(short_gloss='two')])]))
        one=self.owner(x);two=self.owner(x,1);e=self.expression(x);oid=e['owners'][0]['id']
        with server.connect(audit=False) as db:rowid=db.execute('SELECT rowid FROM expression_owners WHERE id=?',(oid,)).fetchone()[0]
        e['owners'][0].update(two);e['owners'].insert(0,{**one,'notes':'new link comes first'})
        code,saved=self.call('/api/expression-save',e);self.assertEqual(code,200,saved)
        self.assertEqual(saved['owners'][1]['id'],oid)
        with server.connect(audit=False) as db:self.assertEqual(db.execute('SELECT rowid FROM expression_owners WHERE id=?',(oid,)).fetchone()[0],rowid)
        self.assertEqual(self.undo()[0],200);self.assertEqual(len(self.read(e)['owners']),1)
        self.assertEqual(self.undo('redo')[0],200);self.assertEqual(len(self.read(e)['owners']),2)

    def test_duplicate_normalization_does_not_bypass_identity_or_text_validation(self):
        x=self.save('eat');e=self.expression(x);owner=e['owners'][0]
        for additional in [{**owner},{**owner,'id':'not-an-owner'},{**self.owner(x),'notes':123}]:
            code,_=self.call('/api/expression-save',{**e,'owners':[owner,additional]});self.assertEqual(code,400)
            self.assertEqual(self.read(e),e)
        long={**self.owner(x),'notes':'a'*60000};other={**self.owner(x),'notes':'b'*60000}
        code,_=self.call('/api/expression-save',{**e,'owners':[long,other]});self.assertEqual(code,400);self.assertEqual(self.read(e),e)

    def test_background_parent_save_merges_duplicate_owner_with_undo(self):
        from test_long_task_writes import WriteTasks
        x=self.save('arsalang');e=self.expression(x);scope=self.owner(x)
        with server.connect(audit=False) as db:
            db.execute("UPDATE expression_owners SET usage_id='',sense_id='' WHERE expression_id=?",(e['id'],));db.commit()
        e=self.read(e);e['owners'][0].update(scope);e['owners'].append({**scope,'notes':'kept'})
        jid=WriteTasks.submit(self,'lexeme-save',{**x,'body':{**x['body'],'notes':'parent draft'},'_expressions':[e]});state=WriteTasks.wait(self,jid)
        self.assertEqual(state['state'],'done',state);self.assertEqual(len(self.read(e)['owners']),1)
        self.assertEqual(self.get(x)['body']['notes'],'parent draft');self.assertEqual(self.read(e)['owners'][0]['notes'],'kept')
        self.assertEqual(self.undo()[0],200);self.assertEqual(self.read(e)['owners'][0]['sense_id'],'');self.assertEqual(self.get(x)['body'].get('notes',''),'')
        self.assertEqual(self.undo('redo')[0],200);self.assertEqual(self.read(e)['owners'][0]['sense_id'],scope['sense_id'])

    def test_parent_save_assigns_legacy_expression_in_one_history_step(self):
        x=self.save('arsalang');e=self.expression(x);scope=self.owner(x)
        with server.connect(audit=False) as db:
            db.execute("UPDATE expression_owners SET usage_id='',sense_id='' WHERE expression_id=?",(e['id'],));db.commit()
        e=self.read(e);e['owners'][0].update(scope)
        prior=self.call('/api/undo-state')[1]
        request={**x,'body':{**x['body'],'notes':'parent and expression'},'_expressions':[e],'_view_revision':prior['workspace_revision']}
        code,saved=self.call('/api/lexeme-save',request);self.assertEqual(code,200,saved)
        self.assertEqual(saved['_expressions_saved'],[e['id']]);self.assertNotIn('_view_update',saved)
        self.assertEqual(self.call('/api/undo-state')[1]['generation'],prior['generation']+1)
        self.assertEqual(self.get(x)['body']['notes'],'parent and expression')
        self.assertEqual(self.read(e)['owners'][0]['sense_id'],scope['sense_id'])
        self.assertEqual(self.undo()[0],200);self.assertEqual(self.get(x)['body'].get('notes',''),'');self.assertEqual(self.read(e)['owners'][0]['sense_id'],'')
        self.assertEqual(self.undo('redo')[0],200);self.assertEqual(self.get(x)['body']['notes'],'parent and expression');self.assertEqual(self.read(e)['owners'][0]['sense_id'],scope['sense_id'])

    def test_parent_save_expression_failure_rolls_back_parent(self):
        x=self.save('eat');e=self.expression(x);before=self.get(x);history=self.call('/api/undo-state')[1]['generation']
        for invalid in [[],[dict(form='',owners=[self.owner(x)])],[{**e,'revision':e['revision']-1}]]:
            code,error=self.call('/api/lexeme-save',{**x,'body':{**x['body'],'notes':'must rollback'},'_expressions':invalid})
            self.assertEqual(code,400,error);self.assertEqual(self.get(x),before);self.assertEqual(self.read(e)['revision'],e['revision'])
            self.assertEqual(self.call('/api/undo-state')[1]['generation'],history)
        with mock.patch.object(server.journal,'record',side_effect=ValueError('late failure')):
            self.assertEqual(self.call('/api/lexeme-save',{**x,'body':{**x['body'],'notes':'must rollback'},'_expressions':[{**e,'notes':'must rollback too'}]})[0],400)
        self.assertEqual(self.get(x),before);self.assertEqual(self.read(e)['notes'],'')

    def test_stale_parent_and_unrelated_expression_do_not_write(self):
        x=self.save('eat');y=self.save('rice');e=self.expression(y)
        before=self.get(x);history=self.call('/api/undo-state')[1]['generation']
        self.assertEqual(self.call('/api/lexeme-save',{**x,'body':{**x['body'],'notes':'wrong owner'},'_expressions':[{**e,'notes':'must not change'}]})[0],400)
        self.assertEqual(self.get(x),before);self.assertEqual(self.read(e)['notes'],'');self.assertEqual(self.call('/api/undo-state')[1]['generation'],history)
        own=self.expression(x)
        self.assertEqual(self.call('/api/lexeme-save',{**x,'revision':x['revision']-1,'_expressions':[{**own,'notes':'must not change'}]})[0],400)
        self.assertEqual(self.read(own)['notes'],'')

    def test_parent_save_can_create_expression_and_move_sense_atomically(self):
        x=self.save('eat',dict(usages=[dict(senses=[dict(short_gloss='first'),dict(short_gloss='second')])]))
        one=self.owner(x);two=self.owner(x,1)
        code,result=self.call('/api/lexeme-save',{**x,'_expressions':[dict(form='eat rice',owners=[one])]})
        self.assertEqual(code,200,result);e=self.call('/api/dictionary-expression?id='+result['_expressions_saved'][0])[1]
        x=self.get(x);x['body']['usages'][0]['senses'].pop(0);e['owners'][0].update(two)
        code,result=self.call('/api/lexeme-save',{**x,'_expressions':[e]});self.assertEqual(code,200,result)
        self.assertEqual(self.read(e)['owners'][0]['sense_id'],two['sense_id'])
        self.assertEqual(len(self.get(x)['body']['usages'][0]['senses']),1)
        self.assertEqual(self.undo()[0],200);self.assertEqual(self.read(e)['owners'][0]['sense_id'],one['sense_id']);self.assertEqual(len(self.get(x)['body']['usages'][0]['senses']),2)

    def test_morpheme_and_expression_save_together(self):
        _,m=self.call('/api/morpheme-save',dict(form='-n',body=dict(gloss='GEN')));e=self.expression(m)
        code,result=self.call('/api/morpheme-save',{**m,'body':{**m['body'],'notes':'parent'},'_expressions':[{**e,'notes':'child'}]})
        self.assertEqual(code,200,result);self.assertEqual(result['_expressions_saved'],[e['id']]);self.assertEqual(self.read(e)['notes'],'child')
        self.assertEqual(self.call('/api/morpheme?id='+m['id'])[1]['body']['notes'],'parent')
        self.assertEqual(self.undo()[0],200);self.assertEqual(self.read(e)['notes'],'');self.assertEqual(self.call('/api/morpheme?id='+m['id'])[1]['body'].get('notes',''),'')

    def test_background_parent_saves_include_expression(self):
        from test_long_task_writes import WriteTasks
        for kind in ['lexeme','morpheme']:
            with self.subTest(kind=kind):
                x=self.save('word') if kind=='lexeme' else self.call('/api/morpheme-save',dict(form='morph',body=dict(gloss='M')))[1]
                e=self.expression(x);prior=self.call('/api/undo-state')[1]
                request={**x,'body':{**x['body'],'notes':'parent'},'_expressions':[{**e,'notes':'child'}],'_view_revision':prior['workspace_revision']}
                jid=WriteTasks.submit(self,kind+'-save',request);state=WriteTasks.wait(self,jid)
                self.assertEqual(state['state'],'done',state);self.assertEqual(state['result']['_expressions_saved'],[e['id']]);self.assertNotIn('_view_update',state['result'])
                self.assertEqual(self.read(e)['notes'],'child');self.assertEqual(self.get(x)['body']['notes'],'parent')
                self.assertEqual(self.undo()[0],200);self.assertEqual(self.read(e)['notes'],'');self.assertEqual(self.get(x)['body'].get('notes',''),'')

    def test_cancelling_combined_background_save_rolls_back_both(self):
        from corporium import task_operations, long_tasks
        from test_long_task_writes import WriteTasks
        x=self.save('word');e=self.expression(x);prior=self.call('/api/undo-state')[1]['generation'];dispatch=task_operations.dispatch;observed=[]
        def cancel(db,*args):
            result=dispatch(db,*args)
            observed.append(db.execute('SELECT notes FROM dictionary_expressions WHERE id=?',(e['id'],)).fetchone()[0])
            job=long_tasks.CURRENT.get();long_tasks.cancel(job['project'],job['id']);return result
        with mock.patch.object(task_operations,'dispatch',cancel):
            jid=WriteTasks.submit(self,'lexeme-save',{**x,'body':{**x['body'],'notes':'parent'},'_expressions':[{**e,'notes':'child'}]});state=WriteTasks.wait(self,jid)
        self.assertEqual(state['state'],'cancelled',state);self.assertEqual(observed,['child'])
        self.assertEqual(self.read(e)['notes'],'');self.assertEqual(self.get(x)['body'].get('notes',''),'');self.assertEqual(self.call('/api/undo-state')[1]['generation'],prior)


    def legacy_usage(self,e):
        from corporium import save_validation
        with server.connect(audit=False) as db:
            db.execute("ALTER TABLE dictionary_expressions ADD COLUMN usage_note TEXT NOT NULL DEFAULT ''")
            db.execute("UPDATE dictionary_expressions SET usage_note='legacy usage to retire' WHERE id=?",(e['id'],))
            save_validation.initialize(db)

    def test_retired_usage_is_absent_from_new_schema_api_search_and_exchange(self):
        x=self.save('word');e=self.expression(x,usage_note='obsolete input',notes='retained note')
        self.assertNotIn('usage_note',e);self.assertNotIn('usage_note',expressions.FIELDS)
        with server.connect(audit=False) as db:
            self.assertFalse(expressions.usage_column(db));self.assertFalse(expressions.needed(db))
            self.assertFalse(expressions.Search(db,'ordos').find('obsolete input'))
        bundle=self.call('/api/export-language?language=ordos')[1]
        self.assertEqual(bundle['expression_version'],2);self.assertNotIn('usage_note',bundle['dictionary_expressions'][0])
        bundle['expression_version']=1;bundle['dictionary_expressions'][0]['usage_note']='old exchange value'
        _,other=self.call('/api/save-language',dict(name='Legacy import',metadata={}))
        code,result=self.call('/api/import-language',dict(_language=other['id'],bundle=bundle));self.assertEqual(code,200,result)
        loaded=self.call('/api/dictionary-expressions?language='+other['id'])[1]['items'][0]
        self.assertNotIn('usage_note',loaded);self.assertEqual(loaded['notes'],'retained note')

    def test_usage_migration_keeps_other_values_rowids_children_and_old_history(self):
        e=self.expression(self.save('word'),source='source',notes='note');self.legacy_usage(e)
        with server.connect(audit=False) as db:
            before=dict(db.execute('SELECT rowid,* FROM dictionary_expressions WHERE id=?',(e['id'],)).fetchone());before.pop('usage_note')
            owners=[tuple(r) for r in db.execute('SELECT rowid,* FROM expression_owners')]
            history=[tuple(r) for r in db.execute('SELECT * FROM undo_steps')]
            self.assertTrue(expressions.needed(db));expressions.initialize(db)
            self.assertEqual(dict(db.execute('SELECT rowid,* FROM dictionary_expressions WHERE id=?',(e['id'],)).fetchone()),before)
            self.assertEqual([tuple(r) for r in db.execute('SELECT rowid,* FROM expression_owners')],owners)
            self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM undo_steps')],history)
            self.assertNotIn('usage_note',db.execute("SELECT sql FROM sqlite_master WHERE name='save_validation_watch_dictionary_expressions_update'").fetchone()[0])
            token=db.execute("SELECT token FROM read_view_tokens WHERE domain='dictionary'").fetchone()[0]
            expressions.initialize(db);self.assertEqual(db.execute("SELECT token FROM read_view_tokens WHERE domain='dictionary'").fetchone()[0],token)
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall())

    def test_usage_migration_rolls_back_column_guards_and_cache_on_failure(self):
        from corporium import save_validation
        e=self.expression(self.save('word'));self.legacy_usage(e)
        with server.connect(audit=False) as db:
            schema=list(map(tuple,db.execute("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")))
            token=db.execute("SELECT token FROM read_view_tokens WHERE domain='dictionary'").fetchone()[0]
            with mock.patch.object(save_validation,'initialize',side_effect=RuntimeError('injected')):
                with self.assertRaisesRegex(RuntimeError,'injected'):expressions.initialize(db)
            self.assertTrue(expressions.usage_column(db))
            self.assertEqual(list(map(tuple,db.execute("SELECT type,name,sql FROM sqlite_master ORDER BY type,name"))),schema)
            self.assertEqual(db.execute("SELECT token FROM read_view_tokens WHERE domain='dictionary'").fetchone()[0],token)
            self.assertEqual(db.execute('SELECT usage_note FROM dictionary_expressions').fetchone()[0],'legacy usage to retire')

    def test_startup_backs_up_usage_column_and_old_undo_replays_without_it(self):
        import sqlite3
        e=self.expression(self.save('word'));self.legacy_usage(e)
        code,new=self.call('/api/expression-save',{**self.read(e),'notes':'edited before migration'});self.assertEqual(code,200,new)
        server.init()
        backups=list((server.DB.parent/'backups').glob('*.sqlite3'));self.assertTrue(backups)
        with closing(sqlite3.connect(backups[-1])) as db:self.assertTrue(expressions.usage_column(db))
        self.assertNotIn('usage_note',self.read(e));self.assertEqual(self.undo()[0],200)
        self.assertEqual(self.read(e)['notes'],'');self.assertEqual(self.undo('redo')[0],200)
        self.assertEqual(self.read(e)['notes'],'edited before migration');self.assertNotIn('usage_note',self.read(e))

    def test_old_sqlite_and_json_restore_drop_usage_without_losing_notes(self):
        from corporium import project_backup, language_exchange
        import sqlite3
        from pathlib import Path
        from corporium.restore_backup import restore
        e=self.expression(self.save('word'),notes='retained');self.legacy_usage(e)
        code,new=self.call('/api/expression-save',{**self.read(e),'source':'new source'});self.assertEqual(code,200,new)
        with server.connect(audit=False) as db:package=project_backup.prepare(db,server.DB)
        snapshot=self.call('/api/backup')[1];json_path=Path(self.temp.name)/'legacy.json';json_path.write_text(json.dumps(snapshot),encoding='utf-8')
        for kind,source in [('sqlite',language_exchange.staged(server.DB,package['token'],'project-backup')),('json',json_path)]:
            dest=Path(self.temp.name)/(kind+'-restore.sqlite3');restore(source,dest)
            with closing(sqlite3.connect(dest)) as db:
                self.assertFalse(expressions.usage_column(db));self.assertEqual(db.execute('SELECT notes FROM dictionary_expressions').fetchone()[0],'retained')
            original=server.DB
            try:
                server.DB=dest;server.init();self.assertEqual(self.undo()[0],200);self.assertEqual(self.read(e)['source'],'');self.assertNotIn('usage_note',self.read(e))
            finally:server.DB=original


    def test_empty_optional_rows_are_omitted_and_do_not_create_history(self):
        x=self.save('eat');e=self.expression(x)
        generation=self.call('/api/undo-state')[1]['generation']
        e['tags']=[dict(type='register',value=' \t ',note='\n')]
        e['writings']=[dict(type_id='not-chosen',text=' \n ')]
        code,saved=self.call('/api/expression-save',e)
        self.assertEqual(code,200,saved);self.assertEqual(saved['tags'],[]);self.assertEqual(saved['writings'],[])
        self.assertEqual(saved['revision'],e['revision']);self.assertEqual(self.call('/api/undo-state')[1]['generation'],generation)

    def test_parent_save_prunes_empty_tags_and_keeps_filled_draft_atomically(self):
        from test_long_task_writes import WriteTasks
        x=self.save('eat');e=self.expression(x,tags=[dict(type='register',value='old')])
        old=copy.deepcopy(e);e['meaning']='new meaning';e['tags'][0]['value']='  '
        e['tags'].append(dict(type='register',value='new',note='retained note'))
        e['tags'].append(dict(type='register',value=''))
        e['writings']=[dict(type_id='placeholder',text='')]
        jid=WriteTasks.submit(self,'lexeme-save',{**x,'body':{**x['body'],'notes':'parent changed'},'_expressions':[e]})
        state=WriteTasks.wait(self,jid);self.assertEqual(state['state'],'done',state)
        saved=self.read(e);self.assertEqual(saved['meaning'],'new meaning');self.assertEqual(len(saved['tags']),1)
        self.assertEqual(saved['tags'][0]['value'],'new');self.assertEqual(saved['tags'][0]['note'],'retained note')
        self.assertEqual(saved['writings'],[]);self.assertEqual(self.get(x)['body']['notes'],'parent changed')
        self.assertEqual(self.undo()[0],200);self.assertEqual([{k:v for k,v in t.items() if k!='revision'} for t in self.read(e)['tags']],[{k:v for k,v in t.items() if k!='revision'} for t in old['tags']])
        self.assertEqual(self.get(x)['body'].get('notes',''),'')
        self.assertEqual(self.undo('redo')[0],200);self.assertEqual([{k:v for k,v in t.items() if k!='revision'} for t in self.read(e)['tags']],[{k:v for k,v in t.items() if k!='revision'} for t in saved['tags']])

    def test_cleared_saved_writing_is_removed_and_undo_restores_identity(self):
        x=self.save('eat')
        with server.connect(audit=False) as db:
            db.execute("INSERT INTO writing_types(id,language_id,name,font,position) VALUES('empty-test-writing','ordos','Test script','',0)");db.commit()
        e=self.expression(x,writings=[dict(type_id='empty-test-writing',text='original')]);old=copy.deepcopy(e)
        e['writings'][0]['text']=' \n '
        code,saved=self.call('/api/expression-save',e);self.assertEqual(code,200,saved);self.assertEqual(saved['writings'],[])
        self.assertEqual(self.undo()[0],200);restored=self.read(e)['writings'];self.assertGreater(restored[0]['revision'],old['writings'][0]['revision']);self.assertEqual([{k:v for k,v in w.items() if k!='revision'} for w in restored],[{k:v for k,v in w.items() if k!='revision'} for w in old['writings']])
        self.assertEqual(self.undo('redo')[0],200);self.assertEqual(self.read(e)['writings'],[])

    def test_empty_rows_do_not_bypass_identity_checks_or_discard_notes(self):
        x=self.save('eat');e=self.expression(x,tags=[dict(type='register',value='kept')]);before=self.get(x)
        invalid=[dict(id='foreign-id',type='register',value=''),dict(type='register',value='',note='keep this note')]
        for tag in invalid:
            code,error=self.call('/api/lexeme-save',{**x,'body':{**x['body'],'notes':'must rollback'},'_expressions':[{**e,'tags':[tag]}]})
            self.assertEqual(code,400,error);self.assertEqual(self.get(x),before);self.assertEqual(self.read(e)['tags'],e['tags'])
        duplicate={**e['tags'][0],'value':''}
        self.assertEqual(self.call('/api/expression-save',{**e,'tags':[duplicate,duplicate]})[0],400)
        self.assertEqual(self.read(e)['tags'],e['tags'])


if __name__=='__main__':unittest.main()
