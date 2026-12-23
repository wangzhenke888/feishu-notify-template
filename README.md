# 飞书消息推送模板项目

一个独立的 Python 3.12 出站推送项目。其他产品可以通过 GitHub Actions 定时或手动获取数据、渲染纯文本/富文本/卡片，并使用飞书自建应用机器人给指定用户或群发送消息。核心库无状态，无需数据库、队列、Web 服务或常驻进程。

数据源 Provider → 模板渲染 → 收件人解析（必要时查询邮箱）→ 飞书 OpenAPI。发送结果以脱敏 JSON 日志记录在 Actions 运行历史中。

## 快速开始

### 1. 准备飞书应用

1. 登录[飞书开放平台](https://open.feishu.cn/app)，创建企业自建应用，在应用能力中启用机器人。
2. 申请「以应用的身份发送消息」权限 `im:message:send_as_bot`。若需要通过邮箱解析用户，另外申请 `contact:user.id:readonly`。首次配置或权限变更后创建版本并发布，按企业要求完成管理员审核。
3. 配置应用可用范围，将目标用户纳入范围。向群发送时，将应用机器人添加到目标群并确保有发言权限。
4. 在应用凭证页面获取 App ID、App Secret。使用该应用的[API 调试台获取用户 open_id](https://open.feishu.cn/document/faq/trouble-shooting/how-to-obtain-openid)；群聊可在调试台通过「获取用户或机器人所在的群列表」取得 chat_id。用户 open_id 与应用关联，请使用同一个应用获取。
5. 在目标 GitHub 仓库的 Settings → Secrets and variables → Actions → New repository secret 中录入凭证与收件人。不要把真实值放进 Git。

| Secret | 用途 |
| --- | --- |
| `FEISHU_APP_ID` | 自建应用 App ID |
| `FEISHU_APP_SECRET` | 自建应用 App Secret |
| `FEISHU_TARGET_OPEN_ID` | 默认个人推送收件人 |
| `FEISHU_TARGET_CHAT_ID` | 可选，群聊收件人 |
| `FEISHU_TARGET_EMAIL` | 可选，用户邮箱 |
| `FEISHU_ALERT_CHAT_ID` | 可选，失败告警群聊 |

`FEISHU_API_BASE_URL` 默认 `https://open.feishu.cn/open-apis`，仅在有明确需求时设置可信 HTTPS API 地址（Actions Repository variable）。`FEISHU_TIMEOUT` 默认 15 秒；`FEISHU_CONFIG_DIR` 默认 `config`（相对于运行目录）。

### 2. 根据产品修改配置

默认收件人配置在 `config/targets.json`，示例为个人收件人：

```json
{
  "default": {
    "receive_id_type": "open_id",
    "receive_id_env": "FEISHU_TARGET_OPEN_ID"
  },
  "team": {
    "receive_id_type": "chat_id",
    "receive_id_env": "FEISHU_TARGET_CHAT_ID"
  },
  "by_email": {
    "receive_id_type": "email",
    "receive_id_env": "FEISHU_TARGET_EMAIL"
  }
}
```

仅添加实际需要的别名，并配置对应 secret。新增自定义环境变量名称时，也要修改 workflow 的 `env` 映射。支持 `open_id`、`user_id`、`union_id`、`email`、`chat_id`；邮箱在真实发送时经 `contact/v3/users/batch_get_id` 转换为 open_id。直接填写 `receive_id` 仅适用于明确非敏感的 chat_id；本项目所有真实 ID 建议统一使用 Secrets。环境变量存在时优先使用其值，空值或无效值会报错。

默认 provider 使用 `examples/sample.json`，请在开启实发前替换为产品实际数据源。定时触发的默认模板和目标在 `.github/workflows/daily-push.yml` 的默认值中配置。

### 3. 本地安装和验证

安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 后在仓库根目录执行：

```bash
uv sync --locked
uv run ruff check
uv run pytest
```

无需真实飞书凭证即可演练卡片预览，以下环境变量是仅用于预览的虚构值：

```bash
FEISHU_TARGET_OPEN_ID=ou_test_only \
  uv run python -m feishu_notify preview --template daily_report --target default
```

本地可复制 `.env.example` 为 `.env` 并自行填写，或通过环境变量注入。勿提交 `.env`。

```bash
uv run python -m feishu_notify check-config
uv run python -m feishu_notify push --template daily_report --target default --dry-run
```

`check-config` 校验应用凭证是否填写、所有目标配置及 provider 定义；不连接飞书，无法判断实际权限是否生效。预览输出包含完整渲染内容的 JSON，请仅在可信环境对安全数据执行。dry-run 只记录脱敏结果，不请求飞书或联网采集示例数据。两者均校验所选目标，可以省略应用凭证。若 HTTP provider 被选中，需通过 `--payload-file` 提供离线数据；自定义 provider 也应尊重 `context["dry_run"]`。

直接传入 JSON 即可绕过 provider：

```bash
uv run python -m feishu_notify push --template text --target default \
  --payload-file examples/sample.json --biz-key sample --dry-run
```

准备就绪并确认内容及目标后，可以移除 `--dry-run` 执行测试推送，或通过 Actions 手动运行。真实发送成功退出码为 0，配置、采集或发送错误返回非零。

### 4. GitHub Actions 手动和定时执行

打开仓库 Actions → Daily Feishu push → Run workflow，选择默认分支：

- `template` 为 `daily_report`、`text` 或 `post`。
- `target` 填配置中的目标别名。
- `dry_run` 默认勾选，先做离线验证；取消勾选即为实际发送。
- `biz_key` 可选，填写稳定的业务事件标识；同一消息重试保持不变。

成功时 Actions 日志显示 `push_success` 或 `dry_run_success`，失败时查看 `push_failed` 和状态码/飞书错误码。首次实发后请在飞书目标聊天中确认内容。定时默认每天 UTC 00:17（北京时间约 08:17）真实发送 daily_report 至 default，若仍在调试，可在 Actions 页面暂时禁用该工作流，准备好后重新启用。

可选告警在真实执行失败且配置 `FEISHU_ALERT_CHAT_ID`、应用凭证时生效。告警使用同一应用向指定群发送固定失败提示，告警失败不改变主任务失败结果。未配置告警时直接跳过。

## 模板与 Provider 扩展

### 模板输入格式

| 模板名称 | payload 字段 | 飞书消息类型 |
| --- | --- | --- |
| text | `text` 非空字符串 | text |
| post | `title` 字符串、`paragraphs` 字符串数组 | post |
| daily_report | `title` 字符串、`items` 字符串数组、可选 `link` 对象（`text`、HTTPS `url`） | interactive |

在 `src/feishu_notify/templates.py` 中注册新的纯函数，只依赖 payload，返回 `Message`：

```python
@register_template("status")
def render_status(payload: dict) -> Message:
    return Message("text", {"text": required_text(payload, "status")})
```

增加对应的渲染测试和 `config/providers.json` 映射，并在 workflow 的 template 选项中加入新名称。卡片链接按钮用于网页跳转，无需事件回调。

### Provider

`PayloadProvider` 定义异步 `collect(context: dict) -> dict` 接口。示例 provider 支持本地 JSON 或公网 HTTPS JSON，连接及整体采集超时默认 15 秒（可配置至 60 秒），响应解压后最大 1 MiB，不自动跟随重定向。请使用可信且 runner 可访问的数据源。

例如，将 daily_report 的 provider 配置为公开 JSON 地址：

```json
{
  "daily_report": {
    "provider": "example",
    "params": {"url": "https://example.com/report.json", "timeout": 10}
  }
}
```

本地文件形式为 `{"provider":"example","params":{"file":"examples/sample.json"}}`，相对路径以仓库根目录为准。

为真实产品增加 `providers/product_provider.py`，继承 `PayloadProvider`，在构造函数中校验参数，在 `collect` 中查询业务数据、转换为选定模板格式。context 提供北京时间 `date`（YYYY-MM-DD）、`template`、`target`、`biz_key`、`dry_run`。dry-run 时使用本地样例或明确提示提供 payload 文件。需要 API 密钥时从环境变量读取，勿把密钥写入 providers.json。

在 `providers/__init__.py` 的 `PROVIDERS` 字典登记 provider 类，在 providers.json 的目标模板中引用对应名称。调用方提供 `--payload-file` 时不加载 provider 配置。新增测试时用 `httpx.MockTransport` 或其他本地替身，避免请求真实服务。

## 重试、幂等与运行限制

- 飞书客户端在内存中缓存 tenant_access_token，提前 300 秒刷新。HTTP 429、5xx、已确认的临时系统错误及限流代码支持重试；每个发送流程最多 3 次尝试，等待 1 秒、2 秒或更长的 Retry-After（支持秒数与 HTTP-date）。权限、参数错误和月度 API 配额超限等永久性错误直接失败。
- UUID 由北京时间日期、模板、目标别名及 biz_key 的规范 JSON 数组计算 SHA-256，再编码为 43 字符 Base64URL，满足[飞书发送接口](https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/im-v1/message/create?lang=en-US)的 50 字符限制。重复尝试使用相同 UUID。直接使用 FeishuClient 的调用方也应为每条业务消息传入稳定 UUID。
- 飞书保证同 UUID 在 1 小时内至多发送成功一次。Actions concurrency 让定时和手动任务串行，避免并发重叠；同日相隔超过 1 小时的重复运行仍可能重复投递。模板保持无状态，无法保证全天 exactly-once。
- 若需「只推新增」，在产品 provider 中增加持久事件 ID 和已成功投递记录。例如从持久存储读取上次成功的状态文件，过滤历史 ID，发送成功后原子更新并保存至有持久性的可信存储。Runner 本地磁盘随 job 销毁，单独写本地文件无法跨次运行保存。处理不确定的网络结果时沿用稳定 biz_key。
- GitHub cron 为 best-effort，繁忙时可能延迟或丢弃运行，公开仓库连续 60 天无活动时 schedule 会自动禁用。定时工作流仅在默认分支生效。普通 GitHub-hosted runner 默认只可访问公网，内网数据源需要另行配置网络访问。GitHub Free 私有仓库默认每月共享 2,000 分钟标准 runner 免费额度，通常足够本项目每日短时推送，具体取决于账户其他任务和实际使用量。参见 [触发事件](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)、[计费额度](https://docs.github.com/en/billing/concepts/product-billing/github-actions)、[私网访问](https://docs.github.com/en/actions/concepts/runners/private-networking)。

## 安全与故障排查

- 应用 Secret、实际 recipient ID、业务 API 凭证只放 GitHub Secrets；本地调试可使用忽略提交的 .env。CI 不需要 secrets，fork PR 默认无法获取 Actions secrets。[GitHub Secrets](https://docs.github.com/en/code-security/reference/secret-security/secret-types)
- CLI 日志只记录发送结果、状态码、错误码、重试次数、等待时长及不可逆的幂等标识。原始响应、认证 token、完整 payload 和收件人 ID 不进入推送日志。请勿在 Actions 日志中直接运行含隐私数据的 preview。
- 230002 检查应用机器人是否入群；230006 检查机器人能力是否发布；230013 检查应用可用范围；230027 检查应用 API 权限；230034 核对 ID 类型和应用；99991403 表示月度配额用尽。其他情况查阅 [飞书错误码](https://open.feishu.cn/document/server-docs/api-call-guide/generic-error-code)。

## 项目结构

- `src/feishu_notify/` 核心传输、渲染、配置、幂等和 CLI
- `providers/` 业务数据适配器
- `config/` 非敏感路由及 provider 配置
- `examples/` 虚构数据样例
- `tests/` 离线测试
- `.github/workflows/` 定时/手动推送及 CI
- `.agents/skills/feishu-notify/SKILL.md` Codex 配置与交付工作流。打开本仓库可以使用 `$feishu-notify`；其他项目可将整个 Skill 文件夹复制到自己的 `.agents/skills/` 或个人 Codex skills 目录。
- `.agents/skills/feishu-cli/SKILL.md` 官方飞书 CLI（`lark-cli`）配套工作流，可用 `$feishu-cli` 引导安装、应用授权、查找用户或群、预览发送、真实投递及故障排查。该 Skill 也说明了如何用项目生成的卡片进行 CLI 联调，以及如何查阅飞书文档、多维表格等各领域的官方内置 Skills。飞书 CLI 是本地联调工具，项目的 GitHub Actions 仍使用 Python/httpx，运行时无需安装 Node.js 或 lark-cli。

## 首次交付验证

在 Python 3.12.12 本地环境完成以下验证：

| 检查 | 结果 |
| --- | --- |
| `uv sync` | 成功，生成并安装 uv.lock 中的依赖 |
| `uv run ruff check` | All checks passed |
| `uv run pytest` | 52 passed |
| `python -m feishu_notify preview --template daily_report --target default` | 使用虚构收件人成功生成 interactive 卡片 JSON |
| Skill 格式校验与 workflow YAML、Bash 语法检查 | 通过 |

测试使用本地样例和 MockTransport，没有访问真实飞书 API。

飞书 CLI 配套验证（本机 `lark-cli 1.0.97`）：纯文本与项目生成的 interactive 卡片均通过官方 CLI 的 `--dry-run`，返回 `ok: true` 和 `dry_run: true`；使用虚构收件人，无真实投递。两个 Skill 通过格式校验。
