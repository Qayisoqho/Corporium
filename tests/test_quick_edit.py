import source_fixtures
import copy
import json
import unittest
from unittest.mock import patch
from corporium import server
import test_morpheme_registry


class QuickEditTests(unittest.TestCase):
    for helper in ('setUp','tearDown','call','seed','entries','undo','fixture','assign'):
        locals()[helper]=getattr(test_morpheme_registry.MorphemeRegistryTests,helper)

    def api(self,path,body=None):
        if body is None and path.startswith('quick-edit-settings'):path=path.replace('?_language=','?language=') if '?' in path else path+'?language=ordos'
        code,result=self.call('/api/'+path,body)
        self.assertEqual(code,200,result)
        return result

    def test_settings_language_isolation_revision_and_undo(self):
        t=self.api('writing-save',dict(name='汉字',font='Junicode'))
        before=self.api('quick-edit-settings')
        after=self.api('quick-edit-settings',dict(revision=before['revision'],writing_types=[t['id']]))
        self.assertEqual(after['selected'],[t['id']])
        self.assertEqual(self.call('/api/quick-edit-settings',dict(revision=before['revision'],writing_types=[]))[0],400)
        self.assertEqual(self.undo()[0],200)
        self.assertEqual(self.api('quick-edit-settings')['selected'],[])
        self.assertEqual(self.undo('redo')[0],200)
        other=self.api('save-language',dict(name='其他',metadata={}))['id']
        settings=self.api('quick-edit-settings?_language='+other)
        self.assertEqual(settings['selected'],[])
        self.assertEqual(self.call('/api/quick-edit-settings',dict(_language=other,revision=settings['revision'],writing_types=[t['id']]))[0],400)

    def test_chinese_mode_and_default_columns_save_and_undo_together(self):
        writing=self.api('writing-save',dict(name='汉字',font='Junicode'))
        before=self.api('quick-edit-settings')
        payload=dict(revision=before['revision'],writing_types=[writing['id']],chinese_mode=True)
        for invalid in (dict(payload,chinese_mode='true'),dict(payload,writing_types=['foreign'])):
            self.assertEqual(self.call('/api/quick-edit-settings',invalid)[0],400)
            self.assertEqual(self.api('quick-edit-settings'),before)
        with patch('corporium.lexicon.validate_links',side_effect=AssertionError('Input preferences must be checked locally')):
            saved=self.api('quick-edit-settings',payload)
            self.assertEqual(saved['revision'],before['revision']+1)
            self.assertEqual((saved['chinese_mode'],saved['selected']),(True,[writing['id']]))
            self.assertEqual(self.undo()[0],200)
            undone=self.api('quick-edit-settings')
            self.assertEqual((undone['chinese_mode'],undone['selected']),(False,[]))
            self.assertEqual(self.undo('redo')[0],200)
            redone=self.api('quick-edit-settings')
            self.assertEqual((redone['chinese_mode'],redone['selected']),(True,[writing['id']]))
        columns_only=self.api('quick-edit-settings',dict(revision=redone['revision'],writing_types=[]))
        self.assertTrue(columns_only['chinese_mode'])

    def test_settings_exchange_and_writing_replacement(self):
        a=self.api('writing-save',dict(name='汉字',font='Junicode'))
        b=self.api('writing-save',dict(name='转写',font='Junicode'))
        settings=self.api('quick-edit-settings');self.api('quick-edit-settings',dict(revision=settings['revision'],writing_types=[a['id'],b['id']]))
        bundle=self.api('export-language?language=ordos')
        lid=self.api('save-language',dict(name='复制',metadata={}))['id']
        self.api('import-language',dict(_language=lid,bundle=bundle))
        imported=self.api('quick-edit-settings?_language='+lid)
        self.assertEqual(len(imported['selected']),2)
        self.assertFalse(set(imported['selected'])&{a['id'],b['id']})
        self.api('writing-delete',dict(id=a['id'],revision=a['revision'],replacement_id=b['id'],confirmed=True))
        self.assertEqual(self.api('quick-edit-settings')['selected'],[b['id']])
        self.assertEqual(self.undo()[0],200)
        self.assertEqual(self.api('quick-edit-settings')['selected'],[a['id'],b['id']])

    def test_blank_structure_rows_are_omitted_without_mutating_input(self):
        body=dict(word_structure=dict(memberships=[dict(id='empty-class')],analyses=[dict(id='empty-analysis',default=True,level='unspecified',components=[dict(id='empty-component',form=' ')])]))
        original=copy.deepcopy(body)
        saved=self.api('lexeme-save',dict(headword='test',body=body))
        self.assertEqual(saved['body']['word_structure'],dict(memberships=[],analyses=[]))
        self.assertEqual(body,original)

    def test_unclassified_modules_preserve_notes_parts_and_identity_when_saved_again(self):
        # A deleted class leaves an unclassified module. A class is optional;
        # notes and local principal parts must survive subsequent saves.
        for index,member in enumerate((dict(notes='保留'),dict(title='本地主要部分',notes='调查备注',parts=[dict(label='过去式',form='went',notes='词形备注')]))):
            with self.subTest(member=member):
                body=dict(word_structure=dict(memberships=[member]));original=copy.deepcopy(body)
                saved=self.api('lexeme-save',dict(headword='local-module-'+str(index),body=body))
                stored=saved['body']['word_structure']['memberships'][0]
                self.assertEqual(stored['class_id'],'');self.assertEqual(stored['notes'],member['notes'])
                self.assertEqual(body,original)
                if member.get('parts'):
                    self.assertEqual(stored['parts'][0]['form'],'went');self.assertEqual(stored['parts'][0]['notes'],'词形备注')
                before=copy.deepcopy(stored);request=copy.deepcopy(saved)
                request['body']['word_structure']['memberships'][0]['notes']='修改备注'
                changed=self.api('lexeme-save',request)['body']['word_structure']['memberships'][0]
                self.assertEqual(changed['id'],before['id']);self.assertEqual(changed['parts'],before['parts'])
                self.assertEqual(self.undo()[0],200)
                restored=self.api('lexeme?id='+saved['id'])['body']['word_structure']['memberships'][0]
                self.assertEqual(restored,before)
                self.assertEqual(self.undo('redo')[0],200)
                self.assertEqual(self.api('lexeme?id='+saved['id'])['body']['word_structure']['memberships'][0],changed)

    def test_missing_component_form_and_unknown_class_are_rejected_without_writes(self):
        entries=self.api('lexemes?language=ordos');generation=self.api('undo-state')['generation']
        cases={
            'readings_only':dict(analyses=[dict(components=[dict(readings=['ma'])])]),
            'gloss_only':dict(analyses=[dict(components=[dict(gloss='释义')])]),
            'unknown_class':dict(memberships=[dict(class_id='missing-class',notes='保留')]),
        }
        for name,structure in cases.items():
            with self.subTest(case=name):
                request=dict(headword='invalid-'+name,body=dict(word_structure=structure));original=copy.deepcopy(request)
                code,result=self.call('/api/lexeme-save',request)
                self.assertEqual(code,400,result);self.assertEqual(request,original)
                self.assertEqual(self.api('lexemes?language=ordos'),entries)
                self.assertEqual(self.api('undo-state')['generation'],generation)

    def test_inherit_writings_on_assign_and_saved_response_revision(self):
        _,x=self.fixture();t=self.api('writing-save',dict(name='汉字',font='Junicode'))
        m=self.api('morpheme-save',dict(form='home',body=dict(writings=[dict(type_id=t['id'],text='家')],readings=['ha'])))
        code,result=self.assign(x,create=None,morpheme_id=m['id'],morpheme_revision=m['revision'])
        self.assertEqual(code,200,result)
        x=self.api('lexeme?id='+x['id'])
        self.assertEqual(x['body']['word_structure']['analyses'][0]['components'][0]['writings'],m['body']['writings'])
        x['body']['word_structure']['analyses'][1]['components'][0]['form']='unique'
        saved=self.api('lexeme-save',x)
        self.assertEqual(saved['revision'],self.api('lexeme?id='+x['id'])['revision'])
        self.assertEqual(self.api('morpheme-sync-writings',{})['components'],0)

    def test_repair_only_missing_writings_single_undo_step_and_follow_future_changes(self):
        _,x=self.fixture();t=self.api('writing-save',dict(name='汉字',font='Junicode'))
        m=self.api('morpheme-save',dict(form='home',body=dict(writings=[dict(type_id=t['id'],text='家')])))
        self.assertEqual(self.assign(x,create=None,morpheme_id=m['id'],morpheme_revision=m['revision'],components=[dict(analysis_id='a',component_id='c'),dict(analysis_id='b',component_id='d')])[0],200)
        # Reproduce data from versions that did not materialize inherited writings.
        with server.connect(audit=False) as db:
            body=json.loads(db.execute('SELECT body FROM lexemes_documents WHERE id=?',(x['id'],)).fetchone()[0])
            body['word_structure']['analyses'][0]['components'][0]['writings']=[]
            body['word_structure']['analyses'][1]['components'][0]['writings']=[dict(type_id=t['id'],text='局部')]
            source_fixtures.replace(db,'lexemes',x['id'],json.dumps(body))
        before=self.api('entries')['items']
        repaired=self.api('morpheme-sync-writings',{});self.assertEqual((repaired['lexemes'],repaired['components']),(1,1))
        self.assertEqual(self.api('undo-state')['undo']['label'],'同步语素书写形式')
        self.assertEqual(self.undo()[0],200)
        self.assertEqual(self.api('lexeme?id='+x['id'])['body']['word_structure']['analyses'][0]['components'][0]['writings'],[])
        self.assertEqual(self.undo('redo')[0],200)
        current=self.api('morpheme?id='+m['id']);current['body']['writings'][0]['text']='新家';self.api('morpheme-save',current)
        a,b=self.api('lexeme?id='+x['id'])['body']['word_structure']['analyses']
        self.assertEqual(a['components'][0]['writings'][0]['text'],'新家')
        self.assertEqual(b['components'][0]['writings'][0]['text'],'局部')
        self.assertEqual(self.api('entries')['items'],before)
        self.assertEqual(self.api('morpheme-sync-writings',{})['components'],0)

    def test_complete_reading_sizes_preserve_whole_homophone_groups(self):
        with server.connect(audit=False) as db:
            for i in range(57):
                for n in range(2):source_fixtures.seed(db,'morphemes',('id', 'language_id', 'form', 'number', 'body', 'revision'),(f'{i}-{n}', 'ordos', f'form{i}-{n}', 1, json.dumps(dict(readings=[f'r{i:02}'])), 1))
        for size in (10,20,50,'all'):
            data=self.api('homophones?language=ordos&view=reading&page_size='+str(size))
            self.assertEqual(len(data['groups']),57 if size=='all' else size)
            self.assertTrue(all(len(g['items'])==2 for g in data['groups']))
            last=self.api('homophones?language=ordos&view=reading&page_size='+str(size)+'&page=999')
            self.assertEqual(last['page'],last['pages'])
        for bad in ('0','40','100','bad'):
            self.assertEqual(self.call('/api/homophones?view=reading&page_size='+bad)[0],400)


if __name__=='__main__':unittest.main()
