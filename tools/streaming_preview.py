from pathlib import Path
import sys,os
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ['TEMP']=os.environ['TMP']=str(ROOT/'build/performance-temp')
from corporium import server
server.DB=ROOT/'build/performance-after-20261016/synthetic-50000.sqlite3'
assert server.DB.is_file() and server.DB.is_relative_to(ROOT/'build')
print('Isolated streaming preview 8792',flush=True)
server.ThreadingHTTPServer(('127.0.0.1',8792),server.Handler).serve_forever()
