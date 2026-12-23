---
name: feishu-cli
description: 配套飞书 CLI（feishucli、feishu-cli、lark-cli）的安装配置、应用机器人授权、身份选择、用户和群 ID 查询、消息预览与发送、投递排查，以及使用官方 CLI 技能读取飞书数据。用于本地操作和飞书推送模板项目联调。
---

# 飞书 CLI 使用指南

官方命令行工具为 `lark-cli`，由 `@larksuite/cli` 提供。本 Skill 帮助完成本地飞书操作和 [feishu-notify-template](https://github.com/wangzhenke888/feishu-notify-template) 联调。定时部署、产品 Provider、消息模板和 GitHub Actions 交付使用配套 `$feishu-notify` Skill。推送项目仍由 Python/httpx 在 Actions 中运行。

## 1. 确认 CLI 和身份

先运行：

```bash
lark-cli --version
lark-cli profile list
lark-cli doctor --offline
```

若未安装、需要配置新自建应用、绑定既有应用、登录或解决授权错误，读取 [安装与授权](references/setup-auth.md)。复用已有 profile；多个应用场景用 `lark-cli --profile PROFILE ...` 指定正确应用，无需切换全局默认 profile。

- 出站机器人联调显式使用 `--as bot`。它使用应用身份 tenant_access_token，需要应用具备发送权限、收件人在可用范围，群聊还需要机器人已入群。
- 代用户查询通讯录、个人文档、日历等按任务使用 `--as user`，需要用户登录和对应 scope。机器人权限不足时在应用后台开通权限并发布版本。
- 用 `lark-cli --profile PROFILE whoami --as bot` 或 `--as user` 核对身份和应用。推送模板中的 FEISHU_APP_ID、Secret 与收件人 open_id 必须属于同一个应用。勿使用其他 profile 的 app-specific open_id。
- 执行前用 `lark-cli <domain> --help` 和具体命令的 `--help` 核对参数，优先用 `+shortcut`；查看 `lark-cli skills read lark-shared` 和对应领域内置 Skill。实际版本的帮助和内置参考优先于历史命令示例。

## 2. 找收件人、预览并验证消息

读取 [消息操作与模板联调](references/messages.md)，其中包含：

- 查找个人 open_id（姓名/邮箱）、群 chat_id、检查应用机器人是否加入群。
- 文本、Markdown 富文本及项目生成的 interactive 卡片如何使用官方 CLI。
- dry-run、真实发送、查询消息和排查失败。
- 将验证过的目标和应用配置交给 GitHub Actions 的 Secrets 与 `config/targets.json`。

用户授权具体发送内容、目标和身份后，执行真实投递，返回成功摘要或脱敏错误码。仅请求配置、预览或测试代码时执行 dry-run。确认过的同一条消息在重试时沿用稳定 idempotency key。

## 3. 其他飞书数据操作

如果用户需要取数据作为通知内容，先查看 CLI 内置对应 Skill，不必重新实现接口说明。例如：

| 用户需求 | 读取内置 Skill |
| --- | --- |
| 飞书文档或 Wiki 文本 | `lark-cli skills read lark-doc`；节点解析用 `lark-wiki` |
| 搜云盘文件、获取附件 | `lark-cli skills read lark-drive` |
| 多维表格记录 | `lark-cli skills read lark-base` |
| 电子表格 | `lark-cli skills read lark-sheets` |
| 日历及会议 | `lark-cli skills read lark-calendar`；会议产物用 `lark-meeting` |
| 任务、审批、通讯录 | 分别读取 `lark-task`、`lark-approval`、`lark-contact` |
| 聊天记录及群成员 | `lark-cli skills read lark-im` |

`lark-cli skills list` 获取当前版本全部可用技能，`lark-cli skills read SKILL/references/FILE.md` 获取命令细节。若 CLI 没有对应 typed command，先通过 `lark-cli schema SERVICE.RESOURCE.METHOD` 检查能力，必要时查官方 OpenAPI 后使用 `lark-cli api`。

本地查询结果可在授权范围内转成模板 payload，敏感数据通过受保护的本地文件或环境注入。长期定时任务将取数逻辑放入项目 Provider，使用受控的应用/业务 API 凭证，避免将个人 CLI 登录态搬到 CI runner。

## 4. 判断执行结果及权限

- CLI JSON 成功使用 `ok == true` 或退出码 0；失败 JSON 通常写入 stderr，读取 `error.code`、`error.subtype`、`missing_scopes`。项目的直接 OpenAPI client 则使用飞书原始 `code == 0` 契约。
- dry-run 返回完整请求参数及应用/用户上下文，只证明请求结构，不能证明机器人实际有权限或已经发送。利用 `--jq` 过滤输出，勿在公共日志粘贴真实内容、收件人 ID、App Secret、token 或设备码。
- 遇到 `confirmation_required`（退出码 10）按官方 CLI 的高风险操作确认协议处理，取得明确授权再追加要求的确认参数。用户已明确授权的一般写操作按原任务完成。
- CLI 提示钥匙串不可访问时，在正常 macOS 用户会话下运行并核对权限；保留现有 CLI 登录和存储配置。

完成任务时说明使用的身份、已验证结果和是否真实投递；有权限阻塞则给出明确的授权或应用发布步骤。
