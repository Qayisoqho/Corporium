"""Disposable browser QA server; never opens the production corpus database."""
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from corporium import server

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='corpus-language-qa-') as temp:
        server.DB=Path(temp)/'qa.sqlite3'
        server.init()
        server.import_text('QA text','test','#pass([ipa], (([word],[GEN]),), [translation])')
        print('Local: http://localhost:8766',flush=True)
        server.ThreadingHTTPServer(('127.0.0.1',8766),server.Handler).serve_forever()
