# Any Router 多账号自动签到

> 自动签到已迁移到 [API Perks](https://github.com/char1eslu/api-perks)，由 Oracle 执行。手动测试请使用 [API Perks Actions](https://github.com/char1eslu/api-perks/actions/workflows/checkin.yml)。以下内容保留为旧版说明。

[![GitHub Actions](https://github.com/millylee/anyrouter-check-in/workflows/PR%20Quality%20Checks/badge.svg)](https://github.com/millylee/anyrouter-check-in/actions)
[![codecov](https://codecov.io/gh/millylee/anyrouter-check-in/branch/main/graph/badge.svg)](https://codecov.io/gh/millylee/anyrouter-check-in)
[![pre-commit.ci status](https://results.pre-commit.ci/badge/github/millylee/anyrouter-check-in/main.svg)](https://results.pre-commit.ci/latest/github/millylee/anyrouter-check-in/main)
[![Python Version](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/downloads/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![License](https://img.shields.io/github/license/millylee/anyrouter-check-in)](LICENSE)

多平台多账号自动签到，支持 Any Router、Agent Router 与星驰 API（Sub2API），其它 NewAPI、OneAPI 平台可根据文档配置。

推荐搭配使用[Auo](https://github.com/millylee/auo)，支持任意 Claude Code Token 切换的工具。

**维护开源不易，如果本项目帮助到了你，请帮忙点个 Star，谢谢!**

AnyRouter 主站的新版独立签到接口为 `/api/user/checkin`，签到前先核对账号身份。新版面板使用 Bearer 认证；仅有旧 `session` Cookie 时，主站会返回 401。`checkin_enabled` 控制独立签到接口。

## 功能特性

- ✅ 多平台（兼容 NewAPI 与 OneAPI）
- ✅ 单个/多账号自动签到
- ✅ 多种机器人通知（可选）
- ✅ 绕过 WAF 限制

## 使用方法

### 1. Fork 本仓库

点击右上角的 "Fork" 按钮，将本仓库 fork 到你的账户。

### 2. 获取账号信息

复用 AnyRouter 新版网页登录会话并自动续期时，将 Cookie `new_api_refresh` 填入 `cookies`，用户 ID 填入 `api_user`，无需填写短期 `access_token`。每次运行先调用 `/api/user/auth/refresh` 取得新 Bearer 令牌，再核对账号并调用签到接口。旧版名为 `session` 的 Cookie 不能替代新版刷新 Cookie。

轮换后的刷新 Cookie 加密保存在 `.anyrouter_sessions/`，Actions 在运行结束时保存密文缓存；即使后续签到失败，也会保存已完成的轮换。加密密钥从 Secret 中的初始刷新 Cookie 派生，缓存不保存明文凭据。配置中的初始值保持不变，后续运行使用缓存中的最新值。

刷新会话需要由自动任务独占，不要让 Chrome 和 Actions 继续使用同一条刷新链。导出后，仅在 Chrome 删除这条 `new_api_refresh` Cookie 并重新登录网页，不要点击“退出登录”撤销已交给任务的服务端会话。会话到达服务端有效期、被撤销或密文缓存丢失时，需要重新导出并更新 Secret。

如果只需使用一次短期网页登录会话或个人访问令牌，将不含 `Bearer ` 前缀的令牌填入 `access_token`；该方式不续期。

已配置的 `cookies` 仍会携带到主站，由服务器验证，不会自动改走 Linux.do 登录。认证失败时日志显示 HTTP 状态和服务端错误码，并停止签到。

未配置 Cookie 或个人访问令牌时，主站使用已绑定的 Linux.do 账号登录。将用户 ID 填入 `api_user`，并按下文设置 `LINUXDO_STORAGE_STATE`。

若使用主站的独立签到接口，从站点的「安全与访问」获取个人访问令牌，授予读取个人资料（`profile:read`）和写入钱包（`wallet:write`）权限，并将令牌填入 `access_token`。

AgentRouter 使用邮箱密码或 Linux.do 授权。其他服务商的认证方式以各站点配置为准。

### 3. 设置 GitHub Environment Secret

1. 在你 fork 的仓库中，点击 "Settings" 选项卡
2. 在左侧菜单中找到 "Environments" -> "New environment"
3. 新建一个名为 `production` 的环境
4. 点击新建的 `production` 环境进入环境配置页
5. 点击 "Add environment secret" 创建 secret：
   - Name: `ANYROUTER_ACCOUNTS`
   - Value: 你的多账号配置数据

### 4. 多账号配置格式

支持单个与多个账号配置，可选 `name` 和 `provider` 字段：

```json
[
  {
    "name": "AnyRouter 主账号",
    "cookies": {"new_api_refresh": "<新版刷新 Cookie>"},
    "api_user": "<AnyRouter 用户 ID>"
  },
  {
    "name": "备用账号",
    "provider": "agentrouter",
    "email": "account2@example.com",
    "password": "account2_password"
  }
]
```

**字段说明**：

- `access_token`：AnyRouter 主站独立签到接口使用的网页登录会话 Bearer 令牌或个人访问令牌，不含 `Bearer ` 前缀。站点关闭独立签到时，该账号会被记为跳过
- `email` + `password`：AgentRouter 等服务商的浏览器登录方式
- `cookies`：登录 Cookie，支持对象或 Cookie 字符串。AnyRouter 主站配置 `new_api_refresh` 时启用自动续期，优先于 `access_token`；旧 `session` Cookie 无法通过新版认证
- `api_user`：AnyRouter 主站自动续期和 Linux.do 登录时必填，用于核对账号身份。独立配置 `access_token` 时可选。Cookie 认证时用于请求头 `new-api-user`
- `provider` (可选)：指定使用的服务商，默认为 `anyrouter`
- `name` (可选)：自定义账号显示名称，用于通知和日志中标识账号
- `auth_type` (可选)：AgentRouter 使用 Linux.do 授权登录时填写 `linuxdo_oauth`

**默认值说明**：

- 如果未提供 `provider` 字段，默认使用 `anyrouter`（向后兼容）
- 如果未提供 `name` 字段，会使用 `Account 1`、`Account 2` 等默认名称
- `anyrouter` 与 `agentrouter` 配置已内置，无需填写

### 星驰 API（Sub2API）

在同一个 `production` 环境中新增 Secret `XINGCHI_ACCOUNTS`，原有的 `ANYROUTER_ACCOUNTS` 保持不变。可同时运行两个平台，也可以只配置星驰。

```json
[
  {
    "name": "星驰主账号",
    "api_user": "<星驰用户 ID>",
    "refresh_token": "<星驰网页登录的 refresh_token>"
  }
]
```

`api_user` 是网页本地存储 `auth_user` 中的 `id`，`refresh_token` 是同次登录的刷新令牌。它们不是模型 API Key，也不需要邮箱密码。登录页开启 Turnstile，先在浏览器正常登录，再导出会话。

每次运行通过 `/api/v1/auth/refresh` 续期并立即将最新会话加密写入现有 `.anyrouter_sessions/` 缓存，再核对用户身份、读取 `/api/v1/user/checkin`，仅在 `claimed_today=false` 时领取。初始 Secret 保持不变；后续以密文缓存中的最新刷新令牌为准。余额按星驰原始金额展示，奖励按签到接口返回的 `amount` 记录，不按余额差额猜测，也不伪造累计消耗。

刷新令牌会被轮换，浏览器和 Actions 不能持续共用同一条刷新链。导出给自动任务后，在 Chrome 仅移除该站点本地存储中的 `refresh_token`，然后重新登录以获得独立网页会话；不要点击“退出登录”或“退出全部设备”撤销任务会话。密文缓存丢失、会话撤销，或刷新响应丢失、缓存写入失败时，需要重新导出并更新 Secret；程序不会重复提交已经消费的令牌。

星驰按北京时间每天 00:00 重置，程序以网站返回的签到状态为准。现有 `0 */6 * * *` 使用 UTC，对应北京时间 02、08、14、20 点，德国冬令时 01、07、13、19 点。GitHub 定时可能延迟，也可手动运行。

### 配置 Linux.do 登录态

GitHub Actions 可复用导出的 Linux.do 登录态。AnyRouter 主站按上文配置 `api_user`。AgentRouter 的签到由重新登录触发，账号配置见第 4 步。

1. 在本地安装依赖和 CloakBrowser：

```bash
uv sync --dev
uv run python -m cloakbrowser install
```

2. 导出 Linux.do 登录态。脚本会打开浏览器；完成 Linux.do 登录后回到终端按 Enter：

```bash
uv run python scripts/export_linuxdo_state.py
```

导出文件为 `.linuxdo-storage-state.b64`，已加入 `.gitignore`。该文件等同于登录凭据，不要上传、提交或发送给他人。

3. 将导出内容写入 `production` Environment Secret：

```bash
gh secret set LINUXDO_STORAGE_STATE --env production < .linuxdo-storage-state.b64
```

4. `ANYROUTER_ACCOUNTS` 使用以下配置，不需要 `email`、`password` 或 `api_user`：

```json
[
  {
    "name": "AgentRouter",
    "provider": "agentrouter",
    "auth_type": "linuxdo_oauth"
  }
]
```

AgentRouter 在 GitHub 托管 runner 上通常仍需要 `PROXY_SUBSCRIPTION_URL`。Linux.do 登录态过期、触发验证码或要求重新确认授权时，重新执行导出并更新 Secret。不要在公开或不受信任的 PR workflow 中注入该 Secret；调试截图也可能包含登录页面信息。

### 5. 启用 GitHub Actions

1. 在你的仓库中，点击 "Actions" 选项卡
2. 如果提示启用 Actions，请点击启用
3. 找到 "AnyRouter 自动签到" workflow
4. 点击 "Enable workflow"

### 6. 测试运行

你可以手动触发一次签到来测试：

1. 在 "Actions" 选项卡中，点击 "AnyRouter 自动签到"
2. 点击 "Run workflow" 按钮
3. 确认运行

![运行结果](./assets/check-in.png)

## 执行时间

- 脚本每 6 小时触发一次，实际开始时间取决于 GitHub Actions 调度
- 你也可以随时手动触发签到
- 运行使用默认分支；手动运行时也选择默认分支。会话缓存按分支隔离，工作流串行执行，避免不同分支或并发任务覆盖刷新状态

## 注意事项

- 可以在 Actions 页面查看详细的运行日志
- 任一账号签到成功或全部账号因站点关闭签到而跳过时，工作流正常结束。签到成功和跳过单独计数
- AnyRouter 主站的 Linux.do 登录超时时，检查 `LINUXDO_STORAGE_STATE` 是否过期，以及 Linux.do 是否在等待授权确认。独立签到接口返回 401 或 403 时，检查个人访问令牌的有效期和权限
- 请求 200，但出现 Error 1040（08004）：Too many connections，官方数据库问题，目前已修复，但遇到几次了，详见 [#7](https://github.com/millylee/anyrouter-check-in/issues/7)

## 配置示例

### AnyRouter 主站

不指定 `provider` 时默认使用 AnyRouter 主站。

```json
[
  {
    "api_user": "<AnyRouter 用户 ID>"
  }
]
```

### 多服务商配置

如果你需要同时使用多个服务商（如 anyrouter 和 agentrouter）：

```json
[
  {
    "name": "AnyRouter 主账号",
    "provider": "anyrouter",
    "api_user": "<AnyRouter 用户 ID>"
  },
  {
    "name": "AgentRouter 备用",
    "provider": "agentrouter",
    "auth_type": "linuxdo_oauth"
  }
]
```

## 自定义 Provider 配置（可选）

默认情况下，`anyrouter`、`agentrouter` 已内置配置，无需额外设置。如果你需要使用其他服务商，可以通过环境变量 `PROVIDERS` 配置：

### 基础配置（仅域名）

大多数情况下，只需提供 `domain` 即可，其他路径会自动使用默认值：

```json
{
  "customrouter": {
    "domain": "https://custom.example.com"
  }
}
```

### 完整配置（自定义路径）

如果服务商使用了不同的 API 路径、请求头或需要 WAF 绕过，可以额外指定：

```json
{
  "customrouter": {
    "domain": "https://custom.example.com",
    "login_path": "/auth/login",
    "sign_in_path": "/api/checkin",
    "user_info_path": "/api/profile",
    "api_user_key": "New-Api-User",
    "bypass_method": "waf_cookies",
    "waf_cookie_names": ["acw_tc", "cdn_sec_tc", "acw_sc__v2"]
  }
}
```

**关于 `bypass_method`**：

- 不设置或设置为 `null`：直接使用用户提供的 cookies 进行请求（适合无 WAF 保护的网站）
- 设置为 `"waf_cookies"`：使用 CloakBrowser 打开浏览器获取 WAF cookies 后再进行请求（适合有 WAF 保护的网站）

> 注：`anyrouter` 和 `agentrouter` 已内置默认配置，无需在 `PROVIDERS` 中配置

### 在 GitHub Actions 中配置

1. 进入你的仓库 Settings -> Environments -> production
2. 添加新的 secret：
   - Name: `PROVIDERS`
   - Value: 你的 provider 配置（JSON 格式）

**字段说明**：

- `domain` (必需)：服务商的域名
- `login_path` (可选)：登录页面路径，默认为 `/login`（仅在 `bypass_method` 为 `"waf_cookies"` 时使用）
- `sign_in_path` (可选)：签到 API 路径，默认为 `/api/user/sign_in`
- `user_info_path` (可选)：用户信息 API 路径，默认为 `/api/user/self`
- `api_user_key` (可选)：API 用户标识请求头名称，默认为 `new-api-user`
- `bypass_method` (可选)：WAF 绕过方法
  - `"waf_cookies"`：使用 CloakBrowser 打开浏览器获取 WAF cookies 后再执行签到
  - 不设置或 `null`：直接使用用户 cookies 执行签到（适合无 WAF 保护的网站）
- `waf_cookie_names` (可选)：绕过 WAF 所需 cookie 的名称列表，`bypass_method` 为 `waf_cookies` 时必须设置

**配置示例**（完整）：

```json
{
  "customrouter": {
    "domain": "https://custom.example.com",
    "login_path": "/auth/login",
    "sign_in_path": "/api/checkin",
    "user_info_path": "/api/profile",
    "api_user_key": "x-user-id",
    "bypass_method": "waf_cookies"
  }
}
```

**内置配置说明**：

- `anyrouter`：
  - 默认用 Linux.do 登录并核对账号及签到结果。配置 `access_token` 时，在主站开放独立签到后调用 `/api/user/checkin`
- `agentrouter`：
  - `bypass_method: "waf_cookies"`（需要获取 `acw_tc`）
  - `sign_in_path: null`（没有独立签到接口；使用 `linuxdo_oauth` 或邮箱密码重新登录触发签到）
  - `use_proxy: true`

**重要提示**：

- `PROVIDERS` 是可选的，不配置则使用内置的 `anyrouter` 和 `agentrouter`
- 自定义的 provider 配置会覆盖同名的默认配置

## 代理配置（可选）

内置的 `agentrouter` 默认 `use_proxy: true`。如果你的运行环境访问该平台不稳定，可以在 GitHub Actions 中配置 mihomo 订阅代理。

在仓库 Settings -> Environments -> production -> Environment secrets 中添加：

- `PROXY_SUBSCRIPTION_URL`：Clash/Mihomo 订阅链接。设置后，workflow 会运行 `scripts/setup_mihomo_proxy.sh`，启动本地代理并写入 `CHECKIN_PROXY_URL`。

本地运行时也可以直接使用已有代理：

```bash
CHECKIN_PROXY_URL=http://127.0.0.1:7890
PROVIDERS={"agentrouter":{"use_proxy":true}}
```

如果使用订阅脚本，默认会用 `https://www.google.com/generate_204` 测试代理连通性；也可以通过 `PROXY_TEST_URL` 覆盖。

## 开启通知

脚本支持多种通知方式，可以通过配置以下环境变量开启，如果 `webhook` 有要求安全设置，例如钉钉，可以在新建机器人时选择自定义关键词，填写 `AnyRouter`。

### 邮箱通知(STMP)

- `EMAIL_USER`: 发件人邮箱地址/STMP 登录地址
- `EMAIL_PASS`: 发件人邮箱密码/授权码
- `EMAIL_SENDER`: 邮件显示的发件人地址(可选，默认: EMAIL_USER)
- `CUSTOM_SMTP_SERVER`: 自定义发件人 SMTP 服务器(可选)
- `EMAIL_TO`: 收件人邮箱地址

### 钉钉机器人

- `DINGDING_WEBHOOK`: 钉钉机器人的 Webhook 地址

### 飞书机器人

- `FEISHU_WEBHOOK`: 飞书机器人的 Webhook 地址

### 企业微信机器人

- `WEIXIN_WEBHOOK`: 企业微信机器人的 Webhook 地址

### PushPlus 推送

- `PUSHPLUS_TOKEN`: PushPlus 的 Token

### Server 酱

- `SERVERPUSHKEY`: Server 酱的 SendKey

### Telegram Bot

- `TELEGRAM_BOT_TOKEN`: Telegram Bot 的 Token
- `TELEGRAM_CHAT_ID`: Telegram Chat ID

### Gotify 推送

- `GOTIFY_URL`: Gotify 服务的 URL 地址（例如: https://your-gotify-server/message）
- `GOTIFY_TOKEN`: Gotify 应用的访问令牌
- `GOTIFY_PRIORITY`: Gotify 消息优先级 (1-10, 默认为 9)

### Bark 推送

- `BARK_KEY`: Bark 应用的 Key（APP 打开时即可看到）
- `BARK_SERVER`: 自建 Bark 服务器地址 (可选，默认: https://api.day.app)

配置步骤：

1. 在仓库的 Settings -> Environments -> production -> Environment secrets 中添加上述环境变量
2. 每个通知方式都是独立的，可以只配置你需要的推送方式
3. 如果某个通知方式配置不正确或未配置，脚本会自动跳过该通知方式

## 故障排除

如果签到失败，请检查：

1. 账号配置格式是否正确
2. cookies 是否过期
3. API User 是否正确
4. 网站是否更改了签到接口
5. 查看 Actions 运行日志获取详细错误信息

## 本地开发环境设置

如果你需要在本地测试或开发，请按照以下步骤设置：

```bash
# 安装所有依赖
uv sync --dev

# 安装 CloakBrowser 浏览器
uv run python -m cloakbrowser install
# 如需使用本地浏览器，可设置 CLOAKBROWSER_BINARY_PATH=/path/to/browser

# 创建 .env 文件并配置（注意：JSON 必须是单行格式）
# 示例：
# ANYROUTER_ACCOUNTS=[{"name":"账号1","email":"your@email.com","password":"your_password"}]
# PROVIDERS={"agentrouter":{"domain":"https://agentrouter.org"}}
# PROXY_SUBSCRIPTION_URL=https://example.com/sub?token=xxx
# CHECKIN_PROXY_URL=http://127.0.0.1:7890

# 运行签到脚本
uv run checkin.py
```

## 测试

```bash
uv sync --dev

# 浏览器相关测试或本地登录可安装 CloakBrowser，或设置 CLOAKBROWSER_BINARY_PATH 指向本地浏览器
uv run python -m cloakbrowser install

# 运行测试
uv run pytest tests/

# 查看测试覆盖率
uv run pytest tests/ --cov=. --cov-report=html
```

## 贡献指南

欢迎贡献代码！在提交 Pull Request 之前，请阅读[贡献指南](CONTRIBUTING.md)。

### 代码质量

本项目使用以下工具确保代码质量：

- **Ruff**: 代码风格检查和格式化
- **MyPy**: 静态类型检查
- **Bandit**: 安全漏洞扫描
- **Pytest**: 自动化测试
- **pre-commit**: Git 提交前自动检查

所有 Pull Request 会自动运行以下检查：

- ✅ 代码风格检查（Ruff Lint & Format）
- ✅ 类型检查（MyPy）
- ✅ 安全扫描（Bandit）
- ✅ 测试运行（Pytest）
- ✅ 测试覆盖率报告（Codecov）

### 本地开发

```bash
# 安装开发依赖
uv sync --dev

# 安装 pre-commit 钩子
uv run pre-commit install

# 运行代码检查
uv run ruff check .
uv run ruff format .
uv run mypy .
uv run bandit -r . -c pyproject.toml

# 运行测试
uv run pytest tests/ --cov=.
```

## 免责声明

本脚本仅用于学习和研究目的，使用前请确保遵守相关网站的使用条款.
