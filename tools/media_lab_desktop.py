"""Exercise the same WebView2 engine used by Corporium, without opening a project."""
import sys, threading, time
from pathlib import Path
import webview

ROOT=Path(__file__).resolve().parents[1]
window=webview.create_window('Corporium · 媒体技术验证', 'http://127.0.0.1:8772/'+('?proxy' if '--proxy' in sys.argv else '?sample=1'),width=1250,height=900,
    background_color='#f7f3e9',text_select=True)
def test():
    for _ in range(120):
        time.sleep(.5)
        try:
            if window.evaluate_js('Boolean(window.labReady)'): break
        except Exception: pass
    if '--auto' in sys.argv:
        window.evaluate_js('runBatch(); true')
        for _ in range(600):
            time.sleep(1)
            if window.evaluate_js('Boolean(window.batchDone)'):
                print('Desktop media playback tests completed.',flush=True)
                break
webview.start(test,gui='edgechromium',private_mode=True,storage_path=str(ROOT/'build/media-lab/webview'))
