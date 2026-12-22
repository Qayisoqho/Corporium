"""Complete frozen review categories, cursor ordering and hidden selections."""
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from unittest.mock import patch
from contextlib import closing
import sqlite3,unittest

from corporium import auto_persistent, auto_preview_store, auto_review_pages
from corporium import lexicon, server
import test_sentence_dictionary as fixture


class ReviewPageRelationTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.path=Path(self.temp.name)/'review.sqlite3'
        with closing(sqlite3.connect(self.path)) as db,db:
            db.row_factory=sqlite3.Row;auto_persistent.initialize(db)
            db.execute("INSERT INTO auto_state VALUES(1,1,'policy',1)")
            for i in range(12):
                db.execute('INSERT INTO auto_owners VALUES(?,?,?,?,?,?,1,NULL)',('corpus' if i<6 else 'independent',str(i),'t'+str(i%3),i+1,'Title'+str(i),0))
            builder=auto_persistent.Builder(db)
            for category in auto_review_pages.CATEGORIES:
                for i in range(231):
                    owner=str(i%12);kind='corpus' if i%12<6 else 'independent';n=builder.count
                    row=dict(entry_id=owner,unit_id='u'+str(i),form='f'+str(i),gloss='G',owner_kind=kind,
                             candidate_id='c'+str(i),default_selected=True,match_reason='词形一致',word=i,reason='词形一致')
                    builder.append(row);db.execute('INSERT INTO auto_sort VALUES(?,?,?,?,?,?,1,NULL)',(n,category,3 if category!='matches' and i%3==0 else 0,kind,owner,i))
            builder.flush()
        self.rows=auto_persistent.PersistentMatches(self.path,1)
        self.plan=dict(token='sqlite-review-test-cursor',matches=self.rows,
            **{name:auto_review_pages.Category(self.rows,name) for name in auto_review_pages.CATEGORIES[1:]})
    def tearDown(self):self.temp.cleanup()
    def test_every_category_has_exact_totals_and_cursor_pages_keep_public_order(self):
        public=auto_review_pages.public(self.plan)
        self.assertEqual(public['match_count'],231);self.assertEqual(len(public['suggestions_selection']),231)
        for name in auto_review_pages.CATEGORIES:
            expected=list(self.plan[name]);actual=[];cursor=None;offset=0
            while True:
                page=auto_review_pages.page(self.plan,name,offset,cursor);actual.extend(page['items']);offset=page['next_offset'];cursor=page['next_cursor']
                self.assertEqual(page['total'],231)
                if cursor is None:break
            self.assertEqual(actual,expected,name)
            self.assertEqual(auto_review_pages.page(self.plan,name,200)['items'],expected[200:])
        cursor=auto_review_pages.page(self.plan,'matches')['next_cursor']
        with self.assertRaises(ValueError):auto_review_pages.page(self.plan,'suggestions',100,cursor)
        with self.assertRaises(ValueError):auto_review_pages.decode('another-token','matches',cursor)
    def test_old_generation_uses_old_order_and_reclaimed_cursor_rejects(self):
        old=list(self.rows);cursor=auto_review_pages.page(self.plan,'matches')['next_cursor']
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("UPDATE auto_owners SET finish=2 WHERE id='0'")
            db.execute("INSERT INTO auto_owners SELECT kind,id,text_sort,999,title,linked,2,NULL FROM auto_owners WHERE id='0' AND start=1")
            db.execute('UPDATE auto_state SET generation=2')
        self.assertEqual(auto_review_pages.page(self.plan,'matches',100,cursor)['items'],old[100:200])
        with closing(sqlite3.connect(self.path)) as db,db:db.execute('UPDATE auto_retention SET floor=2')
        with self.assertRaises(ValueError):auto_review_pages.page(self.plan,'matches',100,cursor)

    def test_one_long_owner_seeks_its_sequence_instead_of_scanning_its_prefix(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("UPDATE auto_sort SET kind='corpus',owner='0' WHERE category='matches'")
            db.execute("UPDATE match_rows SET entry_id='0',owner_kind='corpus' WHERE n IN (SELECT n FROM auto_sort WHERE category='matches')")
        expected=list(self.rows);first=auto_review_pages.page(self.plan,'matches')
        second=auto_review_pages.page(self.plan,'matches',100,first['next_cursor'])
        self.assertEqual(second['items'],expected[100:200])
        from corporium import auto_review_seek
        class Capture:
            def execute(self,sql,args):self.sql=sql;self.args=args
        capture=Capture();key=auto_review_pages.decode(self.plan['token'],'matches',first['next_cursor'])
        auto_review_seek.rows(capture,key,100)
        with self.rows.connection() as db:plans=[r[3] for r in db.execute('EXPLAIN QUERY PLAN '+capture.sql,capture.args)]
        self.assertTrue(any('sequence>?' in row for row in plans),plans)


class ReviewPageAPITests(unittest.TestCase):
    for name in ('setUp','tearDown','call','api','source','detail','entry','undo'):
        locals()[name]=getattr(fixture.SentenceDictionaryTests,name)
    def test_candidates_include_hidden_default_selection_and_apply_all_then_undo(self):
        self.entry('-a','A');source=self.source('corpus',[('a','A')]*205)
        with server.connect(audit=False) as db:expected=lexicon.auto_link_plan(db,'ordos',_persistent=False)['suggestions']
        plan=self.api('lexeme-auto-preview?language=ordos&reuse_preview=1')
        self.assertEqual(plan['suggestions_count'],205);self.assertEqual(len(plan['suggestions']),100)
        self.assertEqual(len(plan['suggestions_selection']),205)
        self.assertTrue(plan['token'].startswith(auto_preview_store.PREFIX))
        from corporium import derived_state
        with server.connect(audit=False) as db:
            saved=auto_preview_store.lookup(db,'ordos',plan['token'])[0]
            backing=saved['matches'].path
            for i in range(10):
                with derived_state.store(db,'review-page-retention-'+str(i)) as (cache,_):
                    cache.execute('CREATE TABLE fixture(id INTEGER PRIMARY KEY)')
            self.assertTrue(backing.exists(),'live candidate categories lost their backing during cache trimming')
        actual=list(plan['suggestions']);cursor=plan['suggestions_cursor']
        while cursor:
            page=self.api('lexeme-auto-page?'+urlencode(dict(language='ordos',token=plan['token'],category='suggestions',offset=len(actual),after=cursor)))
            actual.extend(page['items']);cursor=page['next_cursor']
        self.assertEqual(actual,expected)
        selected=[r['candidate_id'] for r in plan['suggestions_selection'] if r.get('default_selected')]
        self.assertEqual(len(selected),205)
        result=self.api('lexeme-auto-link',dict(token=plan['token'],reuse_preview=True,mode='candidates',selected=selected))
        self.assertEqual(result['count'],205);self.undo()
        with server.connect(audit=False) as db:self.assertFalse(db.execute('SELECT 1 FROM lexical_links LIMIT 1').fetchone())
        self.assertEqual(self.call('/api/lexeme-auto-page?'+urlencode(dict(language='ordos',token=plan['token'],category='suggestions')))[0],400)
