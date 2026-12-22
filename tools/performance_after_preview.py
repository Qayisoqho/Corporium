"""Serve ONLY a build/ performance database; production startup untouched."""
import sys,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));os.environ['TEMP']=os.environ['TMP']=str(ROOT/'build/performance-temp')
from corporium import server
server.DB=ROOT/'build/performance-after-20261016/synthetic-50000.sqlite3'
assert server.DB.is_file() and server.DB.is_relative_to(ROOT/'build')
server.init()
class Handler(server.Handler):
 def send(self,data,code=200,mime='application/json'):
  if self.path=='/' and isinstance(data,bytes):data=data.replace(b'</body>',b'<script src="/perf-monitor.js"></script></body>')
  return super().send(data,code,mime)
 def do_GET(self):
  if self.path=='/perf-monitor.js':return self.send((ROOT/'tools/perf-monitor.js').read_bytes(),mime='text/javascript')
  if self.path.startswith('/performance-report/'):
   name=self.path.removeprefix('/performance-report/') or 'REPORT.html'
   if name in {'REPORT.html','results.json','followups.json','media-results.json','dictionary-profile.txt','audit-profile.txt','timeline-join-plan.json','http-concurrency.json'}:
    return self.send((ROOT/'build/performance-after-20261016'/name).read_bytes(),mime='text/html; charset=utf-8' if name.endswith('.html') else 'text/plain; charset=utf-8')
  return super().do_GET()
print('Performance preview 8791, 50000 synthetic sentences, linked media only',flush=True)
server.ThreadingHTTPServer(('127.0.0.1',8791),Handler).serve_forever()
