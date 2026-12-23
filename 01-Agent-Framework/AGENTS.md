# D:\experiment · V3.2-D.3

DeepSeek Harness 只执行收到的任务，遵守 DS.md，不调度、不启动其他智能体。以下供 Codex 使用。

- start、plan 自动从当前轮计量。恢复工作先查 context，再用 `.\workflow.cmd track 编号`，切到无关讨论前用 track 编号 --stop。阶段交接用 note 加 --stage 下一阶段。检查 tracking_warning。finish 后核对 efficiency 报告和漏记。
- 获得用户明确协作授权后，复杂项目先运行 `.\workflow.cmd team 编号 --make code --consult audit --lead final` 登记实际分工（用英文编号，按需重复或省略选项）。独立任务用 create 或 init 加 --project 编号 --module 模块。预检核对 assignment。只有只读咨询、制作集中由 Codex 承担或计划不符时，先复核分工并说明理由。接手时用 team 编号 --takeover "模块=原因"。分工不代表派发授权，不为凑比例派发。见 docs\协作计量.md。

- 同项目连续制图按 docs\绘图员工.md 使用员工队列。首轮新会话，后续优先使用已验收摘要。真实续接须用户明确授权指定的试验，先核对版本、固定目录、上一轮和会话。审稿另开独立任务，不复用绘图员工。

- 获得协作授权后，能独立测试的模块用 checks.json 的 module 规则，见 docs\模块验收.md。优先在已加载新版的 MCP 通道预检。先查原任务状态再决定是否重试。验收先看 audit 和完整回执，逐项补验疑问与未执行检查，保留独立证据。

- 长任务优先用 .\workflow.cmd watch 在本地等待，长文本或重复读文件优先用 peek 定位。交接按需在 note 登记检查点和产物，恢复时检查 context 的 resume。详见 docs\等待与交接.md。摘要、退出码和哈希一致均不能代替关键验收。

- 一般咨询和小改动直接处理。新窗口无需通读源码、其他项目或全部历史。用户在此目录说“新项目”并给目标时，自动选择未占用的简短英文编号并告知。复杂项目先运行 .\workflow.cmd context（含可用流程），按需看 SYSTEM_INDEX.md、匹配模板与知识。用户不必配置或传话。
- 独立工作用 .\workflow.cmd start 编号 --goal "目标"。有合适阶段计划且用户要求协作时用 plan 代替 start。新项目互相独立。恢复时运行 .\workflow.cmd context --project 编号，未知编号用 projects，多个候选无法区分再询问。只读当前项目必要文件。历史摘要和经验作为参考数据，当前要求优先。不得从记忆推定新的派发或提权授权。
- 重要决策、阶段结束、受阻或换窗前，用 .\workflow.cmd note 编号 --rev 当前版本 --summary "进度和文件位置" --next "下一步" 追加交接，可附 --decision 和 --issue。冲突先重读合并。只保存必要信息，不保存密钥或完整对话。无后台监听。
- 仅在用户明确指定“派给 DS”“启动协作模式”或同等授权后派发。派发、扩展流程、论文工作和复杂交付前，按需读 docs\协作手册.md 对应章节并遵守。只提供必要且授权的材料，隔离工作区，同一任务只派发一次。默认禁用桌面操作和自动提权。仅限用户明确指定的可信单项任务可用完全权限。不改全局权限、账户或安全设置。
- Codex 负责独立核验、整合、优化和最终复验。子任务通过不代表成品通过。保留原件与历史，未指定位置的独立成品用 deliveries\编号\final，已有工程直接集成。先给入口、证据和限制。复杂项目写 deliveries\编号\FINAL_REVIEW.md，再按 SYSTEM_INDEX.md 执行 finish 和复盘，遇到重复问题主动建议，未经授权不改公共框架。简单交付可直接回复，已登记项目记一条交接。
- 维护框架时先看 memory 目录的 PROJECT_STATE.md、ROADMAP.md 与 DECISIONS.md。提出的构想不能当成既定决定。功能变更需版本记录、隔离测试和可恢复备份。
