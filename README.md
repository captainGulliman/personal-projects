# DeepSeek-Codex-Harness

Windows 上的 Codex 与 DeepSeek Harness 协作框架。用本地文件记录项目计划、分工、验收证据与交接进度，支持独立工作和经授权的协作。

**框架 V3.2-D.3** · **Study Book 1.0.0** · [使用说明](使用说明.md) · [版本记录](CHANGELOG.md)

## 从哪里开始

| 目标 | 入口 |
| --- | --- |
| 了解项目生命周期和命令 | [系统索引](SYSTEM_INDEX.md) |
| 配置协作与分工 | [协作手册](docs/协作手册.md) · [协作计量](docs/协作计量.md) |
| 核对交付与用量 | [模块验收](docs/模块验收.md) · [用量统计](docs/用量统计.md) |
| 恢复中断的工作 | [等待与交接](docs/等待与交接.md) |
| 制作离线交互式复习手册 | [Study Book 示例与构建说明](templates/study_book/README.md) |

## 环境检查

本快照沿用 Windows 本地安装布局。部分脚本和规则引用固定路径 D:\experiment 和 D:\ds。请先核对路径，避免覆盖已有工程。完整协作需要自行安装并配置 Codex、DeepSeek Harness 及相应运行环境。仓库不含运行时或登录凭据。

在框架根目录使用 PowerShell 检查环境和流程。

~~~powershell
.\workflow.cmd doctor
.\workflow.cmd flows
~~~

## 单独试用复习手册

使用 Python 3.10 或更高版本，在仓库根目录运行以下命令。示例不需要调用模型。请使用尚不存在的示例目录。

~~~powershell
python templates/study_book/test_book.py
python templates/study_book/book.py init deliveries/optics/course
python templates/study_book/book.py build deliveries/optics/course deliveries/optics/Optics.html
~~~

用浏览器打开生成的 Optics.html。阅读器内置 [KaTeX 及其许可](templates/study_book/reader/assets/LICENSE-KaTeX.txt)。

## 快照范围

本仓库从脱敏后的框架快照开始记录历史。保留框架代码、测试、工作流、规则、模板和通用文档。实际任务、项目记忆、个人资料、成品、运行日志、账号配置与原仓库提交历史均未随快照发布。恢复真实项目还需要单独保管的项目数据。

## 课程项目

[浏览项目源码与运行说明](portfolio/README.md) · 机器学习、计算机视觉、酒店预订分析和 C++ 搜索算法。
