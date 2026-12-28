---
name: visualize-html
description: 把已有的对话回答或本地 Markdown 分析做成一页自包含 HTML，解释结论、时间线、公式和决策，保存到项目 doc/，支持 T3 的环境下内联展示。当用户说「可视化一下」「做成网页」「画个图解释这个分析」「把这段分析做成单页」「visualize this analysis」时使用。用户明确要飞书白板或竖版海报时不使用本 Skill。
license: CC-BY-NC-4.0
compatibility: Python 3.9+，仅使用标准库
---

# 分析可视化单页

将已有分析转换成单页 HTML。以下相对路径均以本 `SKILL.md` 所在目录为基准。

## 使用边界

| Skill | 使用场景 |
| --- | --- |
| `visualize-html` | 在浏览器或 T3 阅读分析，需要时间线、公式、决策分支和数值对照 |
| `whiteboard-vertical` | 制作适合手机阅读的 3:4 竖版海报，默认发布为可编辑的飞书白板 |
| `beautiful-feishu-whiteboard` | 制作或选择特定配色风格的可编辑飞书白板、信息图和海报 |

后两个 Skill 是可选项，不是本 Skill 的依赖。用户同时提到「画个图」和「飞书白板」时，按飞书白板处理；没有装白板 Skill 时，向用户说明本 Skill 只生成 HTML。

## 流程

1. **读取输入。** 完整阅读用户指定的对话或 Markdown。存在多个版本时，以用户指定版本为准；用户明确要求合并的内容才合并。保留原文中的冲突并标注，不自行改写业务结论。
2. **提取内容。** 确定一句话核心结论，再挑选需要的模块。只使用已有分析中的事实和数字，不新增结论、建议或推荐项。可以为展示而复算原文已有公式，并标明计算口径。估算、假设、未核实项同时写入对应图注和末尾的「置信度与来源」。
3. **编写内容。** 在临时目录（下文的 `WORK`）新建 `content.html`，从 [templates/components.html](templates/components.html) 复制所需组件。页面骨架是 [templates/page.html](templates/page.html)，由构建脚本自动套用。
4. **生成时间线。** 有日期区间或关键日期时，按 [templates/timeline.json](templates/timeline.json) 编写 JSON，并在内容中放置 `<!-- timeline: timeline.json -->`。路径相对于 `content.html`，JSON 必须放在它所在目录内。没有时间信息就省略整个模块。
5. **构建与预览。** 先生成临时草稿。有 `html_preview`（T3）时检查截图；没有时用浏览器打开草稿检查，无法打开浏览器就请用户查看。修复文字重叠、截断、表格挤压和颜色对比问题，重新预览。
6. **保存与展示。** 保存到项目，有 `html_render`（T3）时内联展示。向用户返回保存路径。

## 页面结构与技术要求

按以下顺序排列，缺少对应内容的中间模块直接省略，并重新编排章节序号：

标题 + 一句话核心结论 → 时间线（甘特条、关键日期竖线、停工阴影）→ 公式卡片 → 决策流程（是/否分支）→ 代入数字的对照表（高亮原分析推荐的行）→ 待拍板事项 → 置信度与来源。

- 单个 HTML 文件，CSS 和 SVG 全部内联。不引用外部 CDN、字体、脚本或图片，不添加页面 JavaScript，不启动本地服务器。模板带内容安全策略（CSP），不要删改；链接只支持 `http(s)`、`mailto` 和页内锚点。
- 使用 T3 主题变量，并为每个变量提供兜底色。保留模板的深浅色样式。
- 页面按 728px 宽度设计。所有表格放在 `<div class="tw">` 内，使其可横向滚动。
- HTML 正文中的 `<`、`>`、`&` 分别转义为 `&lt;`、`&gt;`、`&amp;`。
- 原分析没有给出置信度时，写「原分析未评级」。原分析没有推荐项时，不高亮任何数据行。

## 时间线输入

JSON 可以是日期区间数组，也可以是包含以下字段的对象：

| 字段 | 说明 |
| --- | --- |
| `rows` | 甘特条数组。每项必填 `label`、`start`；可选 `end`、`note`、`color`（1–6）、`note_position`（`auto`、`right`、`left`、`below`）。省略 `end` 或起止相同时画成单日标记 |
| `milestones` | 关键日期竖线。每项必填 `date`、`label`；可选 `type`，取 `default` 或 `danger` |
| `shutdowns` | 停工或其他暂停区间，画成阴影并在图下列出图例。每项必填 `start`、`end`，可选 `label` |
| `start`、`end` | 可选，整个时间轴的范围；省略时根据所有日期自动确定 |
| `title` | 可选，图表的无障碍标题 |

所有日期使用 `YYYY-MM-DD`。横条从 `start` 画到 `end` 当天的坐标位置，不额外增加一天。原文只有模糊日期时，在图注中说明采用的绘图日期；无法确定日期的内容不要画进时间线。

构建脚本会自动生成时间线。需要单独输出 SVG 时运行：

```bash
python3 -B "$SKILL/scripts/timeline.py" "$WORK/timeline.json" -o "$WORK/timeline.svg"
```

## 构建、预览与保存

将 `SKILL` 设为本 `SKILL.md` 所在目录，`WORK` 设为任意临时目录。Windows 上把 `python3` 换成 `python` 或 `py -3`。

```bash
SKILL="<skill-dir>"
WORK="<work-dir>"

# 草稿
python3 -B "$SKILL/scripts/build_page.py" "$WORK/content.html" \
  --title "页面标题" --output "$WORK/draft.html" --overwrite

# 正式保存
python3 -B "$SKILL/scripts/build_page.py" "$WORK/content.html" \
  --title "页面标题" --project "/path/to/project" --topic "主题" --author "作者"
```

命令输出 JSON，包含 `output` 和 `preview`。`preview` 是临时目录下的副本（macOS、Linux 为 `/tmp`，Windows 为系统临时目录）；T3 预览中文路径会报错，因此预览和内联展示都使用这个副本。若手动修改了成品 HTML，运行 `build_page.py <成品路径> --check` 重新检查并生成副本。

- `html_preview`：默认宽度 728；另外检查深色模式（`appearance: "dark"`）和手机宽度（`width: 390`）。
- `html_render`：传入预览副本路径、标题，以及桌面预览返回的 `contentHeight`。不在 T3 中运行时忽略以上两项，返回保存路径即可。

正式文件路径为 `{项目}/doc/YYYYMMDD-{主题}可视化-{作者}.html`。日期取系统当天日期；作者使用本次生成页面的模型或 Agent 简称，不改变来源文档的作者。项目优先取用户指定的项目，其次取输入文档所属项目，再其次取当前对话对应的项目。找不到项目时，先生成草稿并询问保存位置。

脚本默认不覆盖已有文件。同名时更换主题名或加版本后缀；只有用户要求更新原文件，或正在修改本次生成的文件时，才使用 `--overwrite`。

保存后，如果项目已有登记惯例，按现有格式在 `00-context.md` 登记文件，并在 `logs/` 追加一条简短日志，写明来源和产出路径。写日志前运行 `date`。项目没有这两个入口时跳过登记，不新建项目结构。不要修改来源分析文档。
