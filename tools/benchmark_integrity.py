"""Separate post-workload integrity validation (large fixture can exceed suite budget)."""
import sys,time,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from benchmark_modules import ROOT,dump
from corporium import server, lexicon, grammar_survey
out=ROOT/'build/performance-20261016';server.DB=out/'synthetic-50000.sqlite3'
rows=[]
with server.connect(audit=False) as db:
 for name,fn in [('sqlite_integrity',lambda:db.execute('PRAGMA integrity_check').fetchone()[0]),('lexical_references',lambda:lexicon.validate_links(db)),('survey_references',lambda:grammar_survey.validate(db))]:
  start=time.perf_counter();r=fn();assert name!='sqlite_integrity' or r=='ok'
  rows.append(dict(check=name,status='ok',seconds=time.perf_counter()-start));dump(out/'post-integrity.json',rows);print(rows[-1],flush=True)
