"""Render measured results without modifying application data."""
import html,json
from pathlib import Path
LAB=Path(__file__).resolve().parents[1]/'build/modules-scale-20261021'
def read(name,default=None):
    p=LAB/name
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default
before={r['operation']:r for r in read('before-results.json',[])};after={r['operation']:r for r in read('after-results.json',[])}
names=dict(timeline_list='时间轴列表',timeline_window='时间轴当前窗口',timeline_seek='跳至远处窗口',timeline_complete='全部 30,000 区间',timeline_pending='待对齐文本句',timeline_independent='待对齐独立句',timeline_create='创建时间轴＋撤销',timeline_rename='改名＋撤销',timeline_track='创建轨道＋撤销',timeline_interval='修改父区间＋撤销',timeline_child='修改子区间＋撤销',timeline_delete_parent='删除父子区间＋撤销',timeline_split_merge='拆分、合并＋两次撤销',timeline_duplicate='复制 30,000 区间＋撤销',timeline_delete='删除时间轴＋撤销',analysis_fields='检索字段目录',analysis_records='分析记录列表',analysis_page='命中结果第 200 页',analysis_frequency='标签分布页',analysis_left='11,000 命中按左语境排序',analysis_right='11,000 命中按右语境排序',analysis_group_page='300 例证分组第 8 页',analysis_form='全范围词形分析',analysis_combined='语素＋标签组合分析',analysis_scope='单篇 500 句分析',analysis_all='空条件 121,000 命中',analysis_counts='121,000 词次统计',analysis_snapshot='保存 11,000 句固定快照',analysis_export='导出 11,000 句分析',analysis_saved='收藏创建、改名、删除',analysis_group='分组及例证创建、改注、删除',tags_list='1,005 标签定义列表',tags_audit='全库重新检查',tags_page='重新检查并返回第 20 页',tags_filter='重新检查并筛选',tags_usage='11,000 条标签用例',tags_browse='检查→翻页→筛选（复用流程）',tag_create='创建标签＋撤销',tag_edit='改解释／别名＋撤销',tag_delete='删除定义＋撤销',annotation_save='修改附加标注＋撤销',text_replace='500 句 gloss 替换预览、应用＋撤销')
names.update(tag_edit_existing='只改已有标签定义＋撤销',analysis_frozen='创建快照→打开→按左语境排序（仅后测）')
def esc(v):return html.escape(str(v))
def timing(r):
    if r is None:return '—'
    if r.get('status')!='ok':return esc(r.get('status'))
    return ' / '.join(f'{n:.3f}' for n in r['seconds'])
def memory(r):return f"{r['peak_bytes']/1048576:.1f}" if r and r.get('status')=='ok' else '—'
rows=''.join('<tr><td>'+esc(names.get(k,k))+f'</td><td>{timing(before.get(k))}</td><td>{timing(after.get(k))}</td><td>{memory(before.get(k))} → {memory(after.get(k))}</td></tr>' for k in dict.fromkeys([*before,*after]))
browse=after.get('tags_browse',{}).get('steps',[])
reuse='、'.join(f'{s["seconds"]:.3f}' for s in browse)
equivalence=read('equivalence-after.json',{});equivalence_before=read('equivalence-before.json',{})
checks=''.join(f'<li>{esc(k)}：'+('旧／新结果散列相同' if v==equivalence_before.get(k) else '未通过')+'</li>' for k,v in equivalence.items())
ui=read('ui-observations.json',{})
integrity=read('integrity-final.json',{})
page=f'''<!doctype html><meta charset="utf-8"><title>Corporium 时间轴、语料分析与标签：规模验证</title>
<style>body{{max-width:1120px;margin:40px auto;padding:0 24px;font:16px/1.65 system-ui;color:#243344;background:#f7f9fc}}h1,h2{{line-height:1.3}}table{{border-collapse:collapse;width:100%;background:white}}th,td{{padding:9px 12px;border:1px solid #dce3ec;text-align:left}}th{{background:#eaf0f7}}td:nth-child(n+2){{font-variant-numeric:tabular-nums}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:white;padding:16px}}small{{color:#526174}}a{{color:#185fa1}}</style>
<h1>Corporium 时间轴、语料分析与标签：规模验证</h1><p>2026-10-21 至 22 · 源码优化 · 隔离合成资料。没有对正式库试写或迁移，没有重新构建安装包。</p>
<h2>规模与方法</h2><p>10,000 条文本句＋1,000 条独立句；262,000 个稳定单位、120,000 个词典关联、30,000 个附加标注单元格；30,000 个父子区间、41 条轨道、200 位合成发言人；1,005 个语法标签、300 条研究分组例证。使用新生成的 84 分钟静音媒体。主要词形重复度较高，不能外推到所有词形均不同的真实项目。</p>
<p>每种操作从同一不可变 SQLite 基线复制到隔离工作库，在独立进程中调用真实服务入口，计入 JSON 序列化。旧源码在修改前单独保存。普通读取执行两次，超过 45 秒仅一次；写流程一次，列出的“＋撤销”时间包括撤销。表中“首轮 / 次轮”直接保留样本，首次与复用不混成一个平均值。进程工作集每 0.2 秒采样，可能漏过极短峰值。非随机顺序的小样本测量，不能将毫秒级差异解释为稳定改善。</p>
<p>后台任务、轮询、浏览器渲染与原生壳开销不在下表的后端计时中；界面另验。诊断性能剖析与中间版本不作为最终前后比较。完整 JSON 导出会物化全部例证，仍有明显的时间与内存成本。</p>
<h2>保留行为的算法调整</h2><ul><li>时间轴保存只验证受影响的时间轴依赖，混合修改仍验证词典引用；显示只读取所需的 IPA、翻译与语言。</li><li>分析按最多 400 句读取单位和关联，把文本范围提前下推。语境排序读取原词形排序，随后只渲染当前 30 条结果，固定快照仍使用保存时的内容。</li><li>快照逐条生成、压缩并释放例证，保留 JSON／zlib／base64 格式、全部标注、配色和归属。固定快照保存接入可取消事务，取消或失败保留表单草稿。</li><li>检查复用有界的词形、标签分词与关联目标；标签用例仅准备当前 20 句完整显示。翻页／筛选可复用至多 32 MiB、4 个检查结果，重新检查按钮仍强制执行。</li><li>复用同时核对来源版本、文件身份与时间、WAL 和独立只读连接的数据版本；观察发生在首个来源读取前，读取后再次核对。写入、撤销、直接 SQL 提交、并发旧快照、预览写后回滚均不复用不可靠结果。</li></ul>
<h2>最终前后对照</h2><p>耗时单位：秒；内存单位：MiB。标签“重新检查”行是强制重扫；复用流程的逐步耗时见后文。</p><table><thead><tr><th>操作／流程</th><th>优化前（首轮 / 次轮）</th><th>优化后（首轮 / 次轮）</th><th>进程峰值内存：前 → 后</th></tr></thead><tbody>{rows}</tbody></table>
<h2>标签连续浏览</h2><p>复用流程依次“首次检查、第 20 页、筛选”，然后重复这三步。最终记录的各步耗时（秒）：{reuse or '尚未记录'}。切换来源、语言、小写候选选项、所选标签，或资料改变后首次进入该检查范围，仍需要计算。超出复用容量的巨大结果直接重算。</p>
<h2>一致性、取消与回归</h2><p>对相同基线比较实际命中（含顺序／身份／维度）、组合与独立句分析、检查结果和用例、例证全部显示字段、时间轴窗口与词句统计。比较值先统一 JSON 键顺序，保留所有数组顺序。</p><ul>{checks or '<li>尚未记录最终比较。</li>'}</ul>
<p>撤销后内容验证：{len(integrity.get('tables',{}))} 类核心表，忽略应前进的 revision，按既有退役状态兼容规则比较正文；引用检查：{esc(integrity.get('full_reference_checks','待验证'))}；数据库完整性：{esc(integrity.get('integrity','待验证'))}；不可变基线散列未变：{esc(integrity.get('baseline_unchanged','待验证'))}。<a href="integrity-final.json">完整核对结果</a>。</p>
<p>回归日志：<a href="python-final.log">最终后端专项</a>、<a href="node-final.log">前端测试</a>。新增测试覆盖快照格式、分批配色、只渲染当前页、固定快照不读取新语境、检查复用与外部提交竞争、撤销失效、取消清理、快照部分生成后取消与重试，以及时间轴边界／混合非法引用。</p>
<p>额外补测：旧格式大快照打开约 6.8 秒、按左语境排序约 6.8 秒，进程峰值约 1.2 GB；读取时仍会整体解压全部例证，本轮没有解决。只改已有标签的解释／别名等属性、ID 和所属语言不变时，仅验证标签定义；新增类别／定义、删除或混合修改继续完整校验。本轮将这类普通定义修改与撤销由约 7.6 秒降至约 0.27 秒；带新类别的修改仍约 7 秒。</p>
<h2>实际界面观察</h2><p>最终 163 项后端专项及 263 项前端回归通过。<a href="ui-performance-raw.json">原始浏览器观察</a>。前后窗口的动作不完全相同，不计算界面帧率提升百分比；仍有超过 50 毫秒的主线程任务。</p><pre>{esc(json.dumps(ui,ensure_ascii=False,indent=2)) if ui else '待填写实际内置浏览器观察；不等同于原生桌面验收。'}</pre><p>万句命中与当前页语境：</p><img src="ui-analysis.png" style="max-width:100%;border:1px solid #dce3ec" alt="万句分析结果和左语境排序"><p>取消大快照后保留的名称、备注和可重试表单：</p><img src="ui-cancelled-draft.png" style="max-width:100%;border:1px solid #dce3ec" alt="取消后保留快照草稿">
<h2>证据与限制</h2><p><a href="before-results.json">优化前原始计时</a> · <a href="after-results.json">优化后原始计时</a> · <a href="fixture.json">数据规模</a> · <a href="baseline-hash.json">基线散列</a> · <a href="equivalence-after.json">结果一致性散列</a>。目录中的 first、second、profile、python-first 等记录属于中间实验或夹具修正，不代表最终通过。首次全库检查、全部词次分析、整批快照和完整导出仍是需要等待的任务；本次未宣称所有操作即时或原生界面无卡顿。</p>'''
(LAB/'REPORT.html').write_text(page,encoding='utf-8')
print(LAB/'REPORT.html')
