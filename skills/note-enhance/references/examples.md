# 示例

## Agentic AI 转录稿增强

示意路径（请换成用户真实文件）：

```text
notes/agentic-ai/module-1-brief.md
sources/agentic-ai/what-is-agentic-ai-transcript.md
```

原简要笔记：

```markdown
### what is agentic AI？
1/non-agentic workflow（zero-shot）
- 一次完成任务，甚至不能删除，要求太高

2/agentic AI 是基于LLM执行多步骤来完成一个任务
- An agentic Al workflow is a process where an LLM-based app executes multiple steps to complete a task.
```

期望增强形态：

```markdown
### what is agentic AI？
1/non-agentic workflow（zero-shot）
- 一次完成任务，甚至不能删除，要求太高

**AI补充**
- Andrew Ng 用写 essay 的例子说明 non-agentic workflow 的问题：要求模型一次从头写到尾，中途不回看、不修改，类似人写文章时不能用 backspace。这种方式不是完全不能用，而是把复杂任务压成一次线性生成，约束太硬。
- 原文依据：`0:05-0:43` 讲一次性写完整文章、不能删除或修改；`0:43-0:55` 对比人类会先列提纲再写草稿。
- 合理推断：这里的重点不是 zero-shot 一定差，而是复杂任务不适合把规划、研究、写作、检查全塞进一次提示。

2/agentic AI 是基于LLM执行多步骤来完成一个任务
- An agentic Al workflow is a process where an LLM-based app executes multiple steps to complete a task.

**AI补充**
- 课程把 agentic workflow 展开成多步：列提纲、判断是否需要 web research、下载网页、写初稿、检查哪里需要修改、再修订。核心能力是把复杂任务拆成一串更小的任务，并让 LLM-based app 逐步执行。
- 原文依据：`0:43-1:25` 给出 outline、research、draft、critique、revise 的流程；`1:32-2:16` 给出课程定义；`2:16-2:42` 强调后续会学习如何拆分复杂任务。
- 行动项：后续整理这门课时，重点记录每个 agentic workflow 被拆成了哪些步骤，以及每一步由哪个组件完成。
```

## 风格要点

- 保留用户原有措辞
- 在原要点下方用独立的 `**AI补充**` 区块扩写
- 不要把 AI bullet 嵌套进用户原列表
- 转录稿优先写时间戳范围
- 仅在解读句使用 `合理推断：`
- 仅在笔记自然产生下一步时使用 `行动项：`
- 文末不要另起总结节
