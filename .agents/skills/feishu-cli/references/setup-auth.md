# 安装与授权

以下命令已按本机 `lark-cli 1.0.97` 帮助核对。参考版本变化时读取 `lark-cli --help`、`lark-cli config init --help`、`lark-cli auth login --help` 以及 `lark-cli skills read lark-shared`。

## 安装

本机存在 CLI 且命令可用时直接复用。

```bash
node --version
npm --version
lark-cli --version
```

缺少 CLI 时使用官方安装器：

```bash
npx @larksuite/cli@latest install
lark-cli --version
```

如果只缺少官方 Agent Skills，可以通过 `npx skills add larksuite/cli -g -y` 安装；也可以直接读取 CLI 内置 Skill，无需额外安装。官方项目为 [larksuite/cli](https://github.com/larksuite/cli)。安装异常根据官方 README 和错误诊断解决。已有可用版本不因版本提示自动更新。

## 选择或配置应用

首先 `lark-cli profile list`，核对是否已有对应用户项目的应用。多个项目优先显式指定 `--profile PROFILE`，避免更改现有默认应用。

已有应用凭证时，新建命名 profile（凭证已通过安全方式注入当前环境）：

```bash
printf '%s' "$FEISHU_APP_SECRET" | lark-cli profile add \
  --name notify-project --app-id "$FEISHU_APP_ID" --app-secret-stdin --brand feishu
lark-cli --profile notify-project doctor --offline
lark-cli --profile notify-project whoami --as bot
```

需要创建新的飞书自建应用时，后台启动：

```bash
lark-cli config init --new --name notify-project --lang zh
```

命令会等待用户在浏览器完成操作。将输出的授权 URL 原样转发给用户，同时用 `lark-cli auth qrcode "$VERIFICATION_URL" --output ./feishu-auth.png` 生成并展示二维码，待用户完成后读取命令结果。二维码在安全临时目录生成，避免提交到 Git。

若用户是在 OpenClaw/Hermes 等已有 Agent 中配置且 CLI 提示需要绑定，先按 `lark-cli config bind --help` 确认应用及身份策略，根据用户授权使用对应绑定命令。不要覆盖无关 profile。

### 应用机器人配置

在 [飞书开放平台](https://open.feishu.cn/app) 打开选定的企业自建应用：

1. 启用机器人能力。
2. 开通 `im:message:send_as_bot`（以应用的身份发送消息）。邮箱转换 open_id 需额外申请 `contact:user.id:readonly`；查询群、成员、消息详情等按具体 CLI 命令要求开通相应读取权限。
3. 设置用户可用范围，创建版本并发布，必要时等待管理员审核。
4. 向群推送时，请群管理员或具有权限的用户将该应用机器人加入目标群，保证发言权限。

机器人身份凭应用凭证通过 tenant_access_token 执行，无需进行个人 OAuth 登录。CLI 配置凭证与 GitHub Secrets 分别保存在各自的安全存储中，GitHub Actions 使用项目自建应用的 App ID、App Secret。

## 个人 OAuth 登录（需要 user 身份时）

仅在用户需要个人资源（例如通讯录姓名查询）时请求相应权限。

```bash
lark-cli --profile notify-project auth login --domain contact --no-wait --json
```

也可使用错误提示中所需的具体 `--scope`。授权链接与设备码是本次授权专用信息：

1. 提取 authorization JSON 的 verification URL 与 device_code，在受保护的对话中提供链接与二维码。
2. 用户确认浏览器授权完成后，由 Agent 使用相同 profile、原设备码执行 `lark-cli --profile notify-project auth login --device-code "$DEVICE_CODE"`。
3. 验证 `lark-cli --profile notify-project auth status --json --verify`；`whoami --as user` 检查身份。设备码过期时重新发起相同 scope 的授权。
4. 如用户暂时无法进行审批或登录，说明需完成的具体步骤，并继续可以离线完成的项目配置。

`auth login` 管理个人 OAuth；应用权限不足时使用错误里的 `console_url` 指引开发者后台开通 scope，必要时发布版本。若返回了授权链接，按上面的二维码方式配套展示。切勿要求将 App Secret 或 token 粘贴到聊天。

### 典型故障

| 现象 | 处理 |
| --- | --- |
| 未配置应用 | 检查 profile；按上述步骤复用或新建应用 |
| app pending approval | 完成应用版本发布和管理员审核 |
| missing scope / permission denied | 根据 bot/user 身份申请缺失权限 |
| login expired | 对需要的 user scope 重新授权 |
| keychain Get failed / not initialized | 检查普通 Terminal 环境的钥匙串访问；沙箱可能无法读取已存在凭证 |
| 配置 ID 不一致 | 使用正确 profile 或通过推送应用重新解析目标 ID |

CLI 健康检查 `lark-cli doctor` 可在允许联网时使用，`doctor --offline` 只检查本地状态。若需要调试凭证，输出脱敏状态和应用匹配结论；不要打印完整配置、密钥、OAuth token 或钥匙串文件。
