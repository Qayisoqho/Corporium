# 大库新建句子与词典条目保存性能优化（2026-12-03）

本轮针对大库场景下“新建语料句、新建独立例句、新建词条、新建语素从点击保存到界面稳定显示耗时数秒至数十秒”的问题实施全链路优化。权威 SQLite 存储结构、持久检索 V4 格式、研究数据与历史撤销语义保持不变，无数据库格式迁移或新增内部 JSON；正式研究库 `data/corpus.sqlite3` 全程未打开或修改。两份 Windows 源码（主源码与 `github/` 镜像）已逐字节同步，重启源码版即可生效；安装包、Mac 与远程仓库未变动。

## 根因定位

在 3.71 GB 隔离大库副本（60,000 正文句、51,000 独立例句、52,014 词条、6,000 语素、1,000 例句组）上拆解 4 类新建流程，确认主要耗时来自四类叠加瓶颈：

1. **后端写后全库重扫描（最重，可达 11–12 秒）**：
   - `save_validation.validate_structure()` 此前仅覆盖既有记录更新，新建 `entries`、`dictionary_examples`、`morphemes` 全部退回 `lexicon.validate_links(db)`，解码全库 5.8 万词典主体。
   - `example_groups.validate_changes()` 在每次新增未分组 `dictionary_examples` 时都会触发全表重建校验（约 92 ms）。
   - `morphology.options()`、`dictionary_targets.reference_state()` 与 `morpheme_registry.detail()` 查询或 `LEFT JOIN dictionary_targets` 视图时被 `OR` / 视图结构阻塞主键下推，触发全库视图展开。
   - `annotations.create_sentence()` 对语料句先写空句再读回再覆写（双写 + 双次 `get()`）。
2. **定位新记录所在页的重复全量扫描与解码（可达 1.6–52 秒）**：
   - 前端先请求一次带 `focus=` 的列表页取页码，丢弃返回列表，再请求第二次相同列表。
   - `dictionary_read.page()` 与 `morpheme_registry.listing()` 在单语言默认排序下未利用覆盖索引算排名，普通深页翻页还构建了多余的外层排序子查询；按添加时间排序（`@added-desc`/`@added-asc`）在原生库上逐行执行相关子查询。
   - 词典自定义字母排序、语义分类筛选及 `@classes`（`pos`/`semantic`）排序在 `lexicon._list_lexemes()` 中解码全部 5.2 万词条完整 JSON 主体，单次调用耗时高达 39–52 秒。
   - `example_groups.library()` 的临时表主键 `(kind, id)` 与排序键 `(ordering, kind, id)` 不一致，且未复用 `example_numbers` 与单表计数。
3. **单次 HTTP 连接的 SQLite 模式解析开销与重复请求风暴**：
   - 大库约 300 KB 触发器/视图定义使每次新建 SQLite 连接约耗 35–45 ms。新建保存后前端串行/并行发出 8–12 个冗余 `GET`（`languages`、`undo-state`、`dictionary-counts`、`dictionary-organization`、重复的 `lexemes`/`morphemes`/`example-groups-library`、`lexeme?id=`、`lexeme-examples`、`dictionary-examples`、`dictionary-reference-state`、`morpheme-components` 等）。
4. **新建语料句的整页 100 句 DOM 重建（约 1.1–1.7 秒）**：
   - 保存新语料句后无条件执行 `entry-page` → `loadTexts()` → `search()`，重拉整页 100 句及其辅助资料并重建全部 100 张句卡 DOM。

## 核心改动

### 后端（9 个模块）

- **`save_validation.py`**：
  - 扩展 `validate_structure()`，在 `trusted(db)` 前提下对新建 `entries`、`dictionary_examples`、`morphemes` 执行局部结构与引用校验（仍严格校验目标文本/语言存在性、跨语言隔离、书写类型、语义分类、变体清理、形态关系与环路检查、独立例句目标引用）。
  - 扩展 `ViewUpdate` 支持 `sentence-create`（`kind='corpus'`）创建回执 `corpus_create()`：校验仅涉及新句及其自属 `corpus_units`/`unit_segments`/`annotation_cells`/`gloss_bindings` 后，返回单张 `saved_card`、更新后的 `text_count` 与内嵌 `history`。
- **`example_groups.py`**：
  - `validate_changes(db, changes=None)` 新增 O(1) 快速路径：仅当表结构未变、前像已验、本次 `changes` 仅含 `K` 条新增 `dictionary_examples`、触发器代次增量 `epoch - checked_epoch == K`（证明无外部写入），且 `example_group_members` 索引 `example_group_source` 中无冲突引用时，直接推进 `checked_epoch`。
  - `library()` 临时表改用 `PRIMARY KEY(ordering,kind,id) WITHOUT ROWID`、无筛选单句由 `example_numbers` 驱动、分组计数改用 `.rowcount`、全量计数直查 `dictionary_examples`，缓存开销估算改为 O(1)。
- **`morphology.py`、`dictionary_targets.py`、`morpheme_registry.py`**：
  - `morphology.options()` 在原生库直读目标并收集直接引用及 `dictionary_relation_edges` 反向引用；空集立即返回 `entries=[]`，非空用 `WHERE id IN (...)` 下推主键检索。
  - `dictionary_targets.reference_state()` 改查 `lexemes`/`morphemes` 主键；`morpheme_registry.detail()` 改为 `LEFT JOIN lexemes` + `LEFT JOIN morphemes`。
- **`dictionary_read.py`、`lexicon.py`、`morpheme_registry.py`**：
  - 新增 `_lexeme_default_rank()` / `_morpheme_default_rank()` 利用覆盖索引 `lexemes_list_language` / `morphemes_list_language` 直接计算默认排序排名；单语言默认词条分页直走单表覆盖索引 `LIMIT/OFFSET`；`@added-desc`/`@added-asc` 改用 `LEFT JOIN dictionary_value_rows`。
  - `dictionary_read.page()`、`lexicon.list_lexemes()`、`morpheme_registry.listing()` 改为单遍 `focus` 解析。
  - `lexicon._lightweight_lexeme_list()` 为非检索的自定义字母排序、语义分类筛选及 `@classes`（`levels <= {'pos','semantic'}`）提供轻量读取路径，使用 `dictionary_source_leaves_v2` 与 `INDEXED BY dictionary_source_special` + `CROSS JOIN` 父节点核对，仅对命中页展开完整词条。
- **`annotations.py`、`server.py`**：
  - `annotations.create_sentence()` 语料句改为单次写入 `inline_slots_save(..., initial=initial, insert_columns=...)`，独立例句复用已读 `d`。
  - `server.py` 为 `/api/sentence-create`、新建 `/api/lexeme-save`、新建 `/api/morpheme-save` 接入精确 `audit_tables`、`/api/sentence-create` 的 `view_update`，以及按客户端显式参数 `_history_language` / `_include_counts` 启用的内嵌 `_history` / `_counts`（未传该参数时响应结构与旧版 100% 一致）。

### 前端（12 个 JS 模块，零 CSS 改动）

- **`web/app.js`、`web/inline-editor.js`、`web/render-ready.js`、`web/collaborators.js`、`web/sentence-create.js`**：
  - `search()` 在服务裁剪页码后同步回写 `q.set('page', String(page))` 再更新 `corpusDisplayedQuery`，确保点击“＋添加句子”后 `captureCorpusCreateUpdate` 精确命中。
  - 新建语料句收到 `_view_update` 时直接就地更新文本计数徽章、语言计数、撤销栏与分页，并仅离屏准备并追加 1 张新句卡（跨页边界时单卡翻至新页）；调用 `corporiumMarkSavedView('corpus')` 后通过 `CorporiumSentenceSupport.seedEmpty('corpus', id)` 预置空辅助状态，并修正 `CollaboratorLinks.seed()` 在未传 `people` 时保留已有合作者目录，使 100 句页面新建保存仅需 **1 次 HTTP 请求**（`POST /api/sentence-create`）。
  - 在词典工作区无搜索筛选时新建独立例句，仅刷新独立例句列表与引用状态，跳过整表 `loadDictionary()`。
- **`web/undo.js`、`web/lexicon.js`、`web/dictionary-organization.js`、`web/morphemes.js`、`web/workspace-loading.js`、`web/example-library.js`、`web/example-groups.js`**：
  - `undo.js` 在写入响应携带 `_history` 时直接 `renderUndoState(result._history)`，省去 `GET /api/languages` 与 `GET /api/undo-state`。
  - 词条/语素/例句库定位新建项改为单遍复用 `focus=` 返回的整页结果与保存返回的 `record`，并透传 `_counts`，跳过新建空白条目的空 `lexeme-examples`、`dictionary-examples`、`dictionary-reference-state`、`morpheme-components` 及冗余 `dictionary-organization`/`dictionary-counts` 请求；简化 `revealCreatedDictionaryItem` 减少多余动画帧等待。

## 隔离实测与严格同台对照

### 1. 同机配对后端与 API 整链中位数（3.71 GB 隔离大库，热身 3 次中位数）

在 `build/search-route-a-20261202/private/create_save_bench.sqlite3`（由只读大库复制、通过 `tools.preview.confine_sqlite` 锁定目录）上，对修改前完整源码快照（`before`）与修改后源码（`after`）连续配对实测（零退化门禁全部通过）：

| 场景 / 阶段 | 修改前（中位数） | 修改后（中位数） | 变化 / 倍数 |
| --- | ---: | ---: | ---: |
| 语料句 `POST /api/sentence-create` | 171.1 ms | 71.1 ms | **-58.4%（2.4×）** |
| 语料句保存后 API 合计（100 句页） | 589.5 ms | 71.1 ms | **-87.9%（8.3×）**（另省约 1.1–1.7 s 整页 DOM 重建） |
| 独立例句 `POST /api/sentence-create` | 11,911.9 ms | 73.5 ms | **-99.4%（162.1×）** |
| 独立例句库定位 `example-groups-library` | 302.3 ms | 213.4 ms | **-29.4%（1.4×）** |
| 独立例句库 API 合计 | 12,318.8 ms | 285.5 ms | **-97.7%（43.1×）** |
| 词条 `POST /api/lexeme-save`（含内嵌历史/计数） | 81.6 ms | 82.7 ms | 持平（+1.1 ms 噪声内，同时省 3 个后续请求） |
| 词条定位 `lexemes?focus=`（默认排序，第 1734 页） | 146.3 ms | 47.5 ms | **-67.5%（3.1×）** |
| 词条定位 `lexemes?focus=`（`@added-desc`） | 1,618.2 ms | 640.9 ms | **-60.4%（2.5×）** |
| 词条定位 `lexemes?focus=`（自定义字母序） | ~39,800 ms | 336.1 ms | **~118×** |
| 词条定位 `lexemes?focus=`（`@classes` 分类排序） | ~39,800 ms（整链 ~52 s） | 3,300.7 ms | **~12–16×** |
| 词条 `morphology-options` | 43.9 ms（冷态 ~223 ms） | 38.9 ms | **-11.4%**（冷态 ~5.7×） |
| 词条创建 API 合计（默认排序） | 594.2 ms | 205.5 ms | **-65.4%（2.9×）** |
| 词条创建 API 合计（`@added-desc`） | 2,795.8 ms | 792.2 ms | **-71.7%（3.5×）** |
| 语素 `POST /api/morpheme-save` | 11,524.5 ms | 64.7 ms | **-99.4%（178.1×）** |
| 语素定位 `morphemes?focus=`（默认排序） | 39.4 ms | 38.2 ms | **-3.0%**（已接近约 35 ms SQLite 建连下限） |
| 语素创建 API 合计（默认排序） | 11,758.8 ms | 102.8 ms | **-99.1%（114.4×）** |

### 2. 真实无头 Edge CDP 端到端点击到稳定显示（3.71 GB 隔离大库）

在真实无头 Microsoft Edge（CDP）下测量从点击保存按钮到界面 DOM 更新并完成两帧绘制（`2 × rAF`）的完整墙钟耗时与实际网络请求列表：

| 工作流（3.71 GB 隔离大库） | 点击→稳定显示 | 实际触发的 HTTP 请求 | JS 错误 |
| --- | ---: | --- | ---: |
| 语料句新建（中文，100 句页） | **292 ms** | 仅 1 个：`POST /api/sentence-create` | 0 |
| 语料句新建（英文，100 句页） | **582 ms** | 仅 1 个：`POST /api/sentence-create` | 0 |
| 独立例句新建（51,008 条例句库） | **807 ms** | 3 个：`POST /api/sentence-create`、`GET /api/example-groups-library`、`GET /api/sentence-support` | 0 |
| 词条新建（52,024 词条，默认排序） | **628 ms** | 7 个（已消除 `lexeme`、`lexeme-examples`、`dictionary-examples`、`dictionary-reference-state`、`dictionary-counts`、`dictionary-organization`、`languages`、`undo-state`、`morpheme-components`） | 0 |
| 语素新建（6,008 语素，默认排序） | **506 ms** | 6 个（已消除 `morpheme`、`lexeme-examples`、`dictionary-examples`、`languages`、`undo-state`） | 0 |

另在合成隔离库通过全部 7 项实时无头 Edge 端到端验证（100 句页 99→100 原位追加 229 ms / 1 请求、100→101 跨页 242 ms / 1 请求、例句库新建、词条新建、词典内独立例句新建、语素新建、撤销／重做、英文界面与控件计算样式 `32px / 15px`），0 页面脚本错误。

## 等价性与回归验证

- **11 项大库逐字节 JSON 等价核对**：在 3.71 GB 隔离大库上比对修改前／修改后输出（`lex_def`、`lex_add`、`lex_asc`、`lex_custom`、`lex_classes`、`morph_def`、`morph_add`、`mopt`、`ref_st`、`mdet`、`lib`），**11/11 逐字节完全一致**（总耗时 `77.2 s → 6.6 s`，提速 11.7×）。
- **新增专项单测**：`tests/test_create_save_optimization.py`（6 组测试、覆盖局部新建校验与全部异常拦截、例句组快速路径与外部写入守卫、语料句创建 `_view_update` 回执与过时修订/撤销/重做、可选 `_history`/`_counts` 严格等价、13 种词典/语素轻量组织等价、`morphology.options` / `reference_state` / `morpheme_registry.detail`）。
- **既有后端回归**：`test_create_save_optimization`、`test_save_validation`、`test_created_record_location`、`test_entry_dates_layout`、`test_morpheme_registry`、`test_morpheme_dictionary`、`test_morpheme_sync`、`test_morphology`、`test_dictionary_read`、`test_dictionary_organization`、`test_dictionary_performance`、`test_dictionary_paging`、`test_example_groups`、`test_sentence_workflow`、`test_inline`、`test_inline_slots`、`test_annotations`、`test_workspace_loading`、`test_editor_reads`、`test_lexicon`、`test_server`、`test_sentence_page_reads` 共 **170 项测试全部通过**。
- **静态样式与两份源码校验**：两份 Windows 源码 `tools/ui_style_audit.py --check` 均通过（872 条规则、0 变更、0 违规声明）；所有 22 个变动源码／测试文件与 5 份文档在主源码与 `github/` 间 SHA-256 逐字节一致。

## 交接必须守住的不变量

1. **`example_groups.validate_changes(db, changes)` 快速路径**：必须同时满足 `state[2] == schema`、`state[1] >= 0`、`changes` 仅含新增 `dictionary_examples`、`state[0] - state[1] == len(inserted)`（防外部连接写入逃逸）以及 `example_group_members` 无冲突引用，缺一即回退完整 `validate(db)`。
2. **`save_validation.validate_structure()` 新建快速路径**：仅在 `trusted(db)` 时启用；新建 `morphemes` 必须同时执行 `clean_variants`、`validate_writings` 与 `dictionary_organization.validate_ids`（不可用 `elif` 跳过后两者）。
3. **`lexicon._lightweight_lexeme_list()` SQL 守卫**：
   - 使用部分索引 `INDEXED BY dictionary_source_special` 时 `WHERE` 必须保留完整谓词 `v.slot IN ('gloss_addition','base_id','pos','subclass')`。
   - 从 `dictionary_value_rows` 反向验证父链必须使用 `CROSS JOIN`，防止 SQLite 反向扫描 250 万行 `dictionary_children`。
   - `language == 'all'` 且需要语义分类过滤（如 `@unclassified`）时必须返回 `None` 回退完整路径。
4. **前端 `corpusDisplayedQuery` 与缓存代次顺序**：
   - `web/app.js:search()` 必须在 `page = data.page` 后同步 `q.set('page', String(page))` 再写入 `corpusDisplayedQuery`。
   - `web/inline-editor.js:captureCorpusCreateUpdate()` 必须在 `CorporiumSentenceSupport.seedEmpty()` **之前**调用 `window.corporiumMarkSavedView('corpus')`，否则代次递增会立即清空预置缓存。
   - `web/collaborators.js:seed()` 仅在 `people !== undefined` 时覆写 `catalog`。
5. **可选内嵌元数据兼容性**：`_history` 与 `_counts` 仅在客户端显式传入 `_history_language`（且响应不含 `_view_update`）时附加，不得改变未声明该参数的既有 API 契约。

## 清理与回退

- 测试所用的临时 3.71 GB 隔离副本 `build/search-route-a-20261202/private/create_save_bench.sqlite3` 验收完毕后已删除；原只读压力材料与正式研究库 `data/corpus.sqlite3` 均未改写。
- 如需回退，仅需还原上述 9 个后端模块与 12 个前端 JS 模块即可，不涉及任何数据库结构或历史记录回滚。
