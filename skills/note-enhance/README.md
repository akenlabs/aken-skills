# note-enhance

**用原始材料增强简要 Markdown 笔记：只补不改，增援未来会重开这篇笔记的自己。**

属于 [Aken Skills](https://github.com/akenlabs/aken-skills)：给管理者用的 Agent Skills。

[![License: CC BY-NC 4.0](https://img.shields.io/badge/license-CC%20BY--NC%204.0-lightgrey.svg)](../../LICENSE)

## 方法论

记笔记是为了**增援未来的自己**（参见《笔记的方法》）。

现场通常只来得及写下判断和关键词。过一段时间再翻，如果没有当时的上下文、依据、可对回原材料的出处，这篇笔记能帮到你的就少了。

`note-enhance` 把这个活交给 Agent：人抓判断和锚点，AI 按原始材料把细节补进原笔记——不是另写一份总结。要点被材料撑实，翻找时才能用得上。

## 解决什么问题

简要笔记三天后只剩关键词，判断还在，细节丢了。另写总结容易覆盖原文，原点找不回来。

本 skill 在**原笔记就地编辑**：原文不动，在相关要点下插入独立的 `**AI补充**` 块，带上可追溯依据。

## 效果说明

- 原要点、标题、列表、链接、frontmatter 保持原样
- 每个有材料支撑的要点下可出现扩写 + `原文依据：`（必要时 `合理推断：` / `待确认：` / `行动项：`）

## 安装

```bash
npx -y skills add akenlabs/aken-skills --skill note-enhance -g -y
```

手动：把本目录拷到 `~/.claude/skills/note-enhance`（或你使用的 Agent 的 skills 路径）。

## 前置条件

- 一份简要笔记路径 + 一份或多份原始材料（转录稿、纪要、文章、PDF、URL 等）
- Agent 具备读文件与就地编辑能力；材料为 URL 时需能抓取正文
- 无独立第三方上传要求（材料由你提供给当前 Agent）

## 怎么用

1. 直接说：`/note-enhance`，或「笔记增强」「扩写笔记」「补充笔记」
2. 给出简要笔记路径与原始材料路径（或 URL）
3. 缺任一项且无法推断时，Agent 只问一个短问题，再开始编辑

## Agent 会做什么

1. 完整阅读简要笔记与原始材料
2. 按要点对齐材料，只补能澄清、补全该要点的内容
3. 在原要点下插入 `**AI补充**`（格式见 `references/output-format.md`）
4. 汇报编辑路径与变更摘要

硬规则：**只增添，不修改、替换、删除或重写用户原文**。

## 边界与排错

- 不做纯摘要、wiki 入库、转录清洗，或从零新建知识笔记
- 无材料支撑不编造；推断与冲突须标注
- 详细规则见同目录 `SKILL.md` 与 `references/`

## 许可证与使用边界

与仓根相同：[CC BY-NC 4.0](../../LICENSE)。商业使用请联系 [ken@akenlabs.com](mailto:ken@akenlabs.com)。完整边界说明见仓根 [README](../../README.md)。
