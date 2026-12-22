<!-- 由 scripts/x_fetch.py routes --md 生成，勿手改；修改 references/routing.json 后重新生成 -->
# x-fetch 路由表

更新于 2026-12-21。顺序即降级顺序；价格为参考值，以服务商实时标价为准。

## 服务商

| 级 | provider | 付费 | 配置方式 |
| --- | --- | --- | --- |
| 1 | fxtwitter | 否 | 无需配置 |
| 2 | monid | 是 | npm i -g @monid-ai/cli && monid keys add |
| 3 | tikhub | 是 | 环境变量 TIKHUB_API_KEY 或配置 providers.tikhub |

## tweet — 单条帖子详情，含 X Article 长文与媒体

| 顺序 | provider | route | 启用 | 价格 USD | 已知缺口 | 验证日期 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | fxtwitter | fx-status | 是 | 0 | - | 2026-12-21 |
| 2 | monid | monid-anyapi-tweet | 是 | 0.00012 | 无 X Article 全文；无多码率视频 | 2026-12-21 |
| 3 | tikhub | tikhub-tweet-detail | 是 | 0.001 | - | 2026-12-21 |

## thread — 展开作者自己的连续线程

| 顺序 | provider | route | 启用 | 价格 USD | 已知缺口 | 验证日期 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | fxtwitter | fx-thread | 是 | 0 | - | 2026-12-21 |
| 2 | tikhub | tikhub-tweet-detail-thread | 是 | 0.001 | 只返回主帖，不展开线程 | 2026-12-21 |

## profile — 用户资料

| 顺序 | provider | route | 启用 | 价格 USD | 已知缺口 | 验证日期 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | fxtwitter | fx-profile | 是 | 0 | - | 2026-12-21 |
| 2 | monid | monid-sft-profile | 是 | 0 | 免费配额 50/小时、200/天（与其他 sft 端点共享） | 2026-12-21 |
| 3 | tikhub | tikhub-user-profile | 是 | 0.001 | - | 2026-08-08 |

## user-tweets — 用户最近发帖

| 顺序 | provider | route | 启用 | 价格 USD | 已知缺口 | 验证日期 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | fxtwitter | fx-statuses | 是 | 0 | 2026-12-21 实测多次 500，不稳定 | 2026-12-21 |
| 2 | monid | monid-crawl4ai-user-tweets | 是 | 0.00013 | 不支持翻页游标；返回精简字段，无媒体 | 2026-12-21 |
| 3 | tikhub | tikhub-user-posts | 是 | 0.001 | - | 2026-08-08 |

## search — 关键词搜帖

| 顺序 | provider | route | 启用 | 价格 USD | 已知缺口 | 验证日期 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | fxtwitter | fx-search | 否 | 0 | 2026-12-21 返回 503：X 搜索接口受限，暂不可用 | 2026-12-21 |
| 2 | monid | monid-sft-search | 否 | 0 | 免费但走 Google 索引，非 X 原生搜索；≤10 条；不按时间；from:/lang: 不生效 | 2026-12-21 |
| 3 | monid | monid-anyapi-search | 是 | 0.0004 | 支持 X 高级搜索语法；--type 参数不生效 | 2026-12-21 |
| 4 | tikhub | tikhub-search | 是 | 0.001 | - | 2026-08-08 |

## trends — 趋势话题

| 顺序 | provider | route | 启用 | 价格 USD | 已知缺口 | 验证日期 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | fxtwitter | fx-trends | 是 | 0 | 偶发返回空列表 | 2026-12-21 |
| 2 | monid | monid-anyapi-trends | 是 | 0.00012 | - | 2026-12-21 |
| 3 | tikhub | tikhub-trending | 是 | 0.001 | - | 2026-08-08 |
