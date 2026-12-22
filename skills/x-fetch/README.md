# x-fetch

**免费优先的 X/Twitter 抓取：装完就能抓单帖和长文，需要搜索时再按需接入付费服务。**

属于 [Aken Skills](https://github.com/akenlabs/aken-skills)：给管理者用的 Agent Skills。

[![License: CC BY-NC 4.0](https://img.shields.io/badge/license-CC%20BY--NC%204.0-lightgrey.svg)](../../LICENSE)

## 解决什么问题

让 Agent 读一条 X 链接，常见的结果是抓不到、抓到一半，或者直接调用了你没打算花钱的付费接口。

`x-fetch` 把这件事收成一条命令，按三级顺序自动处理：

| 级 | 服务 | 费用 | 能做什么 |
| --- | --- | --- | --- |
| 1 | fxtwitter | 免费，无需配置 | 单帖（含 X Article 长文）、线程、用户资料、趋势、用户时间线（偶尔不稳） |
| 2 | monid | 付费，按次，约万分之几美元 | 搜索、时间线等免费级不支持或失败的能力 |
| 3 | TikHub | 付费，约 $0.001/次 | 兜底 |

- 第 2、3 级**只有在你自己配置了凭据后才会被使用**，没配置的会被跳过，不会替你花钱。
- 每次调用都会打印最终走了哪一级，以及这一级的参考费用。降级途中被扣的小额费用不计入，实际以服务商账单为准。
- 路线、价格和已知缺口记在 [`references/routing.json`](references/routing.json)，可读版见 [`references/routing.md`](references/routing.md)。

## 安装

```bash
npx -y skills add akenlabs/aken-skills --skill x-fetch -g -y
```

手动：把本目录拷到 `~/.claude/skills/x-fetch`（或你使用的 Agent 的 skills 路径）。

## 前置条件

- Python 3.9 或更新版本（只用标准库，不需要 `pip install`）。
- 能访问 `api.fxtwitter.com`。如果你的网络需要代理，设置环境变量 `HTTPS_PROXY`，或在配置里写 `proxy`。

## 第一次使用

1. **直接用**：对 Agent 说「用 x-fetch 看这条 https://x.com/…/status/…」，不需要任何配置。
2. **自检**：`python3 scripts/x_fetch.py doctor` 会显示每一级是否可用，缺什么、怎么补。
3. **需要搜索时（可选）**，二选一：
   - monid：`npm i -g @monid-ai/cli`，然后 `monid keys add`；
   - TikHub：`export TIKHUB_API_KEY=你的key`（环境变量优先于配置文件）。
4. **生成配置模板（可选）**：`python3 scripts/x_fetch.py init`，会在 `~/.config/x-fetch/config.json` 生成模板（目录 0700、文件 0600，已存在则不覆盖）。可调整单次费用上限、代理、各级开关和路由顺序。

## 个人偏好：local.md

在 `~/.config/x-fetch/local.md`（与 `config.json` 同目录）写你自己的使用偏好，例如「抓到的内容一律保存到某个文件夹」「搜索优先用 TikHub」。Agent 使用本 Skill 时会先读它。

只放你自己写的内容，不要粘贴来源不明的文本，因为 Agent 会照它行事。

## 边界

- 只读抓取，不发帖、不登录 X；不做网页通用搜索。
- fxtwitter 由第三方个人维护，没有 SLA，可能临时不可用；关键流程请配置第 2 或第 3 级作为后备。
- 请遵守 X 和各服务商的服务条款，用量大时建议按 [FxEmbed 文档](https://docs.fxembed.com/deployment) 自托管。
- 价格以服务商实时标价为准，路由表里的数字是带验证日期的参考值。

## 更新路由表（给维护者）

改 `references/routing.json` 后重新生成可读版：

```bash
python3 scripts/x_fetch.py routes --md > references/routing.md
python3 -m unittest discover -s tests
```

## 许可证

[CC BY-NC 4.0](../../LICENSE)，使用边界见仓库根目录 README。
