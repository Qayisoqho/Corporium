"""Local media test server; never opens a corpus database."""
import json, mimetypes, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/media-lab'
FILES=sorted(p for p in (ROOT/'test_media').iterdir() if p.is_file())

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        if self.path not in ('/results','/proxy-results'): self.send_error(404); return
        data=self.rfile.read(min(int(self.headers.get('Content-Length',0)),1000000))
        parsed=json.loads(data)
        (OUT/('proxy-playback-results.json' if self.path=='/proxy-results' else 'playback-results.json')).write_text(json.dumps(parsed,ensure_ascii=False,indent=2),encoding='utf-8')
        self.send_response(204); self.end_headers()
    def do_GET(self):
        route=urlparse(self.path).path
        if route=='/': path=ROOT/'tools/media_lab.html'
        elif route=='/inventory.json': path=OUT/'inventory.json'
        elif route=='/proxy-inventory.json': path=OUT/'proxy-inventory.json'
        elif re.fullmatch(r'/proxy/\d+',route): path=OUT/f'proxy-{int(route.rsplit("/",1)[1])}.mp4'
        elif re.fullmatch(r'/media/\d+',route):
            index=int(route.rsplit('/',1)[1])
            if index>=len(FILES): self.send_error(404); return
            path=FILES[index]
        elif re.fullmatch(r'/\d+-(wave|spectrum)\.json',route): path=OUT/route[1:]
        else: self.send_error(404); return
        if not path.exists(): self.send_error(404); return
        size=path.stat().st_size; first=0; last=size-1
        byte_range=self.headers.get('Range')
        if byte_range:
            match=re.fullmatch(r'bytes=(\d+)-(\d*)',byte_range)
            if not match: self.send_error(416); return
            first=int(match[1]); last=min(int(match[2]) if match[2] else last,last)
            if first>last: self.send_error(416); return
        self.send_response(206 if byte_range else 200)
        self.send_header('Content-Type',mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
        self.send_header('Accept-Ranges','bytes')
        self.send_header('Content-Length',str(last-first+1))
        if byte_range: self.send_header('Content-Range',f'bytes {first}-{last}/{size}')
        self.end_headers()
        try:
            with path.open('rb') as source:
                source.seek(first); remaining=last-first+1
                while remaining:
                    block=source.read(min(262144,remaining))
                    if not block: break
                    self.wfile.write(block); remaining-=len(block)
        except (ConnectionAbortedError,ConnectionResetError,BrokenPipeError): pass

if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    print('Media lab: http://127.0.0.1:8772 (no database)',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8772),Handler).serve_forever()
