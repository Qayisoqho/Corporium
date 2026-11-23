# 第一轮磁盘清理与入口核验

2026-11-19；应用版本 **0.9.01117**。按用户本轮授权执行，只有生成物清理和文档更新，没有修改应用、测试、数据存储或撤销代码，也没有重新打包。

## 实际删除

| 类别 | 删除目标数 | 文件数 | 字节 | GiB |
| --- | ---: | ---: | ---: | ---: |
| 完全重复的安装包 | 5 | 5 | 1,301,987,320 | 1.2126 |
| 旧版冻结程序目录 | 36 | 14,896 | 5,816,106,372 | 5.4167 |
| PyInstaller 中间产物 | 16 | 256 | 420,541,221 | 0.3917 |
| 隔离测试浏览器临时目录 | 217 | 47,521 | 2,120,114,721 | 1.9745 |
| 合计 | 274 | 62,678 | 9,658,749,634 | 8.9954 |

按文件逻辑大小合计删除 **9.66 GB / 9.00 GiB**。删除阶段系统盘可用空间由 103,665,508,352 增至 113,133,780,992 字节，实测增加 **9,468,272,640 字节（8.8180 GiB）**。卷可用空间还会受 NTFS 分配、后台活动和随后生成的核验缓存影响，不能把逻辑文件字节与卷空闲差额当作同一指标。核验新增记录和最终目录大小见本页配套 JSON 的 `final_measurement`。

本轮没有整目录清空 build。逐个删除的都是经核验的程序子目录、打包中间目录、测试浏览器临时目录或完全重复的单个安装包。删除前复查绝对路径、目录联接、文件清单／大小和运行进程；未穿过两个已有 node_modules 联接。历史脚本、源码快照、截图、日志及测试结果保留。旧轮次程序或浏览器配置需要重新运行原构建／测试脚本生成，历史报告只代表当时结果。

五个重复安装包在删除前重新核对完整 SHA-256，相应保留副本如下：

| 删除副本（build 下） | 保留副本 |
| --- | --- |
| `empty-project-20261119/installer/Corporium-0.9.01117-Windows-x64-Setup.exe` | `release/Corporium-0.9.01117-Windows-x64-Setup.exe` |
| `rebuild-01117-20261117/installer/Corporium-0.9.01117-Windows-x64-Setup.exe` | `release/archive/0.9.01117-20261118-before-20261119/Corporium-0.9.01117-Windows-x64-Setup.exe` |
| `rebuild-01117-20261117/previous-0.9.01117-Setup.exe` | `build/release-01117-20261117/installer/Corporium-0.9.01117-Windows-x64-Setup.exe` |
| `release-01115-20261116/previous-0.9.01115-Setup.exe` | `build/release-01115-20261115/installer/Corporium-0.9.01115-Windows-x64-Setup.exe` |
| `release-01108-20261109-r2/previous-0.9.01108-Setup.exe` | `build/release-01108-20261109/installer/Corporium-0.9.01108-Windows-x64-Setup.exe` |

## 保留与数据边界

- 正式 `data/`（包括全部备份与媒体缓存）、`media/`、`test_media/`、`test_lang/` 和示例源材料保留。
- 共用 `build/test-materials/` 的 19 个基线对象／8 个配置与 `build/test-archives/` 的 463 条归档记录保留。校验目录引用和校验值；复核一个小型归档的解压校验入口，未把归档批量展开。
- 所有大型测试库、测试备份和相关 sidecar 不动，未压缩、迁移或 VACUUM。包括 performance-recovery、relational-cutover、auto-link-batches、scoped-media-dictionary、independent-annotations、interactive-performance 六个大目录，以及共用工作库和正式关联清理的恢复材料。
- 当前 3.15.2、3.12.16 回退、旧 `.desktop-venv` 及所依赖的解释器／构建工具保留，历史小型 Python 环境也未顺带裁剪。日常 `build/Corporium-dev/` 和 `build/media-preview/` 保留。
- 最新 Windows 安装包、前一版归档、每个不重复的历史安装包保留。最新冻结程序 `build/empty-project-20261119/app/Corporium/` 也保留。
- `macos/` 源码和离线依赖、`macoc/` 的交接包和交接说明原样保留。ZIP CRC 及包内 763 个文件校验通过，未重封装；Mac 3.15 原生验证仍待真机完成。

29,370 个保护文件前后完整 SHA-256 一致，包含正式材料、备份、环境、源码和交付物。另对 643 个测试数据库及相关文件比对路径、大小、修改时间、文件身份，以及小文件完整内容／大文件头中尾抽样 SHA-256；全部一致。这不冒充对所有大型测试库的全文件哈希。删除清单外没有已有文件丢失，文档更新前所有保留旧文件的元数据也均未变。

## 清理后验证

| 范围 | 结果 |
| --- | --- |
| Windows 主源码，Python 3.15.2 | 55 项相关后端检查通过 |
| Windows github 副本，Python 3.15.2 | 55 项相关后端检查通过 |
| 主源码回退 Python 3.12.16 | 35 项相关后端检查通过 |
| Windows 两份源码前端 | 各 805 项通过 |
| Mac 源码便携检查（本机 Windows） | 12 项通过：开发包、运行时身份、空项目 |
| 真实 Windows 窗口启动 | 主源码 3.15／回退 3.12／github 3.15／最新冻结程序，4 项均通过 |
| 当前及回退环境依赖 | 两套 `pip check` 均无损坏依赖 |
| 共用材料和 Mac ZIP | 基线／归档目录、引用和交付校验全部通过 |

相关后端覆盖桌面启动、恢复项目、空项目、撤销历史和材料取用／恢复工具。首轮桌面会话测试被执行环境的本机连接限制（WinError 10013）阻止；仅对该模块在允许本机连接的环境中复跑，三组各 10 项均通过。保留首轮日志，未修改断言或应用代码。

核验复用已有隔离测试体系、临时夹具及共用材料入口，没有复制大型测试库。原生检查使用独立设置目录和无项目启动模式，检查中英文页面、资源和自动关闭；没有直接运行会打开正式根项目的开发快捷方式。已核对其 Python 路径，并使用同一解释器和 desktop 入口验证。未安装／覆盖用户的正式软件，也未在 Windows 上宣称完成 Mac 真机验证。

机器可读摘要见 [本轮核验摘要](STORAGE_CLEANUP_20261119.json)。本机详细证据位于 `build/storage-cleanup-20261119/`：`plan.json`、`planned-files.json`、`deletion-results.json`、`protected-before.json`、`test-databases-before.json`、`verification.json` 及各测试输出。删除脚本仅对本轮已核定清单有效，不能直接用作后续自动清理规则。
