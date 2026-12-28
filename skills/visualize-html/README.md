# visualize-html

**把读起来费劲的内容，画成一页看一眼就懂的 HTML。**

属于 [Aken Skills](https://github.com/akenlabs/aken-skills)：给管理者用的 Agent Skills。

[![License: CC BY-NC 4.0](https://img.shields.io/badge/license-CC%20BY--NC%204.0-lightgrey.svg)](https://github.com/akenlabs/aken-skills/blob/main/LICENSE)

AI 给的回答、分析或方案很长，读完还是理不清时，让它画成一页：时间线、因果链、层级结构、两栏对照、四象限、条形图、公式、决策分支。适合内容里有先后、因果、组成、对比或数字的情况。

它是一个 Agent Skill：你让 Agent 做，Agent 按 `SKILL.md` 执行。短回答不需要用它。

## 安装

```bash
npx -y skills add akenlabs/aken-skills --skill visualize-html -g -y
```

或者把下面这段发给你的 Agent：

> 请从 https://github.com/akenlabs/aken-skills 只安装 skills/visualize-html，目录名保持 visualize-html。可以运行上面的 npx 命令：它装到 `~/.agents/skills`，并为常见 Agent 建链接；如果你不从这些目录读取 Skill，再把它链接到你的 skills 目录。装完后读 SKILL.md，在该目录运行 `python3 tests/test_offline.py`（Windows 用 `py -3`）确认通过。

手动：把本目录拷到 `~/.codex/skills/visualize-html`（或你使用的 Agent 的 skills 路径）。需要 Python 3.9+，只用标准库。

## 使用

> 把上面这段可视化一下。

页面保存到项目的 `doc/`，用浏览器打开。在 T3 Code 里还能内联展示。

## 分享前请检查

页面会原样包含你给的内容。发给别人之前，删掉或替换其中的经营数据、客户和供应商信息。也请核对页面里的数字与原文一致。

## 许可证与使用边界

与仓根相同：[CC BY-NC 4.0](https://github.com/akenlabs/aken-skills/blob/main/LICENSE)。商业使用请联系 [ken@akenlabs.com](mailto:ken@akenlabs.com)。完整边界说明见仓根 [README](https://github.com/akenlabs/aken-skills/blob/main/README.md)。
