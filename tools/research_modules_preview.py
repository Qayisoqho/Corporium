"""Only serve a disposable synthetic copy; never initialize the formal project."""

# Shared test baselines: restore only referenced retired inputs, as independent copies.
import pathlib as _fixture_pathlib, sys as _fixture_sys
_fixture_root=next(p for p in _fixture_pathlib.Path(__file__).resolve().parents if (p/'tools/test_materials.py').is_file())
_fixture_sys.path.insert(0,str(_fixture_root/'tools'))
from test_materials import enable_legacy as _enable_legacy_materials
_enable_legacy_materials(__file__)

import os,sys,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
os.environ['TEMP']=os.environ['TMP']=str(ROOT/'build/q');sys.path.insert(0,str(ROOT))
from corporium import server
LAB=ROOT/'build/modules-scale-20261021'
server.DB=LAB/'ui.sqlite3'
assert server.DB.resolve().parent==LAB.resolve()
if not server.DB.exists():shutil.copyfile(LAB/'baseline.sqlite3',server.DB)
class Handler(server.Handler):
    def log_message(self,*args):pass
    def send(self,data,code=200,mime='application/json'):
        if self.path=='/' and isinstance(data,bytes):data=data.replace(b'</body>',b'<script src="/perf-monitor.js"></script></body>')
        return super().send(data,code,mime)
    def do_GET(self):
        if self.path=='/perf-monitor.js':return self.send((ROOT/'tools/perf-monitor.js').read_bytes(),mime='text/javascript')
        return super().do_GET()
print('Synthetic modules preview on 8792',flush=True)
server.ThreadingHTTPServer(('127.0.0.1',8792),Handler).serve_forever()
