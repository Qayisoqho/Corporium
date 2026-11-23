"""Sequential isolated timings; do not overlap this run with other benchmark work."""
import json
import benchmark_research_modules as lab
rows=json.loads((lab.OUT/'before-results.json').read_text(encoding='utf-8'))
done={r['operation'] for r in rows if r['status']=='ok'}
lab.run('before',[op for op in lab.READS+lab.WRITES if op not in done],old=True)
lab.run('after',lab.READS+lab.WRITES)
