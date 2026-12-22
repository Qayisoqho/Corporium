"""Additional review pages use the preview's presentation contract."""
import copy
import unittest
from corporium import ui_localization

class AutoPreviewLocalizationTests(unittest.TestCase):
    def test_english_following_page_translates_only_system_reason(self):
        item=dict(match_reason='词形一致；简短释义「PAGE」 完整匹配',
                  title='词形一致',form='词形一致',gloss='词形一致',definition='词形一致')
        original=copy.deepcopy(item)
        expected=ui_localization.present(dict(matches=[item]),'/api/lexeme-auto-preview','en')['matches'][0]
        actual=ui_localization.present(dict(items=[item],total=110,next_offset=110),'/api/lexeme-auto-page','en')
        self.assertEqual(actual['items'],[expected])
        self.assertNotEqual(actual['items'][0]['match_reason'],item['match_reason'])
        for field in ('title','form','gloss','definition'):self.assertEqual(actual['items'][0][field],item[field])
        self.assertEqual(item,original)

    def test_chinese_page_and_stale_error_keep_original_presentation_rules(self):
        data=dict(items=[dict(match_reason='词形一致')],total=110,next_offset=110)
        self.assertEqual(ui_localization.present(data,'/api/lexeme-auto-page','zh-CN'),data)
        error=dict(error='匹配结果已变化，请重新预览后关联')
        self.assertEqual(ui_localization.present(error,'/api/lexeme-auto-page','en')['error'],
                         ui_localization.message(error['error'],'en'))
