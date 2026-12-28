# Corporium

Corporium 是面向田野语言学调查的本地语料工作区。它将文本和独立例句、逐词标注、词典与语素、语法调查、音视频时间轴及语料分析放在同一个项目里。项目可单独备份、恢复及交换语言材料。

## Windows 快速入口

- **运行桌面源码版**。按[开发运行说明](docs/DEVELOPMENT.md#windows-源码运行)准备 Python 环境，再双击 Open-Corporium-Dev.cmd。
- **运行浏览器版**。在准备好的环境中，从源码根目录运行下方命令，然后访问 [本机语料工作区](http://localhost:8765/)。
- **构建安装包**。按 [Windows 打包说明](packaging/README.md#构建安装包)准备依赖，生成安装器和完整的应用目录。

```powershell
python server.py --port 8765
```

首次体验可在桌面项目选择页打开虚构的 Tëlira 示例。正式项目请保存在独立目录中。

## 编辑语素边界

在句卡中点选边界，或在相邻小格按 F2，可以替换或删除分隔符。默认只改当前行。两行切分对应时可以勾选“同时修改两行”。标注行全空时，浅色边界按语素行提示填写位置。手输的首尾边界和中间空位可以留到下次再填。详见[编辑、保存与关联保护](docs/EDITABLE_BOUNDARIES.md)。

## 文档

| 需要了解 | 阅读入口 |
| --- | --- |
| 工作区操作、导入、复制和备份 | [使用手册](docs/USER_GUIDE.md) |
| 词形、语法与统计 | [形态分析](docs/MORPHOLOGY.md) · [语料分析](docs/ANALYSIS.md) |
| 录音、对齐与时间轴 | [时间轴](docs/TIMELINE.md) · [媒体技术验证](docs/MEDIA_TECHNICAL_VALIDATION.md) |
| 源码目录、开发和测试 | [开发说明](docs/DEVELOPMENT.md) |
| 版本和历史改动 | [更新记录](CHANGELOG.md) |

[软件许可](packaging/licenses/Corporium-LICENSE.txt) · [提交问题](https://github.com/Qayisoqho/Corporium/issues)
