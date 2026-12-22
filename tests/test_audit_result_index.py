import unittest
import sqlite3
from contextlib import closing
from corporium import audit_result_index
from corporium import grammar

class AuditResultIndexTests(unittest.TestCase):
    def test_every_page_filter_and_usage_identity_matches_full_classifier(self):
        data=dict(tags=[],unknown=[],ignored=[],counts={'unknown':64},sentences=8,issues=[])
        for n in range(64):
            data['issues'].append(dict(kind='corpus' if n%2 else 'independent',id=str(n//4),
                language_id='ordos' if n%3 else 'other',issue='unknown' if n%3 else 'usage',
                token='NOM' if n%4 else 'GEN',message='Straße 例',form='a',gloss='N',title='T'))
        indexed=audit_result_index.create(data)
        self.assertIsNotNone(indexed)
        with closing(sqlite3.connect(':memory:')) as db:
            for issue in ('all','unknown','usage'):
                for query in ('','STRASSE','例','missing'):
                    for extra in ({},{'candidate':'NOM'},{'candidate':'NOM','candidate_language':'ordos'}):
                        for page in (1,2,999):
                            request=dict(issue=issue,q=query,page=page,**extra)
                            self.assertEqual(grammar.audit_page(db,request,indexed),grammar.audit_page(db,request,data))
