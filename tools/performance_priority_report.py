import json,html,hashlib
from pathlib import Path
root=Path(__file__).resolve().parents[1];out=root/'build/performance-after-20261016';base=root/'build/performance-20261016'
before={(r['n'],r['operation']):r for r in json.loads((base/'results.json').read_text(encoding='utf8'))};after=json.loads((out/'results.json').read_text(encoding='utf8'))
names=dict(dictionary='词典全字段搜索',timeline='时间轴 60 秒窗口',timeline_seek='时间轴远处窗口',timeline_complete='完整时间轴',auto_match='批量自动匹配预览')
def seconds(r):
 if r.get('status')=='resource_limit':return '触及 1536 MiB 保护'
 if r.get('status')=='timeout':return '超过 120 秒'
 return f"{r['first_s']:.3f} 秒" if 'first_s' in r else r.get('status','—')
def peak(r):return f"{r['peak_mib']:.1f}" if 'peak_mib' in r else '—'
rows=[]
for r in after:
 b=before[(r['n'],r['operation'])];rows.append(f"<tr><td>{r['n']:,}</td><td>{names[r['operation']]}</td><td>{seconds(b)}</td><td>{seconds(r)}</td><td>{peak(b)} → {peak(r)}</td></tr>")
checks=json.loads((out/'equivalence.json').read_text())
body='''<!doctype html><html lang="zh"><meta charset="utf-8"><title>Corporium 第一轮性能优化复测</title><style>body{font:16px/1.65 system-ui,sans-serif;color:#183047;background:#f0f3f7;margin:0}main{max-width:1100px;margin:32px auto;padding:32px;background:white;border-radius:12px}h1{font-size:28px}h2{font-size:21px}table{width:100%;border-collapse:collapse}th,td{padding:9px 12px;border-bottom:1px solid #d7e0e8;text-align:left}th{background:#e9f1fa}aside{padding:16px;background:#fff5dc}a{color:#185f9c}</style><main><h1>Corporium：第一轮性能优化复测</h1><p>2026-10-16 · 原有 1,000 / 10,000 / 50,000 句合成数据 · 未重生成测试数据</p><h2>同负载前后对比</h2><p>下表为每个独立进程的首次请求耗时及整个进程峰值 RSS（MiB）。每项最多追加两次重复；首次超过 30 秒不重复。原始采样详见 results.json。</p><table><thead><tr><th>句数</th><th>操作</th><th>优化前</th><th>优化后</th><th>峰值内存 MiB</th></tr></thead><tbody>'''+''.join(rows)+'''</tbody></table><h2>本轮改动</h2><ul><li>词典搜索：每句例证只展开一次、共享给关联词条，去除重复搜索值；不重复生成字段说明；匹配时按需规范化，不再一次性建立规范化字符串列表；附加标注只读取搜索需要的内容。</li><li>时间轴：独立例句关联改为主键查询，避免每个区间扫描整张独立例句表。</li><li>批量自动匹配：逐句读取词格，复用句子解析，句内判断重复语素；逐块计算确认令牌，避免完整 JSON 字符串的额外副本。</li></ul><h2>结果与数据保护</h2><p>对原实现和新实现执行同库比较：所有搜索字段值及目录一致；自动匹配包含密集匹配场景的候选、顺序、确认令牌一致；时间轴窗口和完整响应一致。81 项相关 Python 回归测试全部通过，覆盖跨语言、语法特征、既有语素关联、陈旧提交拒绝和撤销重做。</p><p>测试使用原始基准生成的 SQLite 备份副本，未使用已被补充协作测试更改的原库。未写入正式 data/corpus.sqlite3；媒体仍链接 test_media，没有复制任何音视频，没有新增搜索磁盘缓存，也没有修改数据库结构。</p><p>五万句跨模块编辑→词典/语法调查/时间轴查询→撤销成功（12.70 秒）；120 处批量替换→撤销成功（15.15 秒）。</p><h2>测量边界</h2><p>计时方法保持不变：真实 Handler 路径，包含 JSON 序列化，不包含网络传输与浏览器渲染；操作系统磁盘缓存未清空。终版结果串行采样；不从 1–3 个样本推导 P95。五万句含 131 万 corpus_units，批量预览原基准没有匹配候选，内存数字不代表“产生数百万候选”的情况；密集匹配另做结果等价验证。</p><aside>仍需继续优化：五万句全字段搜索及全量自动匹配仍有明显等待。语言 JSON 导出、完整 JSON 备份、统计/标注检查不属于本轮已修复范围；之前发现的导出内存上限问题仍存在，不能把自动匹配的改善当作全部批量功能已解决。</aside><p>源码已更新；未重新打包 Windows 安装包。</p></main></html>'''
(out/'REPORT.html').write_text(body,encoding='utf8')
(out/'optimized-source-hashes.json').write_text(json.dumps({name:hashlib.sha256((root/'corporium'/name).read_bytes()).hexdigest() for name in ('dictionary_search.py','lexicon.py','timeline.py')},indent=2),encoding='utf8')
print('REPORT generated')
