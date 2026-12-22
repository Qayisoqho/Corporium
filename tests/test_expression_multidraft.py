"""Multiple expression drafts share their parent's transaction and undo step."""
import unittest
from unittest import mock
from corporium import server
import test_dictionary_expressions as expression_tests


class MultiDraftTests(unittest.TestCase):
    setUp=expression_tests.ExpressionsTests.setUp
    tearDown=expression_tests.ExpressionsTests.tearDown
    call=expression_tests.ExpressionsTests.call
    undo=expression_tests.ExpressionsTests.undo
    save=expression_tests.ExpressionsTests.save
    owner=expression_tests.ExpressionsTests.owner
    get=expression_tests.ExpressionsTests.get
    expression=expression_tests.ExpressionsTests.expression
    read=expression_tests.ExpressionsTests.read

    def test_parent_batch_is_one_history_step_with_undo_and_redo(self):
        x=self.save('eat');a=self.expression(x);b=self.expression(x)
        generation=self.call('/api/undo-state')[1]['generation']
        drafts=[{**a,'meaning':'first edited'},{**b,'meaning':'second edited'},dict(form='new phrase',owners=[self.owner(x)],tags=[dict(type='register',value='')])]
        code,saved=self.call('/api/lexeme-save',{**x,'body':{**x['body'],'notes':'parent edited'},'_expressions':drafts})
        self.assertEqual(code,200,saved);self.assertEqual(saved['_expressions_saved'][:2],[a['id'],b['id']]);self.assertEqual(len(saved['_expressions_saved']),3)
        new_id=saved['_expressions_saved'][2]
        self.assertEqual(self.call('/api/undo-state')[1]['generation'],generation+1)
        self.assertEqual(self.read(a)['meaning'],'first edited');self.assertEqual(self.read(b)['meaning'],'second edited')
        self.assertEqual(self.call('/api/dictionary-expression?id='+new_id)[1]['tags'],[])
        self.assertEqual(self.undo()[0],200);self.assertEqual(self.read(a)['meaning'],a['meaning']);self.assertEqual(self.read(b)['meaning'],b['meaning'])
        self.assertNotEqual(self.call('/api/dictionary-expression?id='+new_id)[0],200)
        self.assertEqual(self.get(x)['body'].get('notes',''),'')
        self.assertEqual(self.undo('redo')[0],200);self.assertEqual(self.read(a)['meaning'],'first edited');self.assertEqual(self.read(b)['meaning'],'second edited')
        self.assertEqual(self.call('/api/dictionary-expression?id='+new_id)[0],200)

    def test_later_invalid_stale_or_duplicate_draft_rolls_back_entire_batch(self):
        x=self.save('eat');a=self.expression(x);b=self.expression(x);before=self.get(x);generation=self.call('/api/undo-state')[1]['generation']
        invalid=[{**b,'form':''},{**b,'revision':b['revision']-1},{**a,'notes':'duplicate'},dict(form='new',owners=[dict(target_id=x['id'],usage_id='',sense_id='')])]
        for last in invalid:
            with self.subTest(last=last):
                code,error=self.call('/api/lexeme-save',{**x,'body':{**x['body'],'notes':'rollback'},'_expressions':[{**a,'meaning':'rollback'},last]})
                self.assertEqual(code,400,error);self.assertEqual(self.get(x),before);self.assertEqual(self.read(a),a);self.assertEqual(self.read(b),b)
                self.assertEqual(self.call('/api/undo-state')[1]['generation'],generation)

    def test_background_lexeme_and_morpheme_batches(self):
        from test_long_task_writes import WriteTasks
        for kind in ['lexeme','morpheme']:
            with self.subTest(kind=kind):
                x=self.save('word') if kind=='lexeme' else self.call('/api/morpheme-save',dict(form='-n',body=dict(gloss='N')))[1]
                a=self.expression(x);b=self.expression(x);prior=self.call('/api/undo-state')[1]
                request={**x,'body':{**x['body'],'notes':'parent'},'_expressions':[{**a,'notes':'one'},{**b,'notes':'two'}],'_view_revision':prior['workspace_revision']}
                jid=WriteTasks.submit(self,kind+'-save',request);state=WriteTasks.wait(self,jid)
                self.assertEqual(state['state'],'done',state);self.assertEqual(state['result']['_expressions_saved'],[a['id'],b['id']])
                self.assertEqual(self.read(a)['notes'],'one');self.assertEqual(self.read(b)['notes'],'two')
                self.assertEqual(self.call('/api/undo-state')[1]['generation'],prior['generation']+1)
                self.assertEqual(self.undo()[0],200);self.assertEqual(self.read(a)['notes'],'');self.assertEqual(self.read(b)['notes'],'')

    def test_batch_cancel_before_commit_restores_all(self):
        from corporium import task_operations, long_tasks
        from test_long_task_writes import WriteTasks
        x=self.save('word');a=self.expression(x);b=self.expression(x);prior=self.call('/api/undo-state')[1]['generation'];dispatch=task_operations.dispatch
        def cancel(db,*args):
            result=dispatch(db,*args)
            self.assertEqual(db.execute('SELECT notes FROM dictionary_expressions WHERE id=?',(b['id'],)).fetchone()[0],'two')
            job=long_tasks.CURRENT.get();long_tasks.cancel(job['project'],job['id']);return result
        with mock.patch.object(task_operations,'dispatch',cancel):
            jid=WriteTasks.submit(self,'lexeme-save',{**x,'body':{**x['body'],'notes':'parent'},'_expressions':[{**a,'notes':'one'},{**b,'notes':'two'}]});state=WriteTasks.wait(self,jid)
        self.assertEqual(state['state'],'cancelled',state);self.assertEqual(self.read(a),a);self.assertEqual(self.read(b),b)
        self.assertEqual(self.get(x)['body'].get('notes',''),'');self.assertEqual(self.call('/api/undo-state')[1]['generation'],prior)


if __name__=='__main__':unittest.main()
