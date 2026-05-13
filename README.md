# 大厂服务可用性订阅

一个面向 AstrBot 的通用状态订阅插件。

它会定时拉取多家互联网厂商的官方状态 RSS，整理成中文摘要，并按照运维场景更常见的“状态变化”逻辑决定是否向白名单群主动推送。任何群聊和私聊都可以通过命令手动查询。

## 已内置的状态源

- OpenAI
- Cloudflare
- AWS
- Claude
- Gemini
- GitHub
- Vercel
- Discord
- Twilio
- Azure
- DigitalOcean
- Netlify

对应官方 RSS 地址写在插件内部，默认全部启用。

## 主动推送群号是怎么计算的

主动推送目标不是“白名单里有群号就一定能发”，而是下面这个规则：

```text
主动推送目标 = 白名单群号 ∩ 已记录 unified_msg_origin 的群
```

也就是说，一个群要想收到主动推送，必须同时满足：

1. 群号已经写进 `whitelist_group_ids`
2. 机器人曾经在这个群里执行过一次任意可用性命令
3. 插件成功记录到这个群对应的 `unified_msg_origin`

如果只配置了白名单，但机器人还没在群里跑过命令，那这个群暂时仍然不能主动推送。

## 核心能力

### 1. 手动查询

支持通用命令：

```text
/可用性 [厂商]
```

例如：

```text
/可用性 openai
/可用性 github
/可用性 aws
```

如果不带参数，会返回当前启用源的摘要。

也支持快捷命令：

```text
/openai可用性
/cf可用性
/aws可用性
/claude可用性
/gemini可用性
/github可用性
/vercel可用性
/discord可用性
/twilio可用性
/azure可用性
/do可用性
/netlify可用性
```

手动命令查询始终开启，不受主动推送开关和推送策略限制。

另外还支持一条链路测试命令：

```text
/大厂服务可用性订阅_主动发送测试
```

这条命令只能由群主在群聊中触发。管理员和普通成员都不能执行。

### 2. 主动推送

只有白名单群会接收自动推送。

插件会定时轮询 RSS，并根据推送策略决定是否发群。默认策略是 `auto`，更贴近真实运维值班习惯：

- 绿变绿：不发
- 绿变非绿：发
- 非绿变绿：发
- 非绿升级：发
- 非绿降级：发
- 非绿状态内容变化：发

另外，每个厂商都有独立的“主动推送”复选框开关，默认全部开启：

- 打开：该源允许主动推送
- 关闭：该源不主动推送，但仍然可以手动查询

也可以把策略改成固定阈值：

- `info`
- `notice`
- `warning`
- `critical`

### 3. 中文整理

插件会优先调用 AstrBot 当前可用的 LLM Provider，把 RSS 内容整理成适合群消息阅读的中文摘要。

如果当前环境拿不到可用 Provider，则自动回退到结构化中文摘要，不会因为没有 LLM 就完全失效。

### 4. HTTP 代理支持

可以在设置里填写 `http_proxy`，所有 RSS 请求都会统一走代理。

### 5. RSS 与主动推送测试

插件自带测试页。保存设置后，可以在插件页面中直接执行：

- `测试 RSS 源`
- `查看主动推送目标`
- `尝试主动推送`

其中“尝试主动推送”会按当前的主动推送目标计算结果，向可推送群发起一次手动主动推送测试。

无论是页面按钮触发，还是群里的被动测试命令触发，控制台都会输出主动推送链路日志，包括：

- 群是否在白名单
- 是否记录过 `unified_msg_origin`
- 各状态源主动推送开关是否开启
- 为什么本次没有发出去

## 配置项

- `enabled_sources`
  当前启用的状态源，默认启用全部内置源。

- `push_openai_enabled` 到 `push_netlify_enabled`
  每个厂商独立的主动推送开关，默认全部开启。

- `http_proxy`
  HTTP 代理地址，例如 `http://127.0.0.1:7890`。

- `verify_ssl`
  是否校验证书，默认开启。

- `test_timeout_seconds`
  RSS 测试页使用的超时时间，默认 15 秒。

- `push_severity_threshold`
  主动推送策略，默认 `auto`。

- `whitelist_group_ids`
  允许主动推送的群号白名单，支持逗号、空格、换行分隔。

- `poll_interval_minutes`
  轮询间隔，默认 30 分钟。

- `provider_id`
  指定用于中文整理的 LLM Provider ID。留空时会优先尝试读取当前会话 Provider。

- `history_items`
  生成摘要时纳入的 RSS 条目数量，默认 3。

## 适合的使用场景

- 统一关注多个大厂服务状态
- 给运维群、值班群做异常订阅
- 通过已有 AstrBot LLM 能力，把英文状态页自动整理成中文播报

## 依赖

见 [requirements.txt](C:\Users\Jun\Documents\New project 3\requirements.txt)。
