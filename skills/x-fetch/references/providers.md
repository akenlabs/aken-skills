# 三级服务商说明

x-fetch 按 `routing.json` 的顺序尝试：第 1 级 fxtwitter（免费），第 2 级 monid（付费），第 3 级 TikHub（付费）。付费两级只有在你自己配置了凭据后才参与。

## 第 1 级：fxtwitter（免费，无需配置）

- 官方文档：https://docs.fxembed.com/api/introduction/
- 地址：`https://api.fxtwitter.com`；OpenAPI：`https://api.fxtwitter.com/2/openapi.json`
- 鉴权：无。限速：每个 IP 每分钟 1000 次请求。
- 由开源项目 FxEmbed（MIT 协议）运营，个人维护的公共服务，没有 SLA。数据来自一批 X 网页账号，账号被封或 X 改版都会影响可用性。高频使用建议按其文档自托管，并在配置里改 `providers.fxtwitter.base_url`。

| 能力 | 端点 | 状态（2026-12-21 实测） |
| --- | --- | --- |
| 单帖（含 X Article） | `/2/status/{id}` | 可用 |
| 线程 | `/2/thread/{id}` | 可用 |
| 用户资料 | `/2/profile/{handle}` | 可用 |
| 用户时间线 | `/2/profile/{handle}/statuses` | 不稳定，多次返回 500 |
| 趋势 | `/2/trends` | 可用，偶发空列表 |
| 搜索、搜索用户、引用列表、联想搜索 | `/2/search`、`/2/search/users`、`/2/status/{id}/quotes`、`/2/typeahead` | 503，暂不可用 |

## 第 2 级：monid（付费，按次计费）

- 安装：`npm i -g @monid-ai/cli`
- 登录：`monid keys add`（按提示填入 API Key）；`monid keys list` 查看；`monid balance` 查余额。
- 免费操作：`discover`、`inspect`、`balance`；只有 `run` 花钱。
- 本 Skill 通过 `monid run -p <provider> -e <endpoint> -i '<JSON>' -w <秒> --save <文件>` 调用，并丢弃 stdout，从保存文件读取结果与实扣费用（`cost.value`，美元）。
- 新增或更换端点时先用 `monid discover -q '<英文自然语言>'` 与 `monid inspect -p <provider> -e <endpoint>` 看入参和价格，不要猜字段。
- 免费的 `sft` 端点有配额：X 类每小时 50 次、每天 200 次，同一 workspace 内所有 `sft` 端点合计每天 300 次。
- 没有 monid CLI 但 Agent 能用 monid 的 MCP 工具时，在配置里设 `providers.monid.mcp_fallback = true`，脚本会输出 `use_monid_mcp` 提示（退出码 3），由 Agent 改用 MCP 调用。

## 第 3 级：TikHub（付费，按次计费）

- 官网：https://tikhub.io/twitter-api ；鉴权：`Authorization: Bearer <TIKHUB_API_KEY>`；基址 `https://api.tikhub.io`（可用 `TIKHUB_BASE_URL` 或配置覆盖）。
- X 的 WEB 接口统一标价约 $0.001/次，限速约 10 次/秒；以控制台实时显示为准。
- Key 的读取顺序：环境变量 `TIKHUB_API_KEY` → 配置 `providers.tikhub.api_key` → 配置 `providers.tikhub.env_file` 指向的文件中的 `TIKHUB_API_KEY=` 行。

| 用途 | Method | Path | 主要参数 |
| --- | --- | --- | --- |
| 搜索 | GET | `/api/v1/twitter/web/fetch_search_timeline` | `keyword`，`search_type`（Top / Latest / Media / People / Lists），`cursor` |
| 推文详情 | GET | `/api/v1/twitter/web/fetch_tweet_detail` | `tweet_id` |
| 用户资料 | GET | `/api/v1/twitter/web/fetch_user_profile` | `screen_name` 或 `rest_id` |
| 用户发帖 | GET | `/api/v1/twitter/web/fetch_user_post_tweet` | `screen_name` 或 `rest_id`，`cursor` |
| 趋势 | GET | `/api/v1/twitter/web/fetch_trending` | 无必填 |

同系列还有评论、转发者、关注者、关注中、媒体、回复等接口，本 Skill 未封装。需要时先查 TikHub 官方文档再临时调用，不要猜参数名。

## 费用与预算

- 每次调用都会在 stderr 打印 `provider=… cost=$…`：fxtwitter 为 `free`，monid 为 `actual`（来自服务商账单字段），TikHub 为 `estimated`（按路由表标价估算）。
- `budget.max_cost_per_call_usd`（默认 0.005）是单次调用的价格上限，路由表中价格高于它的路线会被跳过。
- 不自动翻页：列表类结果带 `next_cursor` 时，需要你再次带 `--cursor` 调用，才会产生下一次费用。
