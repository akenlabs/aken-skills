# runtime · Cursor

**客户端 id：** `cursor`

仅当 `clients.default.md` / `clients.md` 启用了 `cursor` 时加载本模块。

## 探测

是否可调用 MCP：`cursor-app-control` → 工具 `rename_chat`。

## 执行

调用 `rename_chat`，参数：

```json
{ "title": "<完整标题>" }
```

若被 Smart Mode 拦截：对同一 `title` 用 `requestSmartModeApproval` 重试一次。

成功后由主流程统一回复：`已改名为 \`标题\``。
