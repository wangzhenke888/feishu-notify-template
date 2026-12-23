# 消息操作与模板联调

下方示例中 `$PROFILE` 代表与推送应用匹配的 CLI profile。真实收件人通过安全的环境变量或受控查询结果提供。发送前确认本次任务的目标、内容及发送身份。

## 1. 搜索用户、群和机器人

用 user 身份按姓名或邮箱搜索，返回 open_id：

```bash
lark-cli --profile "$PROFILE" contact +search-user --query "同事姓名" --as user
```

同名命中多条时依据部门等可靠信息核对目标。user 身份搜到的 open_id 属于该 CLI 应用，两个应用的 open_id 可能不同。若只有 bot 身份且已知邮箱，通过推送项目的 `email` target 在发送时转换，或使用同一个应用直接调用飞书联系人接口（需 `contact:user.id:readonly`）：

```bash
jq -n '{emails:[env.FEISHU_TARGET_EMAIL]}' | \
  lark-cli --profile "$PROFILE" api POST /open-apis/contact/v3/users/batch_get_id \
    --params '{"user_id_type":"open_id"}' --data - --as bot
```

上游响应中的 `user_list[].user_id` 是按请求类型返回的 open_id。邮件和查询结果属于私人数据，避免写入公共日志。

查询应用加入的群聊，按名称搜索并确认成员关系：

```bash
lark-cli --profile "$PROFILE" im +chat-list --as bot --page-all
lark-cli --profile "$PROFILE" im +chat-search --query "目标群名" --as bot
lark-cli --profile "$PROFILE" im +chat-members-list \
  --chat-id "$FEISHU_TARGET_CHAT_ID" --as bot --member-types bot --page-all
```

如果 bot 无法搜索到群，可使用有权限的 user 身份定位群，再由有权限的用户将推送应用机器人添加到该群。CLI 返回的目标 chat_id 录入对应 Secret。

## 2. 本地发送预览

用虚构数据验证命令形态：

```bash
lark-cli im +messages-send --chat-id oc_test_only \
  --text '仅用于离线验证' --as bot \
  --idempotency-key feishu-cli-preview-only --dry-run
```

预期输出 `ok: true`、`dry_run: true` 和目标 API `POST /open-apis/im/v1/messages`。CLI 使用当前 profile 的凭证存储，macOS 钥匙串需可读。dry-run 验证请求形态，不检查入群等实际权限。

### 文本和富文本

使用同一个已确认的推送应用对真实目标做预演：

```bash
lark-cli --profile "$PROFILE" im +messages-send \
  --user-id "$FEISHU_TARGET_OPEN_ID" --text '自建应用联调测试' \
  --as bot --idempotency-key "$MESSAGE_UUID" --dry-run

lark-cli --profile "$PROFILE" im +messages-send \
  --chat-id "$FEISHU_TARGET_CHAT_ID" --markdown '## 每日简报' \
  --as bot --idempotency-key "$MESSAGE_UUID" --dry-run
```

两条示例是不同测试请求，实际运行时每个消息分配各自的稳定 key。使用 `--chat-id` 或 `--user-id` 二选一，user-id 参数对应 open_id。`--text` 保留纯文本，`--markdown` 转成富文本 post，确切 post 或 interactive JSON 用 `--msg-type` 和 `--content`。多行内容可通过 stdin 或 cwd 下的相对文件 `@file` 传入。若预览中包含敏感数据，过滤输出或在可信的本地终端执行。

### 验证项目生成的卡片

在 feishu-notify-template 根目录使用虚构收件人和示例 payload，配合 jq 检查卡片可直接传给飞书 CLI：

```bash
set -o pipefail
FEISHU_TARGET_OPEN_ID=ou_test_only \
  uv run python -m feishu_notify preview --template daily_report --target default \
  | jq -ce '.content' \
  | lark-cli im +messages-send --user-id ou_test_only \
      --msg-type interactive --content - --as bot \
      --idempotency-key feishu-cli-card-preview --dry-run
```

`preview` 返回 `{"msg_type":"interactive","content":{...}}`；CLI `--content` 仅接收 content 对象 JSON。若对真实卡片做联调，先确定目标及 profile，并使用已批准的 payload。测试和正式业务分别使用不同稳定 key；正式发送时的重试沿用同一 key，避免重复消息。

## 3. 实际联调和验证

在用户名、群、内容及 bot 身份均已确认并得到发送授权后，移除相应测试命令的 `--dry-run`。读取返回 JSON 的 `ok` 与消息 ID；必要时用户有读取授权的前提下检查结果：

```bash
lark-cli --profile "$PROFILE" im +messages-mget \
  --message-ids "$MESSAGE_ID" --as bot --no-reactions
```

若只知道群，可以在授权范围内用少量近期记录核实：

```bash
lark-cli --profile "$PROFILE" im +chat-messages-list \
  --chat-id "$FEISHU_TARGET_CHAT_ID" --as bot --order desc \
  --page-size 5 --no-reactions
```

个人私聊读取可以按官方 CLI 指南使用已授权的 user 身份。Bot 读取权限可能与发送权限不同；发消息成功后如无读取权限，请目标收件人核实。没有成功响应时，先判断失败是否明确、是否可能已送达；同一真实消息的安全重试沿用 idempotency key（最多 50 字符），避免在超出飞书一小时去重窗口后盲目重发。

常见错误：230002 检查机器人入群，230006 检查机器人能力发布，230013 检查应用可用范围，230027 检查发送权限，230034 核对收件人 ID，99991403 等待额度恢复。

## 4. 配置模板项目持续推送

- 在仓库 Settings → Secrets and variables → Actions 保存该应用的 `FEISHU_APP_ID`、`FEISHU_APP_SECRET`、目标 `FEISHU_TARGET_OPEN_ID` / `FEISHU_TARGET_CHAT_ID` / `FEISHU_TARGET_EMAIL`。
- 在 `config/targets.json` 使用别名及对应 receive_id_env；新变量需添加 workflow env 映射，真实 ID 和密钥不要提交。
- 使用配套 `$feishu-notify` 完成 Provider、模板、`check-config`、`preview`、`push --dry-run`、测试和 GitHub Actions 实发验证。
- 官方 CLI 用于本地发现、排查和按需测试投递。项目运行的 Secrets、依赖和定时投递均由现有 Python 项目及 GitHub Actions 管理。
