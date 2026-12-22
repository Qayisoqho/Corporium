"""A new desktop project starts with no language, while old projects retain theirs."""
import json
import unittest
from corporium import desktop
from corporium import server
import test_desktop
import test_server


class EmptyProjectTests(unittest.TestCase):
    setUp=test_desktop.DesktopTests.setUp
    tearDown=test_desktop.DesktopTests.tearDown
    call=test_server.APITests.call

    def api(self,path,body=None):
        status,result=self.call('/api/'+path,body)
        self.assertEqual(status,200,result)
        return result

    def test_new_and_reopened_project_have_no_language_or_research_records(self):
        path=self.root/'empty';path.mkdir()
        self.projects.create(path)
        for reopen in (False,True):
            if reopen:self.projects.open(path)
            self.assertEqual(self.api('languages'),[])
            with server.connect(audit=False) as db:
                for table in ('languages','texts','entries','lexemes','morphemes','undo_steps','undo_scopes'):
                    self.assertEqual(db.execute('SELECT count(*) FROM '+table).fetchone()[0],0,table)
                self.assertEqual(db.execute('PRAGMA quick_check').fetchone()[0],'ok')
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
        self.assertEqual(self.call('/api/new-text',dict(title='Must choose a language'))[0],400)
        resumed=desktop.Projects(self.root/'settings')
        self.assertTrue(resumed.restore_last())
        self.assertEqual(self.api('languages'),[])

    def test_first_user_language_can_save_text_and_undo_after_restart(self):
        path=self.root/'manual';self.projects.create(path)
        lid=self.api('save-language',dict(name='User language',metadata={}))['id']
        self.assertNotEqual(lid,'ordos')
        self.assertEqual([r['name'] for r in self.api('languages')],['User language'])
        self.api('import',dict(title='Isolated text',content='#pass([ŋa], (([a],[A]),), [original])',_language=lid))
        row=self.api('entries?language='+lid)['items'][0]
        self.api('save',{**row,'translation':'changed','notes':'','_language':lid})
        self.projects.open(path)
        state=self.api('undo-state?language='+lid)
        self.api('undo',dict(generation=state['generation'],_language=lid))
        self.assertEqual(self.api('entries?language='+lid)['items'][0]['translation'],'original')
        state=self.api('undo-state?language='+lid)
        self.api('redo',dict(generation=state['generation'],_language=lid))
        self.assertEqual(self.api('entries?language='+lid)['items'][0]['translation'],'changed')
        self.assertEqual([r['id'] for r in self.api('languages')],[lid])

    def test_empty_backup_restore_remains_empty(self):
        self.projects.create(self.root/'source')
        backup=self.root/'empty.json'
        backup.write_text(json.dumps(self.api('backup')),encoding='utf-8')
        self.projects.create(self.root/'restored',backup)
        self.assertEqual(self.api('languages'),[])
        self.projects.open(self.root/'restored')
        self.assertEqual(self.api('languages'),[])

    def test_existing_default_language_and_legacy_restore_are_preserved(self):
        old=self.root/'old';(old/'data').mkdir(parents=True)
        server.DB=old/'data/corpus.sqlite3';server.init()
        self.projects.open(old)
        self.assertEqual([r['id'] for r in self.api('languages')],['ordos'])
        backup=self.root/'legacy.json';backup.write_text(json.dumps(self.api('backup')),encoding='utf-8')
        self.projects.create(self.root/'restored-old',backup)
        self.assertEqual([r['id'] for r in self.api('languages')],['ordos'])

    def test_deleting_last_user_language_does_not_reseed_on_reopen(self):
        path=self.root/'delete-last';self.projects.create(path)
        lid=self.api('save-language',dict(name='Temporary language',metadata={}))['id']
        row=self.api('languages')[0]
        plan=self.api('language-delete-preview',dict(id=lid,revision=row['revision'],_language=lid))
        self.api('delete-language',dict(id=lid,revision=plan['revision'],token=plan['token'],_language=lid,confirmed=True))
        self.assertEqual(self.api('languages'),[])
        self.projects.open(path)
        self.assertEqual(self.api('languages'),[])
