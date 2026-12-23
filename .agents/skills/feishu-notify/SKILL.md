---
name: feishu-notify
description: 为产品搭建或调整 GitHub Actions 飞书出站消息推送，包括引导创建飞书自建应用机器人、配置收件人与 Secrets、编写数据 Provider 和消息模板、定时或手动触发、验证真实投递。适用于日报、告警、业务通知等主动推送任务。
---

# 飞书消息推送

使用独立项目模板 [feishu-notify-template](https://github.com/wangzhenke888/feishu-notify-template)。如当前仓库已包含 `src/feishu_notify/cli.py`，直接在该仓库工作；否则先检查用户指定产品是否已有推送实现，选择复用或按用户需要创建独立通知项目。新项目可以克隆上述模板到用户指定目录，后续 Git 操作指向用户自己的目标仓库。阅读模板 README 了解扩展接口。

若需要用本地官方 `lark-cli` 配置应用、查找收件人、测试机器人或核实投递，使用配套 `$feishu-cli` Skill（仓库内 `.agents/skills/feishu-cli/SKILL.md`）。确认 CLI profile 与推送应用一致。

## 先确定推送需求

从用户请求、现有配置和数据源中获取以下信息，缺少且无法推断的关键项一次性询问：

- 发什么：消息内容、数据源、示例字段、何时没有数据需要跳过，以及采用文本、富文本或卡片。优先使用已注册模板，必要时新增纯渲染函数。
- 发给谁：用户或群、别名、飞书自建应用是否有权限。用户邮箱可由应用查 open_id。
- 什么时候发：一次性手动发送，或按北京时间/用户指定时区定时；GitHub cron 默认 UTC。是否需要失败告警和按业务事件去重。
- 部署在哪：已有产品仓库或独立仓库、数据能否被 GitHub-hosted runner 访问、是否已有飞书应用和 GitHub 仓库写权限。

根据明确需求推进代码和配置。对一次性发送，使用现有 CLI 和已配置的目标即可；有持续推送要求时修改 workflow schedule、默认目标和 template 选项，避免同时运行多个重复定时任务。

## 引导应用机器人与收件人设置

1. 登录飞书开放平台 https://open.feishu.cn/app。复用具备所需权限的既有企业自建应用，或引导用户创建应用，启用机器人能力，申请 `im:message:send_as_bot`。邮箱转换 open_id 还需 `contact:user.id:readonly`。设置应用可用范围，创建并发布版本，需要时由企业管理员审核。
2. 在应用凭证页面获取 App ID / App Secret，将它们直接录入目标 GitHub 仓库的 Settings → Secrets and variables → Actions。首次配置时引导用户在受保护的页面输入密钥，不要求在聊天中明文提供。应用机器人需加入目标群并拥有发言权限。
3. 用同一个应用的 [API 调试台](https://open.feishu.cn/document/faq/trouble-shooting/how-to-obtain-openid) 获取 open_id，或配置 email 由 CLI 转换；群聊通过调试台的群列表获取 chat_id。将实际收件人标识放在 Secret 中，`config/targets.json` 只写别名、类型与变量名，并在 workflow env 中映射。可选告警群使用 `FEISHU_ALERT_CHAT_ID`。
4. 已有授权的情况下，可使用可用工具代用户操作后台、配置非敏感信息和 Secrets；管理员审核、登录或用户必须亲自输入密钥时，明确给出具体页面和待完成动作，继续完成独立的代码与验证。

## 开发和离线验证

- 将产品取数逻辑放入 `providers/`，继承 `PayloadProvider.collect(context)`，返回 dict。注册到 `providers/__init__.py`，在 `config/providers.json` 按模板配置；手头已有 payload JSON 可直接用 `--payload-file`。Provider 运行在短生命周期 Actions job，外部凭证从 Secrets 注入；dry_run 时使用离线数据。公网 HTTPS JSON 可以复用 example provider，内网数据源需实际可达的网络方案。
- 渲染函数只处理 dict，返回 `Message(msg_type, content)`，在 `templates.py` 用 `@register_template("name")` 注册。真实业务数据勿写入 Git 样例与日志。卡片按钮仅用于 HTTPS 链接。
- 运行 `uv sync --locked`、`uv run ruff check`、`uv run pytest`；新增依赖时先 `uv sync` 更新锁文件。使用 MockTransport 做 transport 测试。用脱敏示例运行 `uv run python -m feishu_notify preview --template NAME --target ALIAS --payload-file FILE`。preview 输出完整内容，避免将隐私数据写入 Actions 日志。
- 实际环境运行 `check-config`，再用 `push --template NAME --target ALIAS --dry-run` 验证。dry-run 无网络发送、无邮箱查询；HTTP provider 用 payload-file 预演。配置检查只证明本地格式和凭证存在。

## 部署和真实投递

1. 用户要求部署时，将检查通过的变更提交并推送至其指定仓库，确认工作流位于目标默认分支。若仅需要单次发送，使用 CLI 或现有 workflow_dispatch。手动执行先在 dry_run=true 验证，实发设为 false。对于已授权的真实发消息请求，确认内容与目标匹配后执行实发；尚未授权时明确确认具体目标和消息。
2. 可用 GitHub CLI 时，`gh auth status` 检查认证，`gh secret list -R OWNER/REPO` 仅查看名称；`gh workflow run daily-push.yml -R OWNER/REPO -f template=NAME -f target=ALIAS -f dry_run=true -f biz_key=KEY`。实发使用 `dry_run=false`。使用 `gh run list` 找到本次运行，再 `gh run watch RUN_ID -R OWNER/REPO --exit-status` 等待完成。无 gh 时用 GitHub Actions 页面完成同样操作。局部失败后修复并复用同一 biz_key，不轻易创建新的业务标识重复发送。
3. 查运行结果，区分 dry_run_success 与 push_success。真实发送失败时查看脱敏错误码：230002 检查群成员；230006 检查应用机器人发布；230013 检查用户可用范围；230027 核对权限；230034 核对 ID；99991403 需等待配额恢复。429 与飞书暂时错误按内置退避重试，不增加无界重试。
4. 成功实发后给出工作流运行链接或 CLI 成功摘要、模板、目标别名、下一次预计推送时间（定时任务）。如果可验证目标聊天且用户授权查阅，核实消息；否则请收件人确认收到。实际投递未执行或无法完成时，说明可验证的部分和具体阻塞。代码推送成功或 dry-run 成功只是前置验证。

幂等 UUID 按北京时间日期、template、target、biz_key 生成，飞书保证一小时内相同 UUID 至多成功一次。保持业务 key 稳定；需要跨小时或只推新增时由产品提供持久投递状态。GitHub cron 是尽力触发，公开仓库 60 天无活动可能禁用 schedule。遵循 README 的部署边界，核心项目仅做出站推送。
