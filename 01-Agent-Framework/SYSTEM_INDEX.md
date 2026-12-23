# V3.2-D 新窗口速查

Windows 写入任务先看预检的 version、channel 与 workspace_route。v3.2.0-d.2 支持 local_copy 隔离副本。启动配置失败与 DS 内部 Shell 权限分开处理，不自动提权。见[模块验收](docs/模块验收.md)。

交互式复习手册、课程 HTML 或“沿用机器学习模板”优先查看 [Study Book 模板](templates/study_book/README.md)。本地可直接构建。明确授权协作时用 study_book 流程。阅读器和课程数据分开，保留既有交付。

连续制图见[绘图员工](docs/绘图员工.md)。employee-status 项目编号 员工编号 查队列，employee-note 只登记核验过的规范。登记和入队都不启动 DS。art01 已验证同目录真实参数续接，新的工作副本路径做过隔离回归。

授权协作后按[模块验收](docs/模块验收.md)准备可复现测试和检查规则。目标通道预检后只提交一次。用 audit 任务编号 查回执，review 需要独立证据时先填写 audit 任务编号 --template。用 module-report 项目编号 查看接手修改情况。

长任务先看[等待与交接](docs/等待与交接.md)。watch 等待已登记任务或日志，peek 定位行号和文件变化，note 保存交接。context 中的 resume.action 为 recheck 时，先核对变动及依赖，避免从旧检查点直接恢复。

沿用 V3.1 工作流。新项目自动计量，恢复执行用 track，协作先用 team 分工。见[协作计量](docs/协作计量.md)。用 `workflow.cmd usage 编号` 读摘要，独立模块用 `--project 编号 --module 模块` 登记。检查覆盖和警告后再引用结果，历史补录见[用量统计](docs/用量统计.md)。

新窗口请选 D:\experiment。可以直接说“新项目，帮我做……，只在本地进行”或“启动协作模式，帮我做……”。恢复时说“继续项目 编号”。只在这个目录打开新聊天不会自动创建或派发任务。

以下命令由 Codex 执行。编号用短英文和数字，按需加短横线。每个项目独占一个编号，最好在一个窗口负责执行，其他窗口先查看再交接。

| 时机 | .\workflow.cmd 后接的参数 |
| --- | --- |
| 了解可用流程，列出项目 | context 或 projects |
| 本地开始 | start book01 --goal "整理课程笔记" |
| 需要阶段管理 | plan book01 --flow general --goal "整理课程笔记" |
| 恢复记忆 | context --project book01 |
| 追加交接 | note book01 --rev 0 --summary "提纲已存入指定目录" --next "核对第二章" --decision "保留原章节顺序" |
| 追溯历史 | history book01 --last 5 |
| 计划详情 | next book01 |
| 保存验收 | finish book01 --rev 1 --verdict passed --summary "已逐章核对最终稿" |
| 单项目评估 | evaluate --project book01 |
| 跨项目评估 | evaluate |

- 表中编号、内容、rev 都是示例。rev 取自 context。summary 和 next 各限 360 字。后续交接要保留仍有效的限制、工作路径和未决事项。项目全文目标在 plans\编号\local.json 或 plan.json。上下文只摘录目标、最近一次交接、三项近期决策、最多十二个阶段和三条同流程已审核经验。历史见 plans\编号\memory。已保存之外的聊天无法恢复。
- start 和 plan 可二选一。本地项目后来需要协作，可用同一编号和完全相同的目标创建计划。计划不会自行提交。计划阶段按 docs\协作手册.md 执行，模板不合适参阅 workflows\README.md。阶段 ready 仅表示依赖已满足。计划中途不要切换流程。论文用 academic_paper。
- 完成复杂项目先按 FINAL_REVIEW_TEMPLATE.md 整体验收并写入 deliveries\编号\FINAL_REVIEW.md。若有计划，再核对 next。finish 记录 Codex 核验后的结论、报告摘要哈希及统计，部分完成用 partial，受阻用 blocked，二者须附 --next。报告缺失、内容变更、通过的阶段失效时须复核。程序无法代替成品检查。接着用 evaluate 核对同类问题，参考 templates\RETROSPECTIVE.md 复盘。只提示值得行动的发现。
- 复盘中发现可重复的问题，交接时可附 --issue csv-format 等通用代码。经验须去标识、可复现，使用 lesson 提交，维护窗口审核。统计口径、审核命令、备份恢复详见 docs\维护与评估.md。
- 本地记忆供同一电脑上的窗口共用。请勿在编号、摘要、命令行和公开经验里写凭据或不必要的私人内容。目录隔离便于组织项目，不能代替账户级访问控制。
