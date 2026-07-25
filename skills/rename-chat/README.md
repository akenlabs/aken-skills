# rename-chat

**把当前会话标题改成可检索的 `yyyymmdd-领域-关键词`。**

默认在 Codex 里自动改名；可选启用 Cursor。属于 [Aken Skills](https://github.com/akenlabs/aken-skills)：给管理者用的 Agent Skills。

[![License: CC BY-NC 4.0](https://img.shields.io/badge/license-CC%20BY--NC%204.0-lightgrey.svg)](../../LICENSE)

## 解决什么问题

会话一多，标题还停在第一句闲聊，列表里找不到「那次周报 / 那次决策」。手动改名慢，也容易忘。

`rename-chat` 按固定格式生成标题，并调用当前环境可用的改名能力，让历史会话按日期和领域好扫。

## 背后的时间管理

标题里三个字段各来自一项时间管理决策：

- **日期**：时间块的锚。先护住一段不可打断的时间，只做某一类工作。标题里的日期是在回答：这次注意力属于哪一天。
- **领域 / area**：PARA 的 Areas of Responsibility，来自 Tiago Forte 的信息组织方法论。area 不是文件夹分类——是持续责任线，没有终点，需要维持标准。标题里写下 area，是在标注精力投向了哪条线。

三件套的关系：时间块决定「何时」，PARA 的 Area 决定「哪条持续责任」，`rename-chat` 把它们写进会话标题——再加一个关键词，标明这一次在推进什么。

精力审计是这条逻辑最直接的回报。侧栏里 `日期-area-关键词` 自然积累，扫一眼 area 分布，你就在看精力地图——而不是等周复盘才发现又偏了。时间块保护了注意力，会话标题让保护的结果变得可见。

`rename-chat` 把命名交给 Agent，是为了把注意力留给块里的正事。全会话只定一次名：锁主意图，不跟着枝节改标题。

## 效果说明

- 文字结果：例如 `20260725-工作-周报润色`

## 安装

```bash
npx -y skills add akenlabs/aken-skills --skill rename-chat -g -y
```

手动：把本目录拷到 `~/.claude/skills/rename-chat`（或你使用的 Agent 的 skills 路径）。

## 前置条件

- **Codex App**（默认）：可调用 `set_thread_title`
- **Cursor**（可选）：在 skill 目录自建 `references/clients.md`，写入 `codex` 与 `cursor` 后，需具备 `rename_chat` 工具
- 无 Key、无网络依赖；不上传对话内容到第三方

## 怎么用

1. 直接说：`/rename-chat` 或「改会话名」
2. 已想好标题时：直接给出完整 `yyyymmdd-领域-关键词`，skill 按格式采用
3. 需要自定义领域表时：在 skill 目录增加 `references/areas.md`，覆盖默认中文六类

默认领域：家庭、工作、个人、身心健康、休闲娱乐、其他。

## Agent 会做什么

1. 取当日日期，选定领域与关键词，拼出标题
2. 按 `clients.default.md`（或你的 `clients.md`）加载 runtime 模块并探测工具
3. 成功则回复：`已改名为 \`标题\``；无可用工具则给出建议标题，供你手动改

## 边界与排错

- 公开默认**只启用 Codex**；未写 `clients.md` 时不会去调 Cursor
- 不要编造未提供的客户端工具
- 详细步骤见同目录 `SKILL.md` 与 `references/runtime-*.md`

## 许可证与使用边界

与仓根相同：[CC BY-NC 4.0](../../LICENSE)。商业使用请联系 [ken@akenlabs.com](mailto:ken@akenlabs.com)。完整边界说明见仓根 [README](../../README.md)。
