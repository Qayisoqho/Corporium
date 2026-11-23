"""Render collected measurements, without turning incomplete operations into passes."""
import json,html
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];out=ROOT/'build/performance-20261016'
def read(name,default=None):
 p=out/name
 return json.loads(p.read_text(encoding='utf8')) if p.exists() else default
def esc(x):return html.escape(str(x))
def table(headers,rows):return '<table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(x)+'</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table>'
labels=dict(home='首页汇总',texts='文本列表',entries='语料第一页（20句）',deep_page='语料末页',search='语料标注检索 GEN',dictionary='词典全字段检索 lemma42',dictionary_detail='单个词条',dictionary_evidence='词条例证',morphemes='语素检索',morpheme_detail='单个语素',homophones='同音语素表',phonology='音系配置读取',synonyms='同义关系读取',survey='调查提纲',survey_detail='调查条目与例证',library='引用例句池（文本＋独立）',grammar_audit='语法标注检查',classes='类管理（初始目录）',collaborators='合作者（初始目录）',timeline='时间轴60秒窗口',timeline_seek='时间轴远端60秒窗口',timeline_complete='完整时间轴',segmentation='单句形态分析',analysis='组合分析',counts='词句统计',auto_match='全语言自动关联预览',edit_check_undo='备注编辑→跨模块读取→撤销',replace_undo='120处翻译替换→撤销',typst_export='500句文本Typst导出',language_export='整语言JSON导出',backup='SQLite物理备份＋完整性检查',full_backup='应用完整JSON备份')
rows=read('results.json',[])
for n in (1000,10000,50000):
 r=read(f'{n}-full_backup.json')
 if r:rows.append({'status':'ok',**r})
index={(r['n'],r['operation']):r for r in rows}
def timing(r):
 if not r:return '未完成'
 if r.get('status')!='ok':return {'timeout':'超过120秒，终止','resource_limit':'达到1.5 GiB保护线，终止','error':'失败'}.get(r.get('status'),r.get('status'))
 return f"{r['first_s']:.3f} / "+(f"{r['warm_median_s']:.3f}" if r.get('warm_median_s') is not None else '—')
matrix=[]
for op,label in labels.items():
 matrix.append([label,*[timing(index.get((n,op))) for n in (1000,10000,50000)]])
fixtures=[read(f'fixture-{n}.json',{}) for n in (1000,10000,50000)]
counts=table(['数据项','1,000句档','10,000句档','50,000句档'],[[k,*[f.get('counts',{}).get(k,'—') for f in fixtures]] for k in fixtures[-1].get('counts',{})])
extras=''
for n in (1000,10000,50000):
 extras+=f'<h3>{n:,}句档</h3>'+table(['协作场景','状态','秒','结果'],[[r['operation'],r['status'],round(r['seconds'],3),json.dumps(r.get('result',r.get('error')),ensure_ascii=False)] for r in read(f'extra-{n}.json',[])])
media=read('media-results.json',[]);storage=read('media-storage.json',{})
media_table=table(['媒体','项目','秒/中位秒','P95秒','峰值内存MiB','状态'],[[r.get('file'),r.get('kind'),round(r.get('seconds',r.get('median_s',0)),4),round(r['p95_s'],4) if 'p95_s' in r else '—',round(r['peak_mib'],1) if 'peak_mib' in r else '—',r.get('state',r.get('error','ok'))] for r in media])
memory=table(['规模','项目','进程峰值MiB'],[[r['n'],labels.get(r['operation'],r['operation']),round(r.get('peak_mib',0),1)] for r in sorted(rows,key=lambda r:r.get('peak_mib',0),reverse=True)[:12]])
notes=(out/'findings.html').read_text(encoding='utf8') if (out/'findings.html').exists() else '<p>详细诊断待补。</p>'
ui=read('browser-summary.json',{});concurrency=read('http-concurrency.json',{})
page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>Corporium 大数据性能实测 · 2026-10-16</title><style>body{font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif;color:#193048;background:#f4f6f9;margin:0}main{max-width:1200px;margin:auto;background:white;padding:36px}h1,h2{color:#185b99}h2{margin-top:40px}table{border-collapse:collapse;width:100%;font-size:14px;margin:18px 0}th,td{border:1px solid #d5dce5;padding:8px;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{background:#eaf1f8}tr:nth-child(even){background:#fafbfd}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f6f9;padding:16px}a{color:#185b99}.note{border-left:4px solid #185b99;padding:12px 18px;background:#eef4fa}</style><main><h1>Corporium 大数据性能实测</h1><p>2026-10-16 · 当前源码 · Windows 11 / Ryzen 9 PRO 6950HS / Python 3.12.14</p>'''
page+='<h2>结论与优先级</h2>'+notes
page+='''<h2>测试边界与方法</h2><p class="note">全部写入位于 build/performance-20261016 的合成数据库。未改正式数据库、业务实现或安装包。音视频只链接 test_media 原文件，不复制，不生成视频代理。</p><p>每篇500句、每句12词格（末格标点），10%含环缀组合、10%含中缀；附加标注、词条例证、组分语素、同义关系、独立例句、调查引用、时间轴共享同一批材料。语料高度重复，不代表真实词汇多样性。主时间轴8轨、区间按4秒间隔分布；大档区间超出媒体时长是刻意的数据库压力，不是实际录音对齐。</p><p>基础接口通过真实 HTTP Handler 执行并序列化 JSON，包含 SQL 和业务逻辑，不含网络传输或浏览器渲染。每项独立新进程；第一次是应用冷启动状态，未清理操作系统磁盘缓存；随后最多2次热运行。超过30秒不再重复，写入和导出等仅1次。表中为“首次 / 热运行中位数”，不声称具有统计显著性。基础单项120秒截止，进程工作集1.5GiB保护线，触发即终止而非通过；这些是测试保护阈值，不是产品固有限制。RSS采样间隔250ms，可能略超保护线。</p><p>补充协作流程在同一进程顺序执行，秒数是整条流程耗时，内存峰值是累计进程峰值；不可与独立进程项机械比较。未控制系统后台负载、电源和温度。实际浏览器与4路HTTP读请求单独进行，不能据此承诺多用户服务容量。未进行数小时浸泡、故障注入、全量JSON恢复、视频代理转码、Windows桌面壳帧率或所有导出格式的穷举测试。</p>'''
page+='<h2>数据规模</h2>'+counts+'<h2>接口耗时（秒）</h2>'+table(['操作','1,000句','10,000句','50,000句'],matrix)+'<h2>内存重点</h2>'+memory
page+='<h2>跨模块协作与往返检查</h2>'+extras+'<h2>原始媒体与波形缓存</h2><pre>'+esc(json.dumps(storage,ensure_ascii=False,indent=2))+'</pre>'+media_table
page+='<h2>实际浏览器与并发读取</h2><p>'+esc(ui.get('context',''))+'</p><ul>'+''.join('<li>'+esc(v)+'</li>' for v in ui.get('verified',[]))+'</ul>'
page+=table(['浏览器请求','响应头耗时ms（各次样本）'],[[k,', '.join(str(v) for v in values)] for k,values in ui.get('request_header_ms',{}).items()])
page+=table(['短时窗口','采样秒数','RAF回调数','P95帧间隔ms','最大帧间隔ms'],[[k,round(v['elapsed']/1000,2),v['frames'],round(v['p95'],1),round(v['max'],1)] for k,v in ui.get('frame_observation',{}).items()])
page+='<p>'+esc(ui.get('caution',''))+'</p>'+table(['并发路数','请求数','错误数','总耗时s','中位请求耗时s','最大请求耗时s'],[[concurrency.get('clients'),concurrency.get('requests'),concurrency.get('errors'),round(concurrency.get('elapsed',0),3),round(concurrency.get('median_s',0),3),round(concurrency.get('max_s',0),3)]])
page+='<h2>最终完整性与存储</h2><p>'+esc(ui.get('suite_timeout_note',''))+'</p>'+table(['校验','结果','耗时s'],[[v['check'],v['status'],round(v['seconds'],3)] for v in ui.get('integrity',[])])
disk=read('disk-final.json',{});page+='<p>测试目录总量（含3档数据库与SQLite备份）：'+str(round(disk.get('total_bytes',0)/1073741824,2))+' GiB；检测到的音视频副本数量：'+str(len(disk.get('media_copies',[])))+'。媒体专项缓存1.71MiB；浏览器验证另生成少量波形缓存。只验证了本轮有限请求期间的缓存行为，不代表长期存储增长已得到证明。</p>'
page+='''<h2>复现与原始记录</h2><p>使用项目 .desktop-venv/Scripts/python.exe。新目录执行 <code>tools/benchmark_modules.py --output build/新的测试目录</code>。补充脚本 benchmark_collaboration.py、benchmark_media.py、benchmark_profiles.py 接受结果目录参数；协作脚本另接收句数。不要把正式数据库放进测试目录。preview、followups、http、report脚本固定为本次结果目录，复用前需修改常量。重复协作测试会增加隔离库的管理条目，严格复现应重新生成数据。</p><p><a href="results.json">基础原始结果</a> · <a href="followups.json">补充执行记录</a> · <a href="media-results.json">媒体明细</a> · <a href="dictionary-profile.txt">词典剖析</a> · <a href="audit-profile.txt">检查剖析</a> · <a href="timeline-join-plan.json">时间轴查询计划</a> · <a href="http-concurrency.json">HTTP并发记录</a></p></main></html>'''
(out/'REPORT.html').write_text(page,encoding='utf8');print(out/'REPORT.html')
