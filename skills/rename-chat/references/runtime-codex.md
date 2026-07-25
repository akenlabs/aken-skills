# runtime · Codex

**客户端 id：** `codex`

## 探测

当前环境是否可调用工具：`set_thread_title`。

## 执行

调用 `set_thread_title`，参数：

```json
{ "title": "<完整标题>" }
```

成功后由主流程统一回复：`已改名为 \`标题\``。
