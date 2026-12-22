"""Disposable data for exercising the inline editor in a browser."""
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from corporium import server
from test_server import APITests

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='corporium-inline-') as directory:
        server.DB=Path(directory)/'preview.sqlite3';server.init();call=APITests().call
        call('/api/import',{'title':'编辑测试','content':'#pass([elǰige], (([elǰige-n],[驴-GEN]),([ger],[家])), [驴的家])'})
        x=call('/api/lexeme-save',{'headword':'elǰige','body':{}})[1]
        call('/api/example-save',{'body':{'ipa':'elǰige','translation':'驴','words':[{'form':'elǰige','gloss':'驴'}],'notes':'独立例句备注','targets':[{'lexeme_id':x['id']}]}})
        call('/api/layer-save',{'name':'词类','font':'Junicode','style':'small-caps'})
        print('http://localhost:8766/',flush=True)
        server.ThreadingHTTPServer(('127.0.0.1',8766),server.Handler).serve_forever()
