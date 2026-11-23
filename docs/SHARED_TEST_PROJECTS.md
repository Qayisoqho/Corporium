# 共用测试项目

2026-11-19 起，两份 Windows 源码共用一份大型压力基线和一份小型综合功能基线。权威副本只用于校验和取用，应用始终打开独立工作副本。正式研究项目、备份、原始媒体、安装包和 Python 环境不属于此清理范围。

## 当前材料

| 配置 | 用途 | 权威文件 |
|---|---|---|
| `stress` | 同一个语言中的大规模文本、独立例句、密集词典关联、继承、媒体关联、批量操作和统计 | `build/test-materials/current/stress.sqlite3` |
| `functional` | 多语言、文本／独立例句、长词典列表、语素、重叠、范式、继承／覆盖、附加标注、调查、笔记、时间轴和媒体入口 | `build/test-materials/current/functional.sqlite3` |

具体数量、来源、文件大小和 SHA-256 以 `build/test-materials/catalog.json` 的两个 `tier=active` 配置为准。小型项目复用以前的综合界面项目、侧栏项目和 smoke 材料；不同语言的同名语法标签保持各自定义。大型项目把原十万句库与密集库合入同一个语言；导入部分分配新记录身份和独立例句显示编号，关系按身份映射。

合并库从新的空撤销栈起步。旧库的历史不是可直接拼接的同一条撤销链，因此必要旧状态另存逐字节恢复的压缩归档。验证时在工作副本中创建新操作，再检查保存、撤销和重做；旧历史在归档恢复副本中单独验证。

## 两份源码的入口

以下命令中的 `python` 指选定的 Corporium 开发解释器。主源码使用 `.desktop-venv-3.15.2/Scripts/python.exe`；在本机 `github/` 内使用 `../.desktop-venv-3.15.2/Scripts/python.exe`。

```powershell
python -B tools/test_materials.py list
python -B tools/shared_project.py check --profile functional --full
python -B tools/shared_project.py check --profile stress --full
```

`check` 在当前源码的 `build/shared-test-runs/` 临时取用一份材料，检查后释放工作副本。结果保留到该源码的 `build/shared-test-results/`；不在每个功能测试目录常驻一份大库。压力检查包含真实请求计时、文本／独立例句保存及撤销重做、词典编辑撤销、两种关联的批量解除与恢复、全语言统计。常规检查使用 SQLite 快速完整性检查和外键检查；`--full` 改用完整索引一致性检查并运行全部关系校验。大库取用、初始化和完整校验需要时间，接口计时不包含复制时间。

本机 `github/` 自动读取父仓库中的共用材料目录，工作文件仍写在自身 `build/`。其他布局可设置 `CORPORIUM_TEST_STORE_ROOT` 指向含 `build/test-materials/catalog.json` 的源码根目录。路径检查拒绝目录链接、正式数据路径、受保护的基线／归档目录以及开发项目目录作为工作目的地。

## 界面检查及继续使用工作项目

```powershell
python -B tools/shared_project.py serve --profile functional --directory build/shared-functional --port 8916
```

浏览器打开命令输出的本机地址。目录须为空；已有工作不会被覆盖。关闭后继续使用同一工作副本：

```powershell
python -B tools/preview.py --state-dir build/shared-functional --port 8916
```

只取用数据库、不启动服务：

```powershell
python -B tools/shared_project.py checkout --profile stress --directory build/pressure-review
```

当前小型项目的媒体引用复用本机 `test_media/` 和共用目录中的一份既有合成音频。原始媒体保留，不随数据库复制。迁移到另一台机器需要单独配置这些测试媒体；它们不混入源码发布包或正式研究材料。

## 历史材料与恢复

原来的 8 种基线配置转为冷归档，保留配置名、哈希和旧路径别名；不会伪装成新的压力库。按需列出或取用：

```powershell
python -B tools/test_materials.py list --historical
python -B tools/test_materials.py checkout dense-inherited-10000 build/old-check/corpus.sqlite3
```

其他必要历史状态登记在 `build/test-archives/catalog.json`。包括旧 JSON 正文格式、过渡格式、关系表切换前后、旧独立例句标注及中文模式迁移样本。压缩时完整解压并核验原文件 SHA-256；恢复时再次校验，拒绝覆盖已有数据库或留下的 SQLite 恢复文件。

```powershell
python -B tools/test_archives.py restore build/independent-annotations-20261114/dense-after.sqlite3 --destination build/history-review/corpus.sqlite3
```

数据库与已有恢复侧文件作为一组处理。目录引用可以指向另一个归档或压缩旧基线，避免存储完全相同的内容。当前两个新基线另有压缩恢复副本，也在归档目录登记；恢复到独立目录核验后再维护权威基线。

`retired` 清单中的旧工作状态已由共用项目替代，保留原哈希、原测试脚本及测量记录，但不承诺逐字节重建每次运行的中间状态。需要旧格式或精确历史对比时用对应归档；日常功能和上限压力测试使用新入口。测试工具对无法精确恢复的退休输入会明确报错，不会把新基线偷偷放到旧名字下沿用历史性能结果。

## 后续增加测试材料

优先在综合功能项目的隔离工作副本中补齐缺少的最小案例，或者在共用压力库中提高相应关系密度。验证后更新基线、哈希、来源和恢复副本；不继续为每个工作区建立常驻大型数据库。模块级单元测试仍自行建立最小临时夹具，保持空语言、零关联、冲突、取消和失败回滚等边界条件；这些边界条件不要求另存一套大型空关联库。

本轮实际空间变化、保留清单和验证结果见 [测试材料整合记录](STORAGE_CONSOLIDATION_20261119.md)。
