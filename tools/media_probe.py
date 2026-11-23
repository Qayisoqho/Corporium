"""Isolated, read-only media feasibility probe. Outputs only under build/media-lab."""
import json, time
from pathlib import Path
import av
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/media-lab'
OUT.mkdir(parents=True, exist_ok=True)

def probe(path, index):
    start = time.perf_counter()
    result = dict(id=index, name=path.name, size=path.stat().st_size, extension=path.suffix)
    with av.open(str(path)) as container:
        result['duration'] = (container.duration or 0) / av.time_base
        result['streams'] = [dict(type=s.type, codec=s.codec_context.name,
            rate=getattr(s.codec_context, 'sample_rate', None),
            width=getattr(s.codec_context, 'width', None),
            height=getattr(s.codec_context, 'height', None)) for s in container.streams if s.type in ('audio','video')]
    result['open_ms'] = round((time.perf_counter()-start)*1000, 2)
    result['seeks'] = []
    for kind in ('audio','video'):
        for fraction in (0, .5, .9):
            with av.open(str(path)) as container:
                streams = [s for s in container.streams if s.type == kind and not (s.disposition & av.stream.Disposition.attached_pic)]
                if not streams: break
                stream = streams[0]
                target = result['duration'] * fraction
                start = time.perf_counter()
                container.seek(int(target / stream.time_base), stream=stream)
                frame = None
                for frame in container.decode(stream):
                    if frame.time is not None and frame.time >= target: break
                result['seeks'].append(dict(type=kind,target=target,actual=frame.time if frame else None,
                    ms=round((time.perf_counter()-start)*1000,2)))
    if any(s['type']=='audio' for s in result['streams']):
        start = time.perf_counter()
        peaks=[]; samples=[]; total=0
        with av.open(str(path)) as container:
            resampler=av.AudioResampler(format='fltp',layout='mono',rate=16000)
            for frame in container.decode(audio=0):
                for converted in resampler.resample(frame):
                    data=converted.to_ndarray().ravel()
                    # Bounded-memory envelope: one min/max per decoded frame.
                    peaks.append([total/16000,float(data.min()),float(data.max())])
                    total+=len(data)
                    if total <= 16000*10: samples.append(data)
        result['waveform_seconds']=round(time.perf_counter()-start,3)
        result['decoded_audio_seconds']=total/16000
        (OUT/f'{index}-wave.json').write_text(json.dumps(peaks),encoding='utf-8')
        result['wave_bytes']=(OUT/f'{index}-wave.json').stat().st_size
        start=time.perf_counter()
        data=np.concatenate(samples) if samples else np.zeros(1024)
        windows=np.lib.stride_tricks.sliding_window_view(data,1024)[::160]
        spectrum=20*np.log10(np.maximum(np.abs(np.fft.rfft(windows*np.hanning(1024))),1e-6))
        pixels=np.clip((spectrum+60)/100*255,0,255).astype(np.uint8)
        # Portable graymap; HTML renders the same matrix to canvas.
        (OUT/f'{index}-spectrum.json').write_text(json.dumps(pixels.T[::-1].tolist()),encoding='utf-8')
        result['spectrum_seconds']=round(time.perf_counter()-start,3)
    return result

if __name__=='__main__':
    results=[]
    for i,path in enumerate(sorted(p for p in (ROOT/'test_media').iterdir() if p.is_file())):
        try: result=probe(path,i)
        except Exception as error: result=dict(id=i,name=path.name,extension=path.suffix,error=str(error))
        results.append(result)
        (OUT/'inventory.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({k:result.get(k) for k in ('id','extension','duration','waveform_seconds','error')}),flush=True)
