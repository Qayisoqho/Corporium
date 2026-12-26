# Windows 与 Mac 同号更新（2026-12-23）

按用户要求重建 Windows 安装包，同步 Mac 源码并重新封装 Mac 源码／离线本机构建安装包。版本保持 0.9.01207，Windows 数值版本保持 0.9.1207.0。包含新句空翻译后的编号及发言人修复、例句组选中标题栏修复，以及独立例句复用中缀分析时的关联读取修复。

## 交付

| 内容 | 位置 | 字节数 |
| --- | --- | --- |
| Windows x64 安装器 | `release/Corporium-0.9.01207-Windows-x64-Setup.exe` | 261861350 |
| Windows 应用目录 | `release/app-0.9.01207/Corporium/` | 保留整个目录 |
| Mac 当前源码 | `macos/` | 不含用户项目 |
| Mac arm64 源码包 | `macoc/Corporium-0.9.01207-macOS-arm64-source-20261223.zip` | 135566521 |
| Mac arm64 离线安装包 | `macoc/Corporium-0.9.01207-macOS-arm64-installer-20261223.zip` | 69970142 |

SHA-256：

- Windows：`36d0f2812cde9997d782d679fdfad5e36716fdf8b5f1e544cd29aecab6a1abe6`
- Mac 源码：`cb65f3100cc0649c88809a98a7be7d7ab8ada875307ae066bf5dbf85f4addfc9`
- Mac 安装 ZIP：`c0ee46a7c27104bb3f4d47146a561f85389aae3d16db1ae20994fba65708ed7e`

各包提供独立 `.sha256`；Windows 的两个 `SHA256SUMS` 文件只列当前交付。Mac 的 README、交接与 `VERIFICATION-20261223.json` 已更新。

## 构建与检查

Windows 使用现有 Python 3.15.2 x64 与锁定依赖完整冻结，不复用旧 EXE。WebView2 离线运行时的 Microsoft 数字签名有效。186 个应用模块的编译内容、143 份网页资源、122 份许可、12 个批准字体及内置示例逐项匹配源码；应用和安装器版本资源正确，没有夹带正式研究数据库或媒体。完整前端 924 项通过，冻结程序自检、中英文首次／恢复及三种无项目启动共 8 项检查通过。

Mac 共用代码映射 329 项、保留 19 项平台适配差异。保留 Cocoa、CoreText、CoreAudio、WKWebView、Finder、⌘／Control-click、原生粘贴板、录音恢复及导入诊断。Mac 延续既有扁平模块目录，共用代码的 `corporium` 导入转为对应本地模块；Windows 两份源码继续使用 `corporium/`。

Mac 默认 Python 仍为 3.12.16 arm64，3.15.2 作为独立候选。Windows 宿主下完成：925 项前端；17 个相关后台模块 168 项（10 项按平台条件跳过）；3.12 环境 203 个源文件编译及 4 个模块 32 项（1 项跳过）；871 条样式审计无偏离；12 组中英文／三皮肤／100%与150%窄窗浏览器交叉检查无页面或 API 错误。Mac 原生路径及真实设备没有被这些交叉检查替代。

源码 ZIP 的 1050 个文件与当前 Mac 源码逐项一致，安装 ZIP 的 399 个 Payload 文件与源码包逐项一致。两个 Python 配置各自随附 25 个锁定离线依赖；检查 ZIP 完整性、脚本 LF 换行和可执行权限、路径及全部清单哈希。内置示例保持 Tëlira：573 词条、2 文本、168 句、1221 个标注绑定，撤销和媒体为空。

## Mac 安装边界

此处重新封装的是现有交付形式：在 Apple 芯片、macOS 14 或更新系统上完整解压 installer ZIP，双击 `Install-Corporium.command`，在本机构建、检查、临时签名并安装应用；已有同名应用保留。Python 和依赖离线随附，首次获取 Apple 命令行工具可能需要联网。

当前 Windows 主机没有生成 Mac 原生 `.app` 或 DMG。source ZIP 中的 `Build-Mac.command` 用于在 Mac 上生成应用 ZIP 与 DMG。Cocoa／CoreText／录音权限、真实硬件、签名和磁盘映像的原生验收待 Mac 执行；没有 Developer ID 签名或 Apple 公证。

## 清理与数据

先构建并检查新包，再替换当前交付。清理被替代的 Mac 旧源码／安装 ZIP、旧校验与验证记录，以及 `release/archive` 和历史构建目录中的旧安装器副本，共 41 个文件、7169151978 字节（约 7.17 GB）；同名旧 Windows 当前安装器由新包替换。精确删除清单见 `build/rebuild-01207-20261223/removed-old-deliverables.json`。源码、运行时下载、测试记录和研究材料不在该清理集合中。

没有新的数据库迁移，不改正式研究库。没有在用户现用目录执行安装、升级或卸载，没有推送远程。Windows 公共源码与开发文档同步到本地 `github/`。此前“未打包／未同步 Mac”保留对应轮次事实，本条说明当前交付状态。

原始构建、自检、包体核对、清理及发布记录在 `build/rebuild-01207-20261223/`；Mac 浏览器记录在 `build/sentence-font-bugs-20261223/macos-verified.json`，Mac 后台记录在 `macos/build/release-20261223-checks/` 与 `macos/build/release-20261223-py312/`。
